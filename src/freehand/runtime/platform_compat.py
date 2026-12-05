"""Windows/POSIX process compatibility. Standard library only, Python 3.9+."""
from __future__ import annotations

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
    if not text or "\\WindowsApps\\" in text or "/WindowsApps/" in text:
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


def kill_process_tree(proc: subprocess.Popen) -> None:
    if IS_WINDOWS:
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        except (OSError, subprocess.SubprocessError):
            pass
        return
    try:
        os.killpg(proc.pid, SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def default_workdir() -> str:
    return os.getcwd() if IS_WINDOWS else "/app"
