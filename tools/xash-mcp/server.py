"""Local ModernHalfLife MCP server. Run with Python on Windows."""

import base64
import codecs
import json
from os import fstat
import sys

from mcp.server.fastmcp import FastMCP
from mcp.types import CallToolResult, TextContent, ToolAnnotations
from pydantic import Field
from typing import Annotated, Literal

from project import Fault, LOGS, PROFILES, ROOT, Runs, clean, guarded, profile_check as check, revision

mcp = FastMCP("ModernHalfLife", instructions=(
    "Inspect profiles before running. Prefer narrow targets and summary results. "
    "Follow artifact IDs for evidence. A game spawn log is historical and does not prove the current map."
))
runs = Runs()
ProfileName = Literal["steam-x86-gl", "portable-x86-gl", "sdl3-x86-gl", "sdl3-x86-vulkan"]
RunId = Annotated[str, Field(pattern="^[0-9a-f]{32}$")]
READ = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=True)


def reply(call, **kwargs):
    try:
        result = call(**kwargs)
        result.setdefault("status", "ok")
        result.setdefault("summary", "Completed.")
    except Fault as exc:
        result = {"status": exc.status, "summary": str(exc), "code": exc.code}
    except (OSError, ValueError) as exc:
        result = {"status": "failed", "code": "workspace_error", "summary": clean(str(exc))[:300]}
    result.setdefault("warnings", [])
    result.setdefault("artifacts", [])
    result.setdefault("truncated", False)
    # Older hosts may only surface content, so expose the full result there as well.
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(result, ensure_ascii=False, separators=(",", ":")))],
        structuredContent=result,
        isError=result["status"] in {"failed", "unsupported", "unavailable"},
    )


def inspect_project(detail):
    result = {"summary": "ModernHalfLife workspace", "profiles": list(PROFILES),
              "components": {name: guarded(ROOT / name).is_dir() for name in ("engine", "sdk", "run", "deps")}}
    if detail == "profiles":
        result["revision"] = {name: revision(guarded(ROOT / name)) for name in ("engine", "sdk")}
    return result


@mcp.tool(annotations=READ)
def project_status(detail: Literal["summary", "profiles"] = "summary") -> CallToolResult:
    """List workspace components and profile IDs. Profiles detail adds source revisions."""
    return reply(inspect_project, detail=detail)


@mcp.tool(annotations=READ)
def profile_check(profile: ProfileName) -> CallToolResult:
    """Check runtime binaries and build prerequisites. Waf verifies compiler readiness at build time."""
    return reply(check, name=profile)


@mcp.tool(annotations=WRITE)
def build_start(profile: ProfileName,
                targets: Annotated[list[str], Field(min_length=1, max_length=10)],
                tests: Literal["none", "relevant"] = "none",
                jobs: Annotated[int, Field(strict=True, ge=1, le=8)] = 2) -> CallToolResult:
    """Start a Waf build in isolated output. Relevant adds the strings, atlas and SHA-256 checks."""
    return reply(runs.start, kind="build", name=profile, targets=targets, tests=tests == "relevant", jobs=jobs)


@mcp.tool(annotations=READ)
def run_status(run_id: RunId, detail: Literal["summary", "errors"] = "summary") -> CallToolResult:
    """Read run state, exit code, artifact IDs and optionally the first useful diagnostics."""
    return reply(runs.status, run_id=run_id, detail=detail == "errors")


@mcp.tool(annotations=WRITE)
def run_cancel(run_id: RunId) -> CallToolResult:
    """Terminate an owned run and its child processes."""
    return reply(runs.stop, run_id=run_id)


@mcp.tool(annotations=WRITE)
def game_start(profile: ProfileName, map_name: Literal["c0a0", "c1a0"] | None = None,
               build_run_id: RunId | None = None, cycle_maps: bool = False) -> CallToolResult:
    """Start a runtime clone. Vulkan preview requires a successful ref_vulkan build ID.
    Use cycle_maps with Vulkan and c1a0 to load c1a1 in the same process."""
    return reply(runs.start, kind="game", name=profile, map_name=map_name, build_run_id=build_run_id,
                 cycle_maps=cycle_maps)


@mcp.tool(annotations=READ)
def game_status(run_id: RunId) -> CallToolResult:
    """Read game process state and the latest spawn event observed in the log."""
    return reply(runs.status, run_id=run_id, game=True)


@mcp.tool(annotations=WRITE)
def game_stop(run_id: RunId, force: bool = False) -> CallToolResult:
    """Close the owned game window. Force explicitly terminates its process tree."""
    return reply(runs.stop, run_id=run_id, game=True, force=force)


@mcp.tool(annotations=WRITE)
def game_window(run_id: RunId, action: Literal["inspect", "minimize", "restore", "resize"],
                width: Annotated[int, Field(strict=True, ge=320, le=3840)] | None = None,
                height: Annotated[int, Field(strict=True, ge=240, le=2160)] | None = None) -> CallToolResult:
    """Inspect or request a window change on an owned game. Resize uses client-area dimensions."""
    return reply(runs.window, run_id=run_id, action=action, width=width, height=height)


def page(artifact_id, cursor, limit):
    run_id, kind = artifact_id.split(":")
    path = guarded(runs.directory(run_id) / LOGS[kind])
    if not path.is_file():
        raise Fault("unknown_artifact", "This artifact is not available.")
    with path.open("rb") as file:
        info = fstat(file.fileno())
        stamp = [artifact_id, info.st_ino, info.st_size, info.st_mtime_ns]
        offset = 0
        if cursor:
            try:
                version, offset = json.loads(base64.urlsafe_b64decode(cursor))
                if version != stamp or type(offset) is not int or not 0 <= offset <= info.st_size:
                    raise ValueError()
            except (ValueError, TypeError):
                raise Fault("stale_cursor", "Restart from the first page. The artifact or cursor changed.") from None
        file.seek(offset)
        data = file.read(min(limit, info.st_size - offset))
        if offset + len(data) < info.st_size:
            boundary = data.rfind(b"\n")
            if boundary >= 0:
                data = data[:boundary + 1]
            else:
                # A page may split a long line. Keep a UTF-8 sequence intact.
                decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
                decoder.decode(data, final=False)
                pending, _ = decoder.getstate()
                if pending:
                    data = data[:-len(pending)]
        end = fstat(file.fileno())
        if stamp != [artifact_id, end.st_ino, end.st_size, end.st_mtime_ns]:
            raise Fault("stale_cursor", "The artifact changed during this read. Retry the first page.")
    end_offset = offset + len(data)
    more = end_offset < info.st_size
    next_cursor = base64.urlsafe_b64encode(json.dumps([stamp, end_offset]).encode()).decode() if more else None
    return {"summary": "Artifact page", "artifact_id": artifact_id, "offset": offset,
            "text": clean(data.decode("utf-8", errors="replace")), "truncated": more, "next_cursor": next_cursor}


@mcp.tool(annotations=READ)
def artifact_read(
    artifact_id: Annotated[str, Field(pattern="^[0-9a-f]{32}:(process|game|manifest)$")],
    cursor: Annotated[str, Field(max_length=256)] | None = None,
    limit: Annotated[int, Field(strict=True, ge=128, le=4096)] = 2048,
) -> CallToolResult:
    """Read one bounded page of a known run artifact. Cursor expires if the file changes."""
    return reply(page, artifact_id=artifact_id, cursor=cursor, limit=limit)


if __name__ == "__main__":
    if sys.platform != "win32":
        sys.exit("ModernHalfLife MCP currently requires Windows.")
    try:
        mcp.run(transport="stdio")
    finally:
        runs.close()
