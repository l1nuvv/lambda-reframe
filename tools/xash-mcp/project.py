"""Workspace profiles, readiness checks, and run management."""

from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from importlib.metadata import version
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
import uuid

from process_tree import ProcessTree

ROOT = Path(__file__).resolve().parents[2]
ENGINE = ROOT / "engine"
STORE = ROOT / ".baseline" / "xash-mcp"
SDL = ROOT / "deps" / "SDL3-3.4.18"
MAPS = ("c0a0", "c1a0")
GL_TARGETS = ("xash3d", "xash", "filesystem_stdio", "ref_gl", "menu", "vgui", "xash_tests",
              "test_strings", "test_atlas", "test_sha256")
TEST_TARGETS = ("test_strings", "test_atlas", "test_sha256")
GL_BINARIES = {"xash3d": "game_launch/xash3d.exe", "xash": "engine/xash.dll",
               "filesystem_stdio": "filesystem/filesystem_stdio.dll", "ref_gl": "ref/gl/ref_gl.dll",
               "menu": "3rdparty/mainui/menu.dll", "vgui": "3rdparty/freevgui/vgui.dll"}
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
SECRET = re.compile(r"(?i)\b(token|password|secret|api[_-]?key)(\s*[:=]\s*)\S+")


@dataclass(frozen=True)
class Profile:
    runtime: str | None
    sdl: str
    targets: tuple = ()
    vulkan: bool = False


PROFILES = {
    "steam-x86-gl": Profile("half-life-x86", "SDL2"),
    "portable-x86-gl": Profile("portable-x86", "SDL2"),
    "sdl3-x86-gl": Profile("sdl3-x86", "SDL3", GL_TARGETS),
    "sdl3-x86-vulkan": Profile("sdl3-x86", "SDL3", GL_TARGETS + ("ref_vulkan",), True),
}
LOGS = {"process": "process.log", "game": "runtime/game.log", "manifest": "run.json"}


class Fault(Exception):
    def __init__(self, code, message, status="failed"):
        super().__init__(message)
        self.code, self.status = code, status


def guarded(path):
    """Reject all reparse components below the resolved workspace root."""
    relative = path.relative_to(ROOT)
    current = ROOT
    for part in relative.parts:
        if part == "..":
            raise Fault("unsafe_path", "Path escapes the workspace.")
        current = current / part
        try:
            if current.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise Fault("unsafe_path", "A workspace path contains a reparse point.")
        except FileNotFoundError:
            break
    return path


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def clean(text):
    text = ANSI.sub("", text).replace(str(ROOT), "<workspace>")
    return SECRET.sub(r"\1\2[redacted]", text)


def x86(path):
    try:
        with guarded(path).open("rb") as file:
            header = file.read(64)
            if len(header) != 64 or header[:2] != b"MZ":
                return False
            file.seek(struct.unpack_from("<I", header, 60)[0])
            return file.read(6) == b"PE\0\0\x4c\x01"
    except OSError:
        return False


def workspace_temp():
    path = guarded(STORE / "tmp")
    path.mkdir(parents=True, exist_ok=True)
    return str(path)


def revision(path):
    try:
        def git(*args):
            # A file avoids waiting indefinitely for EOF on a pipe inherited by a Git helper.
            with tempfile.TemporaryFile(dir=workspace_temp()) as output:
                subprocess.run(["git", "--no-optional-locks", "-C", str(path), *args],
                               stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.DEVNULL,
                               timeout=4, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
                output.seek(0)
                return output.read(4096).decode("utf-8", errors="replace")
        return {"head": git("rev-parse", "HEAD").strip(),
                "dirty": bool(git("status", "--porcelain", "--untracked-files=normal").strip())}
    except (OSError, subprocess.SubprocessError):
        return {"head": None, "dirty": None}


def profile_check(name):
    p = PROFILES[name]
    missing, wrong_arch = [], []
    build_missing = []
    if p.runtime:
        source = ROOT / "run" / p.runtime
        binaries = ["xash3d.exe", "xash.dll", "filesystem_stdio.dll", "ref_gl.dll", "SDL2.dll",
                    "valve/dlls/hl.dll", "valve/cl_dlls/client.dll"]
        if p.sdl == "SDL3":
            binaries.append("SDL3.dll")
        for item in binaries:
            path = guarded(source / item)
            if not path.is_file():
                missing.append(item)
            elif not x86(path):
                wrong_arch.append(item)
        if not guarded(source / "valve/liblist.gam").is_file():
            missing.append("valve/liblist.gam")
        valve = guarded(source / "valve")
        if not guarded(valve / "maps").is_dir() and not any(valve.glob("*.pak")):
            missing.append("valve/maps or valve/*.pak")
    if p.targets:
        for item in (ENGINE / "waf", SDL / "include/SDL3/SDL.h", SDL / "lib/x86/SDL3.lib"):
            if not guarded(item).is_file():
                build_missing.append(item.relative_to(ROOT).as_posix())
        if p.vulkan:
            sdk = os.environ.get("VULKAN_SDK")
            if not sdk or not all((Path(sdk) / item).is_file() for item in
                                  ("Include/vulkan/vulkan_core.h", "Bin/glslc.exe", "Bin/spirv-val.exe")):
                build_missing.append("VULKAN_SDK with headers, glslc and spirv-val")
    return {
        "profile": name, "architecture": "x86", "sdl": p.sdl,
        "renderer": "vulkan" if p.vulkan else "gl",
        "game": {"status": ("unavailable" if missing or wrong_arch else "ready") if p.runtime else "unsupported",
                 "missing": missing, "wrong_arch": wrong_arch,
                 "runtime": f"run/{p.runtime}" if p.runtime else None},
        "build": {"status": ("unavailable" if build_missing else "preflight_ok") if p.targets else "unsupported",
                  "missing": build_missing, "targets": p.targets, "compiler": "verified by Waf configure"},
    }


def copy_runtime(source, target):
    def exclude(directory, names):
        base = Path(directory)
        rejected = []
        for name in names:
            path = guarded(base / name)
            if name.lower() in {"save", "config.cfg", "config.cfg.bak", "autoexec.cfg", "userconfig.cfg"}:
                rejected.append(name)
            elif not (path.is_dir() or path.is_file()):
                rejected.append(name)
        return rejected

    target.mkdir()
    for path in guarded(source).iterdir():
        if path.suffix.lower() in {".dll", ".exe"}:
            shutil.copyfile(guarded(path), target / path.name)
    shutil.copytree(guarded(source / "valve"), target / "valve", ignore=exclude)


def diagnostics(path):
    pattern = re.compile(r"\b(fatal error|error|warning)(?:\s+[A-Z]+\d+)?\s*:", re.I)
    errors, warnings = [], []
    counts = {"errors": 0, "warnings": 0}
    tests = {}
    tail = deque(maxlen=3)
    with path.open("rb") as file:
        line = 0
        while data := file.readline(65536):
            line += 1
            text = clean(data.decode("utf-8", errors="replace")).rstrip("\r\n")
            if match := re.fullmatch(r"\s*tests that (pass|fail) (\d+)/(\d+)\s*", text):
                tests[match[1]] = int(match[2])
                tests["total"] = int(match[3])
            if text.strip():
                tail.append({"line": line, "message": text[:240]})
            if match := pattern.search(text):
                key = "warnings" if match[1].lower() == "warning" else "errors"
                counts[key] += 1
                entries = warnings if key == "warnings" else errors
                if len(entries) < 5:
                    entries.append({"line": line, "message": text[:240]})
    return counts, (errors + warnings)[:5], list(tail), tests


class Runs:
    def __init__(self):
        self.lock = threading.RLock()
        self.active = {}

    @staticmethod
    def directory(run_id):
        if not re.fullmatch("[0-9a-f]{32}", run_id):
            raise Fault("unknown_run", "Use a run ID returned by this server.")
        return guarded(STORE / "runs" / run_id)

    @staticmethod
    def save(directory, record):
        tmp = guarded(directory / "run.tmp")
        tmp.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(guarded(directory / "run.json"))

    def start(self, kind, name, targets=(), tests=False, jobs=2, map_name=None, build_run_id=None,
              cycle_maps=False):
        profile = PROFILES[name]
        checked = profile_check(name)[kind]
        if checked["status"] == "unsupported":
            raise Fault("unsupported_profile", f"{kind} is unavailable for {name}.", "unsupported")
        if checked["status"] == "unavailable":
            raise Fault("profile_not_ready", "Run profile_check for missing dependencies.", "unavailable")
        if kind == "build" and (not targets or set(targets) - set(profile.targets)):
            raise Fault("invalid_targets", "Choose targets from profile_check.")
        with self.lock:
            overlay = {}
            if kind == "game" and profile.vulkan and not build_run_id:
                raise Fault("vulkan_build_required", "Pass build_run_id from a successful ref_vulkan build.")
            if build_run_id:
                build_state = self.status(build_run_id)
                if build_state["profile"] != name or (
                    build_state["kind"], build_state["status"]
                ) != ("build", "ok"):
                    raise Fault("incompatible_build", "Select a successful build from the same profile.")
                binary_paths = list(GL_BINARIES.values())
                if profile.vulkan:
                    binary_paths.append("ref/vulkan/ref_vulkan.dll")
                for relpath in binary_paths:
                    binary = Path(relpath).name
                    path = guarded(self.directory(build_run_id) / "bin" / binary)
                    if path.is_file():
                        if not x86(path):
                            raise Fault("invalid_binary", f"Invalid x86 build artifact: {binary}")
                        overlay[binary] = path
                if profile.vulkan:
                    if not {"ref_vulkan.dll", "xash.dll"}.issubset(overlay):
                        raise Fault("vulkan_build_required", "Rebuild ref_vulkan with the matching engine.")
                    shaders = guarded(self.directory(build_run_id) / "bin/ref_vulkan/shaders")
                    if not shaders.is_dir():
                        raise Fault("missing_shaders", "Vulkan build has no shader snapshot. Rebuild ref_vulkan.")
                    for shader in sorted(shaders.glob("*.spv")):
                        overlay[f"ref_vulkan/shaders/{shader.name}"] = guarded(shader)
                    if not any(name.endswith(".spv") for name in overlay):
                        raise Fault("missing_shaders", "Vulkan build has an empty shader snapshot.")
                if not overlay:
                    raise Fault("no_runtime_binaries", "The build produced no launchable binaries.")
            if any(record["kind"] == kind for _, record in self.active.values()):
                raise Fault("busy", f"A {kind} run already owns this server slot.")
            run_id = uuid.uuid4().hex
            directory = self.directory(run_id)
            directory.mkdir(parents=True)
            env = os.environ.copy()
            temp = workspace_temp()
            env.update(PYTHONIOENCODING="utf-8", NO_COLOR="1", TEMP=temp, TMP=temp, TMPDIR=temp)
            record = {"run_id": run_id, "kind": kind, "profile": name, "status": "running",
                      "started_at": utc(), "revision": {"engine": revision(ENGINE), "sdk": revision(ROOT / "sdk")},
                      "python": sys.version.split()[0], "mcp_sdk": version("mcp")}
            self.save(directory, record)
            try:
                snapshots = {}
                if kind == "build":
                    cwd = guarded(ENGINE)
                    out = guarded(STORE / "build" / name)
                    # Keep Waf configuration and output separate from other project builds.
                    env["WAFLOCK"] = f".lock-waf-xash-mcp-{name}"
                    env["PATH"] = str(SDL / "lib/x86") + os.pathsep + env.get("PATH", "")
                    configure = [sys.executable, "waf", "configure", f"--out={out}", "--use-sdl3",
                                 f"--sdl2={SDL}", "-T", "release", "--enable-tests", "--enable-bundled-deps"]
                    if profile.vulkan:
                        configure.append("--enable-vulkan")
                    paired = ("xash",) if profile.vulkan and "ref_vulkan" in targets else ()
                    selected = list(dict.fromkeys([*targets, *paired, *(TEST_TARGETS if tests else ())]))
                    build = [sys.executable, "waf", "build", "--targets=" + ",".join(selected), f"-j{jobs}"]
                    if tests:
                        build.append("--alltests")
                    commands = [configure, build]
                    record["targets"] = selected
                    for target in selected:
                        if target in GL_BINARIES:
                            source = guarded(out / GL_BINARIES[target])
                            snapshots[str(source)] = str(directory / "bin" / source.name)
                    if profile.vulkan and "ref_vulkan" in targets:
                        source = guarded(out / "ref/vulkan/ref_vulkan.dll")
                        snapshots[str(source)] = str(directory / "bin/ref_vulkan.dll")
                        shader_source = guarded(ENGINE / "ref/vulkan/shaders")
                        for shader in shader_source.iterdir():
                            if shader.suffix in {".vert", ".frag"}:
                                binary = shader.name + ".spv"
                                source = guarded(out / "ref/vulkan/shaders" / binary)
                                snapshots[str(source)] = str(directory / "bin/ref_vulkan/shaders" / binary)
                else:
                    env = {key: value for key, value in env.items() if not key.upper().startswith("XASH3D_")}
                    cwd = directory / "runtime"
                    copy_runtime(ROOT / "run" / profile.runtime, cwd)
                    for binary, source in overlay.items():
                        destination = guarded(cwd / binary)
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(source, destination)
                    if build_run_id:
                        record.update(build_run_id=build_run_id, staged_binaries=sorted(overlay))
                    launch = [str(cwd / "xash3d.exe"), "-game", "valve", "-ref",
                              "vulkan" if profile.vulkan else "gl", "-windowed",
                              "-width", "1024", "-height", "768", "-nointro", "-nowriteconfig",
                              "-noip", "-noip6", "-dev", "2", "-log", "game.log"]
                    if profile.vulkan:
                        launch.append("-vk-preview")
                    if map_name:
                        launch.extend(["+map", map_name])
                    if cycle_maps:
                        if not profile.vulkan or map_name != "c1a0":
                            raise ValueError("cycle_maps requires Vulkan preview starting on c1a0")
                        launch.extend(["+wait", "120", "+map", "c1a1"])
                    commands = [launch]
                    record["requested_map"] = map_name
                record["cwd"] = cwd.relative_to(ROOT).as_posix()
                record["commands"] = [[clean(part) for part in cmd] for cmd in commands]
                self.save(directory, record)
                lease = guarded(STORE / "build.lock") if kind == "build" else None
                tree = ProcessTree(kind, cwd, directory / "process.log", commands, env, lease, snapshots)
            except Exception as exc:
                record.update(status="failed", ended_at=utc(), error=clean(str(exc))[:300])
                self.save(directory, record)
                return self.status(run_id)
            self.active[run_id] = (tree, record)
            threading.Thread(target=self.wait, args=(run_id,), daemon=True).start()
            return self.status(run_id)

    def wait(self, run_id):
        with self.lock:
            tree, record = self.active[run_id]
        start = time.monotonic()
        timeout = 1200 if record["kind"] == "build" else 3600
        try:
            exit_code = tree.process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            with self.lock:
                record["timed_out"] = True
                tree.terminate()
            exit_code = tree.process.returncode
        with self.lock:
            try:
                # Compiler helpers can outlive Waf. Clean up before publishing the result.
                if tree.active():
                    tree.terminate()
                    for _ in range(20):
                        if not tree.active():
                            break
                        time.sleep(0.05)
                record["children_at_exit"] = tree.active()
                tree.close()
                outcome = "cancelled" if record.get("cancel_requested") else "failed"
                if exit_code == 0 and not record.get("timed_out") and not record["children_at_exit"]:
                    outcome = "ok"
                record.update(status=outcome, exit_code=exit_code, ended_at=utc(),
                              seconds=round(time.monotonic() - start, 2))
                if record["kind"] == "build":
                    counts, entries, tail, tests = diagnostics(self.directory(run_id) / "process.log")
                    record.update(counts=counts, diagnostics=entries, tail=tail)
                    if tests:
                        record["tests"] = tests
                self.save(self.directory(run_id), record)
            finally:
                self.active.pop(run_id, None)

    def status(self, run_id, detail=False, game=False):
        directory = self.directory(run_id)
        with self.lock:
            try:
                record = json.loads(guarded(directory / "run.json").read_text(encoding="utf-8"))
            except FileNotFoundError:
                raise Fault("unknown_run", "No manifest exists for that run.")
            if game and record["kind"] != "game":
                raise Fault("wrong_run_kind", "Use a game run ID.")
            state = record["status"]
            if state == "running" and run_id not in self.active:
                state = "partial"
            result = {key: record[key] for key in ("run_id", "profile", "kind", "exit_code", "seconds",
                                                    "counts", "error", "timed_out", "tests",
                                                    "children_at_exit", "build_run_id", "staged_binaries") if key in record}
            result.update(status=state, summary=f"{record['kind']} {state}",
                          artifacts=[{"id": f"{run_id}:{name}", "kind": name}
                                     for name, path in LOGS.items() if guarded(directory / path).is_file()])
            if "error" in record:
                result["summary"] = "Process preparation failed."
            if state == "partial":
                result["summary"] = "Run no longer owned by this server. Consult its artifacts."
            if detail:
                result["diagnostics"] = record.get("diagnostics") or record.get("tail", [])
                counts = record.get("counts", {})
                result["truncated"] = sum(counts.values()) > len(result["diagnostics"])
            if record["kind"] == "game":
                result["map"] = None
                result["last_spawn"] = None
                log = guarded(directory / LOGS["game"])
                if log.is_file():
                    with log.open("rb") as file:
                        head = file.read(32768) if PROFILES[record["profile"]].vulkan else b""
                        size = file.seek(0, os.SEEK_END)
                        file.seek(max(0, size - 65536))
                        tail = file.read(65536)
                        matches = re.findall(rb"(?m)^Spawn Server: ([\w-]+)\s*$", tail)
                    if PROFILES[record["profile"]].vulkan:
                        events = re.findall(
                            rb"(?m)^Vulkan: (?:swapchain [^\r\n]+|first clear frame queued for presentation"
                            rb"|window minimized, render loop sleeping|presentation resumed after drawable recovery"
                            rb"|world buffer upload submitted|world buffer released)", tail
                        )
                        result["vulkan_events"] = [event.decode("ascii", errors="replace") for event in events[-16:]]
                        result["renderer_fallback"] = any(
                            marker in head or marker in tail for marker in
                            (b"continuing with renderer fallback", b"Loading renderer: gl ->")
                        )
                    if matches:
                        result["last_spawn"] = matches[-1].decode("ascii")
                        result["last_spawn_source"] = f"{run_id}:game"
                pid_file = guarded(directory / "runtime/game.pid")
                if state == "running" and pid_file.is_file():
                    try:
                        result["pid"] = int(pid_file.read_text(encoding="ascii"))
                    except ValueError:
                        pass
            return result

    def window(self, run_id, action, width=None, height=None):
        if (action == "resize") != (width is not None and height is not None):
            raise Fault("invalid_size", "Provide width and height for resize only.")
        if action != "resize" and (width is not None or height is not None):
            raise Fault("invalid_size", "Only resize accepts dimensions.")
        with self.lock:
            state = self.status(run_id, game=True)
            if run_id not in self.active or not state.get("pid"):
                raise Fault("game_not_running", "A running owned game with a window is required.")
            tree, _ = self.active[run_id]
            window = tree.window(state["pid"], action, width, height)
            if window is None:
                raise Fault("no_game_window", "No owned visible game window is ready.")
            return {"run_id": run_id, "summary": "Window observed." if action == "inspect" else
                    "Window action requested. Inspect the window and renderer events to verify it.",
                    "window": window, "action": action}

    def stop(self, run_id, game=False, force=False):
        with self.lock:
            state = self.status(run_id, game=game)
            if run_id not in self.active:
                return state
            tree, record = self.active[run_id]
            if not game or force:
                record["cancel_requested"] = True
                tree.terminate()
                return {**state, "summary": "Termination requested. Read run_status for the final state."}
            if not state.get("pid") or not tree.close_window(state["pid"]):
                raise Fault("no_game_window", "No owned game window is ready. Retry or request force.")
            return {**state, "summary": "Close requested. The game may ask for confirmation. "
                                       "Read game_status, or request force to end the process."}

    def close(self):
        with self.lock:
            for tree, record in self.active.values():
                if tree.process.poll() is None:
                    record["cancel_requested"] = True
                    tree.terminate()
