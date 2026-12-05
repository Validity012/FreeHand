import os

import pytest

from freehand.runtime import platform_compat


@pytest.fixture(autouse=True)
def clear_bash_cache():
    platform_compat._find_bash_cached.cache_clear()
    yield
    platform_compat._find_bash_cached.cache_clear()


def test_find_bash_prefers_freehand_bash(monkeypatch, tmp_path):
    monkeypatch.setattr(platform_compat, "IS_WINDOWS", True)
    bash = tmp_path / "bash.exe"
    bash.write_text("")
    monkeypatch.setenv("FREEHAND_BASH", str(bash))
    monkeypatch.setattr(platform_compat, "_runs_bash", lambda path: True)
    assert platform_compat.find_bash() == str(bash)


@pytest.mark.parametrize("stub", [r"C:\Users\me\AppData\Local\Microsoft\WindowsApps\bash.exe",
                                  r"C:\Users\me\AppData\Local\Microsoft\windowsapps\bash.exe"])
def test_find_bash_rejects_the_windowsapps_stub(monkeypatch, tmp_path, stub):
    monkeypatch.setattr(platform_compat, "IS_WINDOWS", True)
    monkeypatch.delenv("FREEHAND_BASH", raising=False)
    for name in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        monkeypatch.setenv(name, str(tmp_path / name))
    monkeypatch.setattr(platform_compat.shutil, "which",
                        lambda name: stub if name == "bash" else None)
    monkeypatch.setattr(platform_compat, "_runs_bash", lambda path: True)
    assert platform_compat.find_bash() is None


def test_find_bash_uses_the_git_install_layout(monkeypatch, tmp_path):
    monkeypatch.setattr(platform_compat, "IS_WINDOWS", True)
    monkeypatch.delenv("FREEHAND_BASH", raising=False)
    git = tmp_path / "Git" / "cmd" / "git.exe"
    bash = tmp_path / "Git" / "bin" / "bash.exe"
    git.parent.mkdir(parents=True)
    bash.parent.mkdir(parents=True)
    git.write_text("")
    bash.write_text("")
    monkeypatch.setattr(platform_compat.shutil, "which", lambda name: str(git) if name == "git" else None)
    monkeypatch.setattr(platform_compat, "_runs_bash",
                        lambda path: os.path.normcase(path) == os.path.normcase(str(bash)))
    assert platform_compat.find_bash() == str(bash)


def test_popen_kwargs_are_platform_specific(monkeypatch):
    monkeypatch.setattr(platform_compat, "IS_WINDOWS", True)
    assert platform_compat.popen_kwargs() == {"creationflags": platform_compat.CREATE_NEW_PROCESS_GROUP}
    monkeypatch.setattr(platform_compat, "IS_WINDOWS", False)
    assert platform_compat.popen_kwargs() == {"start_new_session": True}


def test_kill_process_tree_uses_taskkill_on_windows(monkeypatch):
    monkeypatch.setattr(platform_compat, "IS_WINDOWS", True)
    seen = {}
    monkeypatch.setattr(platform_compat.subprocess, "run", lambda args, **kw: seen.update(args=args))
    proc = type("P", (), {"pid": 4242})()
    platform_compat.kill_process_tree(proc)
    assert seen["args"] == ["taskkill", "/F", "/T", "/PID", "4242"]


def test_kill_process_tree_uses_killpg_on_posix(monkeypatch):
    monkeypatch.setattr(platform_compat, "IS_WINDOWS", False)
    seen = {}
    monkeypatch.setattr(platform_compat.os, "killpg", lambda pid, sig: seen.update(pid=pid, sig=sig), raising=False)
    proc = type("P", (), {"pid": 4242})()
    platform_compat.kill_process_tree(proc)
    assert seen == {"pid": 4242, "sig": platform_compat.SIGKILL}


def test_default_workdir(monkeypatch):
    monkeypatch.setattr(platform_compat, "IS_WINDOWS", True)
    monkeypatch.setattr(platform_compat.os, "getcwd", lambda: r"C:\work")
    assert platform_compat.default_workdir() == r"C:\work"
    monkeypatch.setattr(platform_compat, "IS_WINDOWS", False)
    assert platform_compat.default_workdir() == "/app"
