"""End-to-end checks through the official MCP stdio client."""

import argparse
from datetime import timedelta
import json
import os
from pathlib import Path
import sys
import time
from uuid import uuid4

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
STORE = ROOT / ".baseline/xash-mcp"
PROFILE = "sdl3-x86-gl"
TOOLS = {"project_status", "profile_check", "build_start", "run_status", "run_cancel",
         "game_start", "game_status", "game_stop", "game_window", "artifact_read"}


async def wait_for(client, name, run_id, ready, timeout=120):
    with anyio.fail_after(timeout):
        while True:
            result = (await client.call_tool(name, {"run_id": run_id})).structuredContent
            if ready(result) or result["status"] != "running":
                return result
            await anyio.sleep(0.5)


async def verify(game, env):
    params = StdioServerParameters(command=sys.executable, args=[str(HERE / "server.py")],
                                   cwd=ROOT, env=env)
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer, read_timeout_seconds=timedelta(seconds=90)) as client:
            initialized = await client.initialize()
            assert {tool.name for tool in (await client.list_tools()).tools} == TOOLS
            print("Protocol", initialized.protocolVersion, "tools", len(TOOLS), flush=True)

            async def call(name, **arguments):
                response = await client.call_tool(name, arguments)
                assert response.structuredContent is not None, response
                return response.structuredContent

            checked = await call("profile_check", profile=PROFILE)
            assert checked["build"]["status"] == "preflight_ok", checked
            assert checked["game"]["status"] == "ready", checked
            rejected = await call("build_start", profile=PROFILE, targets=["ref_gl & whoami"])
            assert rejected["code"] == "invalid_targets", rejected
            invalid = await client.call_tool("artifact_read", {"artifact_id": "../../AGENTS.md"})
            assert invalid.isError, invalid

            build = await call("build_start", profile=PROFILE, targets=["ref_gl"], tests="relevant", jobs=4)
            print("Build start", build, flush=True)
            assert build["status"] == "running", build
            final = await wait_for(client, "run_status", build["run_id"], lambda _: False, timeout=240)
            print("Build end", final, flush=True)
            assert final["status"] == "ok" and final["tests"] == {"pass": 3, "fail": 0, "total": 3}, final

            log_id = build["run_id"] + ":process"
            first = await call("artifact_read", artifact_id=log_id, limit=128)
            assert first["truncated"] and first["next_cursor"], first
            second = await call("artifact_read", artifact_id=log_id, cursor=first["next_cursor"], limit=128)
            assert second["offset"] > first["offset"] and second["text"] != first["text"], second
            stale = await call("artifact_read", artifact_id=build["run_id"] + ":manifest",
                               cursor=first["next_cursor"])
            assert stale["code"] == "stale_cursor", stale

            # Compare the payloads for two ways of answering the same question from the same log.
            start = time.perf_counter()
            raw = (STORE / "runs" / build["run_id"] / "process.log").read_bytes()
            assert b"tests that pass 3/3" in raw and b"tests that fail 0/3" in raw
            raw_ms = (time.perf_counter() - start) * 1000
            start = time.perf_counter()
            answer = await client.call_tool("run_status", {"run_id": build["run_id"]})
            assert answer.structuredContent["tests"] == final["tests"], answer
            mcp_ms = (time.perf_counter() - start) * 1000
            wire = answer.model_dump_json(by_alias=True, exclude_none=True).encode("utf-8")
            print(f"Evidence payload: raw log {len(raw)} bytes ({raw_ms:.2f} ms local read), "
                  f"MCP result {len(wire)} bytes ({mcp_ms:.2f} ms round trip)", flush=True)

            cancelled = await call("build_start", profile=PROFILE, targets=["ref_gl"])
            assert cancelled["status"] == "running", cancelled
            await call("run_cancel", run_id=cancelled["run_id"])
            ended = await wait_for(client, "run_status", cancelled["run_id"], lambda _: False)
            assert ended["status"] == "cancelled" and ended["children_at_exit"] == 0, ended
            print("Cancelled", ended["run_id"], flush=True)

            failure = await call("build_start", profile="sdl3-x86-vulkan", targets=["ref_vulkan"])
            assert failure["status"] == "running", failure
            await wait_for(client, "run_status", failure["run_id"], lambda _: False)
            failed = await call("run_status", run_id=failure["run_id"], detail="errors")
            print("Expected Waf failure", failed, flush=True)
            assert failed["status"] == "failed" and failed["exit_code"] != 0 and failed["diagnostics"], failed

            if game:
                source_config = ROOT / "run/sdl3-x86/valve/config.cfg"
                before = source_config.read_bytes() if source_config.exists() else None
                started = await call("game_start", profile=PROFILE, map_name="c0a0", build_run_id=build["run_id"])
                assert started["status"] == "running", started
                game_id = started["run_id"]
                assert started["build_run_id"] == build["run_id"] and started["staged_binaries"] == ["ref_gl.dll"]
                archived = STORE / "runs" / build["run_id"] / "bin/ref_gl.dll"
                staged = STORE / "runs" / game_id / "runtime/ref_gl.dll"
                assert archived.read_bytes() == staged.read_bytes()
                state = await wait_for(client, "game_status", game_id, lambda r: r.get("last_spawn") == "c0a0")
                print("Game spawn", state, flush=True)
                assert state["last_spawn"] == "c0a0" and state["map"] is None, state
                close = await call("game_stop", run_id=game_id)
                print("Game close", close, flush=True)
                assert "Close requested" in close["summary"], close
                await anyio.sleep(1)
                if (await call("game_status", run_id=game_id))["status"] == "running":
                    await call("game_stop", run_id=game_id, force=True)
                game_end = await wait_for(client, "game_status", game_id, lambda _: False)
                print("Game end", game_end, flush=True)
                assert game_end["status"] in {"ok", "cancelled"} and game_end["children_at_exit"] == 0, game_end
                assert (source_config.read_bytes() if source_config.exists() else None) == before
    print("PASS", flush=True)


async def verify_vulkan(cycle_maps=False, validation_layer=None):
    profile = "sdl3-x86-vulkan"
    env = {"VULKAN_SDK": os.environ["VULKAN_SDK"]}
    if validation_layer:
        env.update(VK_LAYER_PATH=str(validation_layer.resolve()),
                   VK_INSTANCE_LAYERS="VK_LAYER_KHRONOS_validation",
                   VK_LAYER_REPORT_FLAGS="info,warn,error",
                   VK_LAYER_DEBUG_ACTION="VK_DBG_LAYER_ACTION_LOG_MSG",
                   VK_LAYER_VALIDATE_SYNC="1")
    params = StdioServerParameters(command=sys.executable, args=[str(HERE / "server.py")],
                                   cwd=ROOT, env=env)
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer, read_timeout_seconds=timedelta(seconds=90)) as client:
            await client.initialize()

            async def call(name, **arguments):
                result = await client.call_tool(name, arguments)
                assert not result.isError, result
                return result.structuredContent

            build = await call("build_start", profile=profile, targets=["ref_vulkan"], jobs=4)
            build = await wait_for(client, "run_status", build["run_id"], lambda _: False, timeout=240)
            print("Vulkan build", build, flush=True)
            assert build["status"] == "ok", build
            game = await call("game_start", profile=profile, build_run_id=build["run_id"],
                              map_name="c1a0", cycle_maps=cycle_maps)
            run = game["run_id"]
            print("Vulkan game", game, flush=True)

            async def expect(predicate):
                state = await wait_for(client, "game_status", run, predicate, timeout=20)
                assert not state.get("renderer_fallback") and predicate(state), state
                print(state["vulkan_events"], flush=True)
                return state

            if cycle_maps:
                upload = "Vulkan: world buffer upload submitted"
                release = "Vulkan: world buffer released"
                try:
                    state = await expect(lambda s: s.get("last_spawn") == "c1a1" and
                                         s.get("vulkan_events", []).count(upload) == 2)
                    events = [event for event in state["vulkan_events"] if event in {upload, release}]
                    assert events == [upload, release, upload], state
                finally:
                    await call("game_stop", run_id=run)
                end = await wait_for(client, "game_status", run, lambda _: False, timeout=15)
                assert end["status"] == "ok" and end["exit_code"] == 0, end
                assert end["vulkan_events"].count(release) == 2, end
                if validation_layer:
                    cursor = None
                    pages = []
                    while True:
                        page = await call("artifact_read", artifact_id=run + ":process", cursor=cursor, limit=4096)
                        pages.append(page["text"])
                        cursor = page["next_cursor"]
                        if not cursor:
                            break
                    validation_log = "".join(pages)
                    assert "Khronos Validation Layer Active" in validation_log, validation_log
                    assert "VK_VALIDATION_FEATURE_ENABLE_SYNCHRONIZATION_VALIDATION_EXT" in validation_log, validation_log
                    assert "Validation Error" not in validation_log and "SYNC-HAZARD" not in validation_log, validation_log
                    print("Khronos core and synchronization validation passed", flush=True)
                print("VK-005 resource cycle PASS", run, flush=True)
                return

            first = "Vulkan: first clear frame queued for presentation"
            await expect(lambda s: first in s.get("vulkan_events", []) and s.get("last_spawn") == "c1a0")
            for width, height in ((800, 600), (1024, 768)):
                await call("game_window", run_id=run, action="resize", width=width, height=height)
                marker = f"Vulkan: swapchain {width}x{height},"
                await expect(lambda s: len(s.get("vulkan_events", [])) >= 2 and
                             s["vulkan_events"][-2].startswith(marker) and s["vulkan_events"][-1] == first)
            await call("game_window", run_id=run, action="minimize")
            await expect(lambda s: any("window minimized, render loop sleeping" in e for e in s.get("vulkan_events", [])))
            window = await call("game_window", run_id=run, action="inspect")
            assert window["window"]["minimized"], window
            await call("game_window", run_id=run, action="restore")
            await expect(lambda s: any("presentation resumed" in e for e in s.get("vulkan_events", [])))
            window = await call("game_window", run_id=run, action="inspect")
            assert not window["window"]["minimized"], window
            await call("game_stop", run_id=run)
            end = await wait_for(client, "game_status", run, lambda _: False, timeout=15)
            assert end["status"] == "ok" and end["exit_code"] == 0, end
            print("VK-004 PASS", run, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", action="store_true", help="Also open and close a Half-Life test window.")
    parser.add_argument("--vulkan", action="store_true", help="Verify the VK-004 Vulkan window lifecycle.")
    parser.add_argument("--vulkan-map-cycle", action="store_true", help="Verify Vulkan map buffer replacement.")
    parser.add_argument("--validation-layer", type=Path, help="Directory containing the Win32 Khronos layer manifest.")
    args = parser.parse_args()
    if args.validation_layer and not args.vulkan_map_cycle:
        parser.error("--validation-layer requires --vulkan-map-cycle")
    if args.vulkan or args.vulkan_map_cycle:
        anyio.run(verify_vulkan, args.vulkan_map_cycle, args.validation_layer)
        return
    fake_sdk = STORE / "verification" / uuid4().hex
    for name in ("Include/vulkan/vulkan_core.h", "Bin/glslc.exe", "Bin/spirv-val.exe"):
        target = fake_sdk / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.touch()
    env = {"VULKAN_SDK": str(fake_sdk), "PATH": os.environ["PATH"]}
    anyio.run(verify, args.game, env)


if __name__ == "__main__":
    main()
