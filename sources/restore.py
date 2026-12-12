"""Restore pinned sources into vacant paths, or check an existing workspace."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import urllib.request
import zipfile


HERE = Path(__file__).resolve().parent
LOCK = json.loads((HERE / "lock.json").read_text(encoding="utf-8"))


def git(repo, *args):
    return subprocess.check_output(
        ["git", "--no-optional-locks", "-C", repo, *args], text=True, encoding="utf-8"
    ).rstrip("\n")


def check(condition, message):
    if not condition:
        raise SystemExit(message)


def delta(repo):
    paths = set(git(repo, "diff", "--name-only", "--ignore-submodules=none", "HEAD").splitlines())
    paths.update(git(repo, "ls-files", "--others", "--exclude-standard").splitlines())
    digest = hashlib.sha256()
    for name in sorted(paths):
        path = repo / name
        value = (git(path, "rev-parse", "HEAD") if path.is_dir()
                 else hashlib.sha256(path.read_bytes()).hexdigest())
        digest.update(f"{value}  {name}\n".encode())
    print(repo, len(paths), digest.hexdigest(), flush=True)
    return digest.hexdigest()


def check_modules(repo, patched=False):
    modules = repo / ".gitmodules"
    if not modules.exists():
        return
    entries = git(repo, "config", "-f", ".gitmodules", "--list").splitlines()
    config = dict(line.split("=", 1) for line in entries)
    for key, name in config.items():
        if not key.endswith(".path"):
            continue
        child = repo / name
        if config.get(key[:-4] + "update") == "none" and not (child / ".git").exists():
            continue
        check((child / ".git").exists(), f"Missing submodule {child}")
        # In the original development tree the three updated links are unstaged.
        # Their actual HEADs are part of delta(), including before git add.
        if not patched:
            check(git(child, "rev-parse", "HEAD") == git(repo, "rev-parse", ":" + name),
                  f"Wrong submodule revision {child}")
        check(not git(child, "status", "--porcelain", "--ignore-submodules=none"),
              f"Dirty submodule {child}")
        check_modules(child)


def check_clean(repo, reference):
    for line in git(repo, "status", "--porcelain", "-uall").splitlines():
        # Valve marks some CRLF blobs as text. Accept only identical raw bytes.
        name = line[3:]
        check(reference and line.startswith(" M utils/") and name.endswith(".dsp")
              and git(repo, "hash-object", "--no-filters", name) == git(repo, "rev-parse", "HEAD:" + name),
              f"Unexpected change at {repo}: {line}")


def get_sdl(directory, base):
    prefix = "SDL2-devel-" if base else "SDL3-devel-"
    (url, expected), = [(url, sha) for url, sha in LOCK["archives"].items()
                        if url.split("/")[-1].startswith(prefix)]
    with urllib.request.urlopen(url, timeout=120) as response:
        data = response.read()
    check(hashlib.sha256(data).hexdigest() == expected, f"Checksum mismatch: {url}")
    directory.mkdir(exist_ok=False)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        archive.extractall(directory)
    print(url, expected, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--base", action="store_true", help="unmodified upstream profile")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="verify sources only, no fetch or writes")
    mode.add_argument("--sdl", action="store_true", help="also obtain the profile's SDL development kit")
    args = parser.parse_args()
    root = args.root.resolve()
    repos = LOCK["repositories"]
    if not args.check:
        for name in repos:
            check(not (root / name).exists(), f"Refusing existing path {root / name}")
        if args.sdl:
            check(not (root / "deps").exists(), "Refusing existing deps directory")
    for name, spec in repos.items():
        repo = root / name
        patched = name == "engine" and not args.base
        if not args.check:
            repo.mkdir(parents=True, exist_ok=False)
            git(repo, "init", "--object-format=sha1")
            git(repo, "config", "core.autocrlf", "false")
            git(repo, "remote", "add", "origin", spec["url"])
            git(repo, "fetch", "--depth=1", "origin", spec["base"])
            git(repo, "checkout", "--detach", spec["base"])
            if patched:
                for patch in sorted(HERE.glob("[0-9][0-9]-*.patch")):
                    print(patch.name, flush=True)
                    git(repo, "apply", "--index", "--whitespace=nowarn", patch)
            git(repo, "submodule", "update", "--init", "--recursive", "--depth=1", "--jobs=4")
        check((repo / ".git").exists() and git(repo, "rev-parse", "HEAD") == spec["base"],
              f"Wrong HEAD at {repo}")
        check_modules(repo, patched and args.check)
        if patched:
            check(delta(repo) == LOCK["engine_delta_sha256"], "Unexpected engine delta")
        else:
            check_clean(repo, name == "reference/valve-halflife")
        print(name, spec["base"], "patched" if patched else "upstream", flush=True)
    if args.sdl:
        get_sdl(root / "deps", args.base)


if __name__ == "__main__":
    main()
