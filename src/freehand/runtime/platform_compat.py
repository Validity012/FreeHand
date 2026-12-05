"""Windows/POSIX process compatibility. Standard library only, Python 3.9+."""
from __future__ import annotations

import contextlib
import os
import shutil
import signal
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Any

IS_WINDOWS = os.name == "nt"
CREATE_NEW_PROCESS_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
SIGKILL = getattr(signal, "SIGKILL", 9)


def is_windows() -> bool:
    return IS_WINDOWS


def _runs_bash(path: str) -> bool:
    try:
        result = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0 and "bash" in result.stdout.lower()


def _candidate(path: str | Path | None) -> str | None:
    if not path:
        return None
    text = str(path)
    normalized = text.replace("/", "\\").lower()
    if not text or "\\windowsapps\\" in normalized:
        return None
    return text if Path(text).is_file() else None


@lru_cache(maxsize=4)
def _find_bash_cached(freehand_bash: str, git: str, program_files: str,
                      program_files_x86: str, local_app_data: str, path_bash: str) -> str | None:
    candidates: list[str | Path | None] = [freehand_bash]
    if git:
        git_path = Path(git)
        candidates += [git_path.parent / "bash.exe",
                       git_path.parent.parent / "bin" / "bash.exe",
                       git_path.parent.parent / "usr" / "bin" / "bash.exe"]
    for root in (program_files, program_files_x86):
        if root:
            candidates.append(Path(root) / "Git" / "bin" / "bash.exe")
    if local_app_data:
        candidates.append(Path(local_app_data) / "Programs" / "Git" / "bin" / "bash.exe")
    candidates.append(path_bash)
    for candidate in candidates:
        found = _candidate(candidate)
        if found and _runs_bash(found):
            return found
    return None


def find_bash() -> str | None:
    """A real bash: Git Bash/MSYS2 on Windows, the usual shell on POSIX."""
    if not IS_WINDOWS:
        return shutil.which("bash") or shutil.which("sh")
    return _find_bash_cached(
        os.environ.get("FREEHAND_BASH", ""),
        shutil.which("git") or "",
        os.environ.get("ProgramFiles", ""),
        os.environ.get("ProgramFiles(x86)", ""),
        os.environ.get("LOCALAPPDATA", ""),
        shutil.which("bash") or "",
    )


def popen_kwargs() -> dict[str, Any]:
    return {"creationflags": CREATE_NEW_PROCESS_GROUP} if IS_WINDOWS else {"start_new_session": True}


def kill_process_tree(proc: subprocess.Popen, sig: int | None = None) -> None:
    if IS_WINDOWS:
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        except (OSError, subprocess.SubprocessError):
            pass
        return
    try:
        os.killpg(proc.pid, sig or SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def default_workdir() -> str:
    return os.getcwd() if IS_WINDOWS else "/app"


@contextlib.contextmanager
def file_lock(path: Path, *, exclusive: bool = True, blocking: bool = False):
    """An advisory file lock: flock on POSIX, a one-byte LockFile on Windows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(path), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        if os.fstat(fd).st_size == 0:
            os.write(fd, b"\0")
        os.lseek(fd, 0, os.SEEK_SET)
        if IS_WINDOWS:
            import msvcrt
            try:
                msvcrt.locking(fd, msvcrt.LK_LOCK if blocking else msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise BlockingIOError(str(exc)) from exc
        else:
            import fcntl
            flags = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
            if not blocking:
                flags |= fcntl.LOCK_NB
            fcntl.flock(fd, flags)
        yield
    finally:
        try:
            if IS_WINDOWS:
                import msvcrt
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:
            pass
        os.close(fd)


if IS_WINDOWS:
    import ctypes

    class _BasicLimits(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", ctypes.c_uint32), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", ctypes.c_uint32),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", ctypes.c_uint32),
                    ("SchedulingClass", ctypes.c_uint32)]

    class _IoCounters(ctypes.Structure):
        _fields_ = [("ReadOperationCount", ctypes.c_uint64), ("WriteOperationCount", ctypes.c_uint64),
                    ("OtherOperationCount", ctypes.c_uint64), ("ReadTransferCount", ctypes.c_uint64),
                    ("WriteTransferCount", ctypes.c_uint64), ("OtherTransferCount", ctypes.c_uint64)]

    class _ExtendedLimits(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", _BasicLimits), ("IoInfo", _IoCounters),
                    ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

    _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.CreateJobObjectW.restype = ctypes.c_void_p
    _kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    _kernel32.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    _kernel32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]

    def kill_on_close_job(proc: subprocess.Popen) -> int | None:
        """A Windows job whose close kills every process still in it."""
        job = _kernel32.CreateJobObjectW(None, None)
        if not job:
            return None
        limits = _ExtendedLimits()
        limits.BasicLimitInformation.LimitFlags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not _kernel32.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            _kernel32.CloseHandle(job)
            return None
        if not _kernel32.AssignProcessToJobObject(job, ctypes.c_void_p(int(proc._handle))):
            _kernel32.CloseHandle(job)
            return None
        return job

    def close_job(job: int | None) -> None:
        if job:
            _kernel32.CloseHandle(job)
else:
    def kill_on_close_job(proc: subprocess.Popen) -> None:
        return None

    def close_job(job: None) -> None:
        return None
