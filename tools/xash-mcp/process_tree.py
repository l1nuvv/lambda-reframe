"""Run trusted workspace commands inside a Windows Job Object."""

import json
import ctypes
from pathlib import Path
import subprocess
import sys

import win32api
import win32con
import win32gui
import win32job
import win32process

WORKER = Path(__file__).with_name("worker.py")
SET_DPI_CONTEXT = ctypes.WinDLL("user32", use_last_error=True).SetThreadDpiAwarenessContext
SET_DPI_CONTEXT.argtypes = (ctypes.c_void_p,)
SET_DPI_CONTEXT.restype = ctypes.c_void_p


class ProcessTree:
    def __init__(self, kind, cwd, log, commands, env, lease, snapshots):
        self.job = win32job.CreateJobObject(None, "")
        limits = win32job.QueryInformationJobObject(
            self.job, win32job.JobObjectExtendedLimitInformation
        )
        limits["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        win32job.SetInformationJobObject(self.job, win32job.JobObjectExtendedLimitInformation, limits)
        self.process = None
        try:
            with log.open("xb") as output:
                self.process = subprocess.Popen(
                    [sys.executable, "-u", str(WORKER)], cwd=cwd, env=env,
                    stdin=subprocess.PIPE, stdout=output, stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW, shell=False,
                )
            process_handle = win32api.OpenProcess(
                win32con.PROCESS_SET_QUOTA | win32con.PROCESS_TERMINATE, False, self.process.pid
            )
            try:
                win32job.AssignProcessToJobObject(self.job, process_handle)
            finally:
                process_handle.Close()
            with self.process.stdin as gate:
                gate.write(json.dumps({"kind": kind, "commands": commands,
                                       "lease": str(lease) if lease else None,
                                       "snapshots": snapshots}).encode() + b"\n")
        except BaseException:
            self.close()
            if self.process is not None and self.process.poll() is None:
                self.process.kill()
                self.process.wait()
            raise

    def window(self, pid, action, width=None, height=None):
        """Operate only on the visible top-level window of the owned process."""
        # Match SDL's drawable coordinates even when the desktop uses DPI scaling.
        previous_dpi = SET_DPI_CONTEXT(-4)  # PER_MONITOR_AWARE_V2
        try:
            handle = win32api.OpenProcess(win32con.PROCESS_QUERY_INFORMATION, False, pid)
            try:
                if not win32job.IsProcessInJob(handle, self.job):
                    return None
                windows = []

                def collect(hwnd, _):
                    if win32process.GetWindowThreadProcessId(hwnd)[1] == pid:
                        if win32gui.IsWindowVisible(hwnd):
                            windows.append(hwnd)

                win32gui.EnumWindows(collect, None)
                if not windows:
                    return None
                hwnd = windows[0]
                left, top, right, bottom = win32gui.GetClientRect(hwnd)
                current_width, current_height = right - left, bottom - top
                if action == "close":
                    win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
                elif action in {"minimize", "restore"}:
                    command = win32con.SC_MINIMIZE if action == "minimize" else win32con.SC_RESTORE
                    win32gui.PostMessage(hwnd, win32con.WM_SYSCOMMAND, command, 0)
                elif action == "resize":
                    x1, y1, x2, y2 = win32gui.GetWindowRect(hwnd)
                    flags = (win32con.SWP_NOMOVE | win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE
                             | win32con.SWP_ASYNCWINDOWPOS)
                    win32gui.SetWindowPos(hwnd, 0, 0, 0, x2 - x1 + width - current_width,
                                         y2 - y1 + height - current_height, flags)
                return {"minimized": bool(win32gui.IsIconic(hwnd)),
                        "client_width": current_width, "client_height": current_height}
            finally:
                handle.Close()
        except (OSError, win32api.error):
            return None
        finally:
            if previous_dpi:
                SET_DPI_CONTEXT(previous_dpi)

    def close_window(self, pid):
        return self.window(pid, "close") is not None

    def active(self):
        return win32job.QueryInformationJobObject(
            self.job, win32job.JobObjectBasicAccountingInformation
        )["ActiveProcesses"]

    def terminate(self):
        win32job.TerminateJobObject(self.job, 1)
        self.process.wait(timeout=5)

    def close(self):
        self.job.Close()
