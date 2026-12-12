"""Child launcher. The parent assigns this process to a Job before releasing it."""

import json
import msvcrt
import shutil
from pathlib import Path
import subprocess
import sys


def main():
    spec = json.loads(sys.stdin.buffer.readline())
    if spec["lease"]:
        with open(spec["lease"], "a+b") as lock:
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                print("error: another MCP server owns the workspace build slot", flush=True)
                return 1
            return run_commands(spec)
    return run_commands(spec)


def run_commands(spec):
    for command in spec["commands"]:
        print("> " + subprocess.list2cmdline(command), flush=True)
        with subprocess.Popen(command, stdin=subprocess.DEVNULL, shell=False) as child:
            if spec["kind"] == "game":
                Path("game.pid").write_text(str(child.pid), encoding="ascii")
            code = child.wait()
        if code:
            return code
    for source, destination in spec["snapshots"].items():
        target = Path(destination)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
