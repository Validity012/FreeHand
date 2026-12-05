# FreeHand Native Windows Port Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fork `microsoft/FreeHand` as `Validity012/FreeHand` and make the whole product work natively on Windows 10/11 x64: CLI, web interface, integrated terminals, desktop installer, and full core test suite.

**Architecture:** Phase 1 adds one stdlib-only compatibility module under `src/freehand/runtime/` that resolves a real bash, isolates child processes, kills process trees, and chooses the default work directory; every POSIX-only process call routes through it while macOS/Linux branches stay equivalent. Phase 2 adds a ConPTY-backed Windows terminal, an Electron Windows build, and Windows core-suite/CI parity.

**Tech Stack:** Python 3.10+ (runtime stays 3.9-compatible and stdlib-only), `uv`, `pytest`, `prompt_toolkit`, `rich`, `pywinpty` (Windows-only), Git for Windows, PowerShell 5.1, Electron 45, `electron-builder` 26, GitHub Actions.

**Spec:** The user's request ("fork and setup for windows") plus the recon findings below. This plan is the design record; there is no separate spec file.

## Context and Decisions

Recon on 2026-12-05 against `microsoft/FreeHand@a60d2bf`:

- `src/freehand/cli.py:1064-1073` hard-blocks every native Windows command except `--help`/`--version`.
- `README.md:50-51` claims macOS/Linux plus WSL2; native Windows is "coming soon". CI runs `ubuntu-latest` and `macos-latest` only.
- This machine has Git for Windows, `uv 0.13.9`, Python 3.13, and `gh` authenticated as `Validity012` with `repo` scope.
- No WSL distro is installed. Native is the chosen target, so WSL is not a dependency.
- `shutil.which("bash")` resolves `C:\Users\chriv\AppData\Local\Microsoft\WindowsApps\bash.exe` first. That is the WSL launcher and exits with "no installed distributions". A native port must explicitly prefer Git Bash.
- Baseline: `uv run pytest -q tests/test_runtime.py` fails immediately on Windows because the WSL stub is picked; 5 failures in 16s.
- `fcntl` imports are already guarded. `terminals.py` already refuses non-POSIX. `server.py` already has Windows branches for open/reveal. MCP guards `AF_UNIX`.
- Remaining POSIX leaks: `os.killpg`/`signal.SIGKILL` in the bash tool, cancel, user `!command`, and Copilot bridge; `start_new_session`; `bash -lc` resolution; `/app` fallback; clipboard; hooks; workbench open-folder/editor; doctor's `chmod` advice.
- ConPTY is feasible: `pywinpty 3.1.2` installed on this machine, spawned `cmd.exe`, read `echo conpty-ok`, and accepted `setwinsize(40, 120)` during recon.
- Desktop is partly Windows-ready already: `desktop/main.js` handles the Windows development CLI and taskbar notifications. The missing pieces are packaging (`win`/NSIS, `.exe` bundle path), update metadata, icons, and the release matrix.
- The user dropped WSL2 from scope after choosing native. No WSL setup or verification is part of this plan.

**Decisions made here (user picked the native approach, then asked to include the former out-of-scope items):**

- Shell provider is Git for Windows. `FREEHAND_BASH` overrides detection. Never execute the `WindowsApps` WSL stub as bash.
- Process trees are killed with `taskkill /F /T /PID` on Windows; POSIX keeps `killpg`.
- Phase 1 installs the CLI with `uv tool install` from the fork, wrapped by `install.ps1`.
- Phase 2 enables integrated terminals through `pywinpty`/ConPTY (Windows-only dependency), builds an unsigned NSIS desktop installer for Windows, and makes the full `--suite=core` suite pass on Windows (POSIX-only tests may skip with a reason).
- The GitHub fork is the source of truth; upstream Microsoft remains untouched beyond the `upstream` remote.

## Global Constraints

- `src/freehand/runtime/` must stay standard-library-only and import on Python 3.9; the only new dependency allowed is the Windows-only `pywinpty` marker.
- Top-level package remains Python 3.10+.
- macOS/Linux behavior must not change. Run their existing tests before and after.
- Do not change `src/freehand/prompt.md` or the model-facing tool descriptions. The only model-facing change allowed is the shell name in `session.environment()` and the new missing-bash error text.
- Lines at most 120 characters. `uv run pyflakes src tests` must print nothing.
- Tests are offline; never call a real model API. Commit only the files named in each task.
- Version stays `0.1.2` unless the user asks for a release bump.
- `pywinpty>=3.1.2` is allowed only under `sys_platform == "win32"`; macOS/Linux dependency sets stay unchanged.
- Windows desktop installers are unsigned previews (NSIS); code signing is not required for this plan.
- Still out of scope: upstream PR, PyPI release, signed Windows distribution.

## Review Focus

1. **Bash resolution:** on a machine with both Git Bash and the WindowsApps stub, the tool must run Git Bash and must not spawn the WSL launcher. `FREEHAND_BASH` must win.
2. **Process-tree teardown:** timeout, cancel, Ctrl-C, and session close must kill descendants. `bash.exe` dying while `sleep`, `node`, or `python` survives is a failure.
3. **Paths and encoding:** drive letters, spaces, non-ASCII characters, and UTF-8 tool output must survive `Popen`, redirection, and JSON transcripts.
4. **Windows web surface:** before ConPTY, starting a terminal returns a clear 409 and the UI hides it; after ConPTY, the same action starts a real interactive shell.
5. **ConPTY lifecycle:** terminal resize, Ctrl-C, close, output truncation, and owner isolation behave like the POSIX terminal; no leaked ConPTY handles.
6. **Desktop packaging:** the Windows installer contains `freehand.exe`, starts the bundled server, and finds the service, CLI, editor, and update metadata on Windows paths.
7. **Test parity:** every `test_workbench.py`-style POSIX assumption is either fixed or skipped with a reason; no unexplained Windows failures remain in `--suite=core`.
8. **POSIX preservation:** every changed shared call site has an unchanged POSIX branch, and the macOS/Linux suite still passes.

---

### Task 1: Create the fork, workspace, and baseline

**Files:**
- Create: `C:\Users\chriv\source\FreeHand` (clone)
- Create: `C:\Users\chriv\source\freehand-windows-baseline.txt` (untracked log)
- Copy: this plan to `docs/superpowers/plans/2026-12-05-freehand-windows-native.md`

**Interfaces:**
- Produces: fork `Validity012/FreeHand`, remote `origin` = fork, remote `upstream` = Microsoft, branch `windows-native`, synced uv environment.

- [ ] **Step 1: Create the GitHub fork**

Run:
```powershell
gh repo fork microsoft/FreeHand --clone=false
gh repo view Validity012/FreeHand --json name,parent,defaultBranchRef
```
Expected: `"name":"FreeHand"`, `"parent":{"name":"FreeHand"...}`, default branch `main`.

- [ ] **Step 2: Clone and configure remotes**

Run:
```powershell
New-Item -ItemType Directory -Force C:\Users\chriv\source | Out-Null
git clone https://github.com/Validity012/FreeHand.git C:\Users\chriv\source\FreeHand
Set-Location C:\Users\chriv\source\FreeHand
git remote add upstream https://github.com/microsoft/FreeHand.git
git switch -c windows-native
git remote -v
```
Expected: `origin` points at `Validity012/FreeHand`, `upstream` at `microsoft/FreeHand`, branch `windows-native`.

- [ ] **Step 3: Put the plan in the repo and commit it**

```powershell
New-Item -ItemType Directory -Force docs\superpowers\plans | Out-Null
Copy-Item C:\Users\chriv\source\2026-12-05-freehand-windows-native-plan.md docs\superpowers\plans\2026-12-05-freehand-windows-native.md
git add docs/superpowers/plans/2026-12-05-freehand-windows-native.md
git commit -m "docs: add Windows-native port plan"
```

- [ ] **Step 4: Sync the development environment**

```powershell
uv sync --extra dev --python 3.12
uv run --no-sync python -c "import freehand, sys; print(freehand.__version__, sys.version)"
```
Expected: `0.1.2 3.12.x ...`.

- [ ] **Step 5: Record the baseline**

```powershell
uv run --no-sync pytest -q --suite=core -p no:cacheprovider *> C:\Users\chriv\source\freehand-windows-baseline.txt
```
Expected: failures. Known first failures: `tests/test_runtime.py` cannot find `hello.txt` because the bash tool runs the WSL stub. Do not fix anything in this task; just save the log.

---

### Task 2: Add the platform compatibility module

**Files:**
- Create: `src/freehand/runtime/platform_compat.py`
- Create: `tests/test_platform_compat.py`

**Interfaces:**
- Produces:
  - `IS_WINDOWS: bool` (module constant, monkeypatchable in tests)
  - `def is_windows() -> bool`
  - `def find_bash() -> str | None`
  - `def popen_kwargs() -> dict[str, Any]`
  - `def kill_process_tree(proc: subprocess.Popen) -> None`
  - `def default_workdir() -> str`
- Consumed by: `runtime/agent.py`, `inputs.py`, `hooks.py`, `cli.py`, `session.py`, `daemon.py`, `mcp.py`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_platform_compat.py` with:

```python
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


def test_find_bash_rejects_the_windowsapps_stub(monkeypatch, tmp_path):
    monkeypatch.setattr(platform_compat, "IS_WINDOWS", True)
    monkeypatch.delenv("FREEHAND_BASH", raising=False)
    for name in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        monkeypatch.setenv(name, str(tmp_path / name))
    monkeypatch.setattr(platform_compat.shutil, "which",
                        lambda name: r"C:\Users\me\AppData\Local\Microsoft\WindowsApps\bash.exe"
                        if name == "bash" else None)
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
    monkeypatch.setattr(platform_compat, "_runs_bash", lambda path: os.path.normcase(path) == os.path.normcase(str(bash)))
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
```

- [ ] **Step 2: Run the tests and confirm they fail**

Run: `uv run --no-sync pytest -q tests/test_platform_compat.py`
Expected: collection/import failure because `platform_compat` does not exist.

- [ ] **Step 3: Implement `platform_compat.py`**

Create `src/freehand/runtime/platform_compat.py` with:

```python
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
```

- [ ] **Step 4: Run the tests and lint**

Run:
```powershell
uv run --no-sync pytest -q tests/test_platform_compat.py
uv run --no-sync pyflakes src/freehand/runtime/platform_compat.py tests/test_platform_compat.py
```
Expected: all pass; pyflakes prints nothing.

- [ ] **Step 5: Commit**

```powershell
git add src/freehand/runtime/platform_compat.py tests/test_platform_compat.py
git commit -m "feat: add Windows process and bash compatibility helpers"
```

---

### Task 3: Unblock the CLI and fix doctor/environment output

**Files:**
- Modify: `src/freehand/cli.py:890-940` (doctor), `src/freehand/cli.py:1062-1075` (remove the block)
- Modify: `src/freehand/session.py:848-856` (`environment`)
- Modify: `tests/test_ux_matrix.py:61-72`
- Create: `tests/test_windows_cli.py`

**Interfaces:**
- Consumes: `platform_compat.find_bash`, `platform_compat.is_windows`.
- Produces: `freehand` starts natively on Windows; `freehand doctor` reports the resolved Git Bash and does not suggest `chmod` on Windows.

- [ ] **Step 1: Replace the WSL-guidance test**

In `tests/test_ux_matrix.py`, replace `test_windows_shows_friendly_wsl2_guidance_instead_of_crashing` with:

```python
def test_windows_reaches_the_normal_command_path(monkeypatch, capsys):
    import sys
    from freehand import cli

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(cli, "run_interactive", lambda *args, **kwargs: 0)
    assert cli.main([]) == 0
    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])
    assert exc.value.code == 0
    assert "WSL2" not in capsys.readouterr().err
```

Create `tests/test_windows_cli.py`:

```python
from freehand import cli
from freehand.runtime import platform_compat


def test_doctor_reports_the_resolved_bash(monkeypatch, capsys, isolated_home):
    monkeypatch.setattr(platform_compat, "find_bash", lambda: r"C:\Program Files\Git\bin\bash.exe")
    assert cli.main(["doctor"]) in (0, 1)
    out = capsys.readouterr().out
    assert "bash.exe" in out
    assert "chmod 600" not in out
```

- [ ] **Step 2: Run the new tests and confirm they fail**

Run:
```powershell
uv run --no-sync pytest -q tests/test_ux_matrix.py::test_windows_reaches_the_normal_command_path tests/test_windows_cli.py
```
Expected: both fail; the first gets the WSL block, the second reports the WindowsApps stub or emits `chmod` advice.

- [ ] **Step 3: Remove the block and use the resolver**

In `src/freehand/cli.py`:

- Delete the `if sys.platform == "win32" and not any(...)` block at the top of `main()`.
- Import `from freehand.runtime import platform_compat`.
- In `cmd_doctor`, replace:

```python
shell_bin = shutil.which("bash") or shutil.which("sh")
```

with:

```python
shell_bin = platform_compat.find_bash()
```

- In `cmd_doctor`, guard the credentials mode check:

```python
for fname in ("auth.json", "web.json"):
    fp = home / fname
    if not fp.exists():
        continue
    if platform_compat.is_windows():
        row(None, fname, "Windows ACLs are not checked")
        continue
    mode = stat.S_IMODE(fp.stat().st_mode)
    safe = (mode & 0o077) == 0
    row(safe, fname, f"mode {oct(mode)}" + ("" if safe else f" (too open; run `chmod 600 {fp}`)"))
```

- In the `tools` row, compute:

```python
if sys.platform == "darwin":
    clip = "osascript"
elif platform_compat.is_windows():
    clip = "powershell.exe"
else:
    clip = shutil.which("wl-paste") or shutil.which("xclip") or "none"
```

In `src/freehand/session.py`, change `environment()`:

```python
from freehand.runtime import platform_compat

shell_path = platform_compat.find_bash() or os.environ.get("SHELL") or "sh"
shell = Path(shell_path).name
```

Keep the rest of the line (`(commands run in bash -lc)`) unchanged.

- [ ] **Step 4: Run the tests and lint**

```powershell
uv run --no-sync pytest -q tests/test_ux_matrix.py tests/test_windows_cli.py
uv run --no-sync pyflakes src/freehand/cli.py src/freehand/session.py tests/test_ux_matrix.py tests/test_windows_cli.py
```
Expected: pass; no pyflakes output.

- [ ] **Step 5: Commit**

```powershell
git add src/freehand/cli.py src/freehand/session.py tests/test_ux_matrix.py tests/test_windows_cli.py
git commit -m "feat: start Freehand natively on Windows"
```

---

### Task 4: Run the bash tool through Git Bash and kill process trees

**Files:**
- Modify: `src/freehand/runtime/agent.py` (imports, `cancel`, `tool_bash`, any remaining `killpg`/`start_new_session`)
- Modify: `src/freehand/inputs.py` (`run_shell`, `stop_shell`, `clipboard_image`)
- Modify: `src/freehand/hooks.py` (`run_event`)
- Modify: `src/freehand/daemon.py`, `src/freehand/mcp.py` (`start_new_session` call sites)
- Modify: `tests/fakes.py` (`run_runner`, image script)
- Modify: `tests/test_runtime.py`, `tests/test_inputs.py`

**Interfaces:**
- Consumes: `platform_compat.find_bash`, `platform_compat.popen_kwargs`, `platform_compat.kill_process_tree`, `platform_compat.default_workdir`.
- Produces: the model's bash tool, the user's `!command`, hooks, MCP daemons, and the web daemon all use the resolved shell and Windows-safe process teardown.

- [ ] **Step 1: Add the failing Windows bash tests**

In `tests/test_runtime.py` add:

```python
def test_bash_tool_reports_a_missing_bash(monkeypatch, tmp_path):
    srv = FakeResponses([[call("bash", 1, command="echo hi")], [say("ok")]])
    try:
        h = make_session(tmp_path, srv.url)
        mod = load_runtime(h)
        monkeypatch.setattr(mod._platform, "find_bash", lambda: None)
        assert mod.Agent(h).run() == 0
    finally:
        srv.close()
    outs = [i["output"] for i in transcript(h) if i.get("type") == "function_call_output"]
    assert "no bash" in outs[0].lower()
```

```python
def test_bash_timeout_kills_a_spawned_child(tmp_path):
    marker = tmp_path / "work" / "child-alive.txt"
    command = f"(sleep 3; echo late > {marker.name}) & wait"
    srv = FakeResponses([[call("bash", 1, command=command, timeout_s=1)], [say("ok")]])
    try:
        h = make_session(tmp_path, srv.url)
        assert load_runtime(h).Agent(h).run() == 0
    finally:
        srv.close()
    import time
    time.sleep(3.5)
    assert not (tmp_path / "work" / marker.name).exists()
```

In `tests/test_inputs.py` add:

```python
def test_windows_clipboard_reads_powershell(monkeypatch):
    from freehand import inputs
    import base64
    png = b"\x89PNG\r\n\x1a\n"
    seen = {}

    def fake_run(args, **kwargs):
        seen["args"] = args
        return type("R", (), {"returncode": 0, "stdout": base64.b64encode(png).decode()})()

    monkeypatch.setattr(inputs.sys, "platform", "win32")
    monkeypatch.setattr(inputs.subprocess, "run", fake_run)
    assert inputs.clipboard_image() == png
    assert "powershell.exe" in seen["args"][0].lower()
```

- [ ] **Step 2: Run them and confirm they fail**

```powershell
uv run --no-sync pytest -q tests/test_runtime.py::test_bash_tool_reports_a_missing_bash tests/test_runtime.py::test_bash_timeout_kills_a_spawned_child tests/test_inputs.py::test_windows_clipboard_reads_powershell
```
Expected: all fail; the timeout test leaves `child-alive.txt` because only bash is killed or the WSL stub ran.

- [ ] **Step 3: Change the runtime and input call sites**

In `src/freehand/runtime/agent.py`:

- In both import branches, import the sibling module:

```python
from . import platform_compat as _platform       # package mode
import platform_compat as _platform              # script/container mode
```

- `cancel()`: replace the `os.killpg(proc.pid, signal.SIGKILL)` try/except with `_platform.kill_process_tree(proc)`.
- `tool_bash()`:
  - Replace `cwd = self.cfg.get("workdir") or "/app"` with `cwd = self.cfg.get("workdir") or _platform.default_workdir()`.
  - Replace `shell = shutil.which("bash") or shutil.which("sh") or "bash"` with:

```python
shell = _platform.find_bash()
if shell is None:
    return ("bash: no bash executable found. Install Git for Windows "
            "(https://git-scm.com/download/win) or set FREEHAND_BASH to bash.exe.")
```

  - Replace `start_new_session=True` with `**_platform.popen_kwargs()`.
  - Replace each `os.killpg(p.pid, signal.SIGKILL)` try/except with `_platform.kill_process_tree(p)`.
- Remove now-unused `signal`/`shutil` imports only if pyflakes reports them.

In `src/freehand/inputs.py`:

- Import `from freehand.runtime import platform_compat`.
- `run_shell()`: resolve `bash = platform_compat.find_bash()`; if `None`, raise `RuntimeError("bash is required for !commands; install Git for Windows or set FREEHAND_BASH")`. Use `[bash, "-lc", command]` and `**platform_compat.popen_kwargs()`.
- `stop_shell()`: replace the two `os.killpg` calls with `platform_compat.kill_process_tree(proc)` and a final `proc.wait()`.
- `clipboard_image()`: add a Windows branch before the Linux branches:

```python
if sys.platform == "win32":
    script = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "$img = [System.Windows.Forms.Clipboard]::GetImage(); "
        "if ($img) { $ms = New-Object System.IO.MemoryStream; "
        "$img.Save($ms, [System.Drawing.Imaging.ImageFormat]::Png); "
        "[Convert]::ToBase64String($ms.ToArray()) }"
    )
    try:
        done = subprocess.run(["powershell.exe", "-NoProfile", "-STA", "-Command", script],
                              capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None
    import base64
    try:
        data = base64.b64decode(done.stdout.strip())
    except ValueError:
        return None
    return data if 0 < len(data) <= 4_000_000 else None
```

In `src/freehand/hooks.py`, keep POSIX behavior (`shell=True`) and use bash only on Windows:

```python
from freehand.runtime import platform_compat

bash = platform_compat.find_bash() if platform_compat.is_windows() else None
argv = [bash, "-lc", spec["command"]] if bash else spec["command"]
done = subprocess.run(argv, shell=bash is None, input=body, capture_output=True,
                      timeout=spec["timeout_s"], cwd=str(cwd) if cwd and cwd.is_dir() else None)
```

In `src/freehand/daemon.py` and `src/freehand/mcp.py`, replace `start_new_session=True` with `**platform_compat.popen_kwargs()` and import the helper.

In `tests/fakes.py`:

- `run_runner()`: on Windows run `[sys.executable, str(h / "src" / "agent.py")]`; elsewhere keep `[bash, str(h / "src" / "run.sh")]`.
- `IMAGE_INTO_TRANSCRIPT`: use `python` on Windows and `python3` on POSIX (the `uv run` PATH puts the venv first), so Git Bash runs the venv interpreter.
- In `run_runner`, pass `cwd=str(h)` for the direct `agent.py` invocation so the runtime resolves relative paths as `run.sh` does after `cd "$H"`.

- [ ] **Step 4: Run the targeted tests**

```powershell
uv run --no-sync pytest -q tests/test_runtime.py tests/test_inputs.py tests/test_platform_compat.py
```
Expected: pass. If `test_bash_timeout_kills_a_spawned_child` fails, verify `taskkill /F /T /PID` is reached and the child's PID is in the tree.

- [ ] **Step 5: Lint and commit**

```powershell
uv run --no-sync pyflakes src tests
git add src/freehand/runtime/agent.py src/freehand/inputs.py src/freehand/hooks.py src/freehand/daemon.py src/freehand/mcp.py tests/fakes.py tests/test_runtime.py tests/test_inputs.py
git commit -m "feat: run bash and child processes natively on Windows"
```

---

### Task 5: Make the web workbench safe on Windows

**Files:**
- Modify: `src/freehand/workbench.py` (terminal start, open-folder, editor)
- Modify: `src/freehand/server.py` (overview capability flag)
- Modify: `src/freehand/web/panels.js` (hide terminal entry when unsupported)
- Create: `tests/test_windows_workbench.py` (the existing `tests/test_workbench.py` terminal tests stay POSIX-only)

**Interfaces:**
- Consumes: `platform_compat.is_windows`.
- Produces: `overview()` includes `"terminal": bool`; terminal start returns `WorkbenchError(..., 409)` on Windows; open-folder works.

- [ ] **Step 1: Write the failing workbench test**

Create `tests/test_windows_workbench.py`:

```python
import pytest

from freehand import workbench
from test_server import Client


@pytest.fixture()
def client(tmp_path):
    c = Client(tmp_path / "project")
    yield c
    c.close()


def test_terminal_start_is_a_clear_409_on_windows(client, monkeypatch):
    class Refuse:
        def __init__(self, *args, **kwargs):
            raise ValueError("Integrated terminals currently require macOS or Linux.")

    monkeypatch.setattr(workbench, "Terminal", Refuse)
    status, data = client.request("/api/sessions", {})
    assert status == 200, data
    sid = data["id"]
    status, data = client.request("/api/workbench/terminal", {"session": sid, "action": "start"})
    assert status == 409
    assert "macOS or Linux" in data["error"]
```

- [ ] **Step 2: Run it and confirm it fails**

`uv run --no-sync pytest -q tests/test_windows_workbench.py`
Expected: `ValueError` escapes instead of `WorkbenchError`.

- [ ] **Step 3: Implement the Windows behavior**

- In `workbench.py`, wrap `Terminal(cwd, c.dir.name)`:

```python
try:
    term = Terminal(cwd, c.dir.name)
except ValueError as exc:
    raise WorkbenchError(str(exc), 409, code="unsupported") from None
```

- In `open-folder`:

```python
if sys.platform == "win32":
    os.startfile(str(cwd))
else:
    run(cwd, ["/usr/bin/open", str(cwd)] if sys.platform == "darwin" else ["xdg-open", str(cwd)])
```

- In the `editor` action and `server.py` editor launcher, run `.cmd` shims through `cmd.exe` on Windows:

```python
command = ["cmd.exe", "/c", *args] if sys.platform == "win32" else args
run(cwd, command)
```

- In `server.py::overview` (the `/api/state` payload, around line 410), add `"terminal": os.name == "posix"` to the returned dict.
- In `web/panels.js`, at the overview row (`panels.js:89-90`) and the drawer buttons (`panels.js:492-497`), skip the terminal entry when `view.overview?.terminal === false`. In `terminal.start()` (`panels.js:600`), return early with `status.textContent = tr("Integrated terminals require macOS or Linux.")` before posting.

- [ ] **Step 4: Verify**

```powershell
uv run --no-sync pytest -q tests/test_windows_workbench.py
node --check src/freehand/web/panels.js
```
Expected: pass and no syntax errors. Existing POSIX terminal tests in `tests/test_workbench.py` are intentionally not run on Windows.

- [ ] **Step 5: Manual web check**

```powershell
uv run --no-sync freehand web --no-open
```
Open the printed URL in Chrome. Expected: page loads; no Terminal entry in the overview; `POST /api/workbench` with `{"action":"terminal","operation":"start"}` returns 409 if invoked directly.

- [ ] **Step 6: Commit**

```powershell
git add src/freehand/workbench.py src/freehand/server.py src/freehand/web/panels.js tests/test_windows_workbench.py
git commit -m "feat: disable PTY terminals cleanly on Windows"
```

---

### Task 6: Add the PowerShell installer, docs, and Windows CI

**Files:**
- Create: `install.ps1`
- Create: `docs/windows.md`
- Modify: `pyproject.toml` (classifiers)
- Modify: `README.md`, `README.zh-CN.md`, `README.ja.md`, `README.ko.md`, `README.fr.md`, `README.es.md`, `docs/releasing.md`
- Modify: `desktop/README.md` only to keep the desktop app explicitly unsupported on Windows
- Modify: `CHANGELOG.md`
- Modify: `.github/workflows/ci.yml` (new `windows` job)
- Modify: `tests/test_packaging.py`, `tests/test_release_workflows.py`

**Interfaces:**
- Produces: `install.ps1 -Spec <path-or-url>` installs the fork through `uv tool install`; Windows docs; CI runs the Windows subset.

- [ ] **Step 1: Add the installer**

Create `install.ps1`:

```powershell
#Requires -Version 5.1
[CmdletBinding()]
param([string]$Spec = "git+https://github.com/Validity012/FreeHand@windows-native")

$ErrorActionPreference = "Stop"
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "Installing uv (https://docs.astral.sh/uv/)..."
    Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
    $env:Path = "$HOME\.local\bin;$env:Path"
}
uv tool install --upgrade --python 3.12 $Spec
$bin = (uv tool dir --bin)
if ($env:Path -notlike "*$bin*") {
    Write-Host "Add this to PATH for new terminals: $bin"
}
Write-Host "Next: freehand login   # or: freehand login openai | anthropic"
```

- [ ] **Step 2: Add Windows documentation**

Create `docs/windows.md` covering:

- Requirements: Windows 10 22H2/11 x64, Git for Windows (provides `bash.exe`), `uv`, Python 3.10+.
- Install: `.\install.ps1`, or `uv tool install --python 3.12 git+https://github.com/Validity012/FreeHand@windows-native`.
- `FREEHAND_BASH` override and `freehand doctor`.
- Phase 1 behavior: integrated terminals and the desktop installer are added by Tasks 8-9. Do not describe them as permanently unavailable.
- Trust/security: same as upstream; the bash tool runs with the user's permissions.

Update `README.md:50-51` to say Windows is supported natively through Git for Windows; keep the desktop app limitation. Add the equivalent sentence (in English) to the five localized READMEs, or replace their platform paragraph with a link to `docs/windows.md`; do not leave "coming soon" for the CLI.

Update `docs/releasing.md` CLI support line to include Windows. Leave `desktop/README.md`'s "Native Windows: coming soon" for the desktop app.

Add under `CHANGELOG.md` → `## [Unreleased]` → `### Added`:

```markdown
- Native Windows support for the CLI and web interface through Git for Windows' bash, with a PowerShell installer.
```

- [ ] **Step 3: Add the CI job**

In `.github/workflows/ci.yml`, add a `windows` job after `core`:

```yaml
  windows:
    name: Windows (${{ matrix.python }})
    needs: [scope, quality]
    if: needs.scope.outputs.full == 'true'
    timeout-minutes: 25
    strategy:
      fail-fast: false
      matrix:
        python: ["3.10", "3.12"]
    runs-on: windows-latest
    steps:
      - uses: actions/checkout@fbc6f3992d24b796d5a048ff273f7fcc4a7b6c09 # v5
      - uses: astral-sh/setup-uv@d0cc045d04ccac9d8b7881df0226f9e82c39688e # v6
      - uses: actions/setup-node@49933ea5288caeca8642d1e84afbd3f7d6820020 # v4
        with:
          node-version: "22"
      - run: uv sync --locked --extra dev --python ${{ matrix.python }}
      - run: npm ci
        working-directory: desktop
      - name: Use the runner's Git Bash
        run: echo "FREEHAND_BASH=$env:ProgramFiles\Git\bin\bash.exe" >> $env:GITHUB_ENV
      - run: >-
          uv run --no-sync pytest -q
          tests/test_platform_compat.py tests/test_windows_cli.py
          tests/test_runtime.py tests/test_windows_smoke.py
          tests/test_inputs.py tests/test_hardening.py
          tests/test_windows_workbench.py --maxfail=20
```

Keep the existing pinned SHAs; do not add unpinned third-party actions. The job inherits the workflow's `permissions: contents: read`.

Add an `install-ps1` job or a step in `windows`:

```yaml
      - name: Install from the fork
        run: .\install.ps1 -Spec .
      - run: $env:Path = "$HOME\.local\bin;$env:Path"; freehand --version
```

- [ ] **Step 4: Update packaging and workflow tests**

- `tests/test_packaging.py`: add a Windows-only test that runs `install.ps1 -Spec <tmp checkout>` with a fake `uv.cmd` on PATH and asserts the logged args contain `tool install --upgrade --python 3.12`.
- `tests/test_release_workflows.py`:
  - In `test_shared_checks_cover_supported_platforms...`, assert `job(source, "windows")` exists, contains `runs-on: windows-latest`, and runs `tests/test_platform_compat.py`.
  - In `test_desktop_build_node_requirement_matches_the_toolchain_and_docs`, stop requiring "coming soon" in `README.md` and `README.zh-CN.md`; assert they mention Windows and Git for Windows, and keep `desktop/README.md` asserting "coming soon".

- [ ] **Step 5: Verify the docs/CI contracts**

```powershell
uv run --no-sync pytest -q tests/test_packaging.py tests/test_release_workflows.py tests/test_ci.py
uv run --no-sync pyflakes src tests .github/scripts
```
Expected: pass; no pyflakes output. If a CI contract test rejects the new job, update only the contract test that encodes the old platform list.

- [ ] **Step 6: Commit**

```powershell
git add install.ps1 docs/windows.md pyproject.toml README.md README.zh-CN.md README.ja.md README.ko.md README.fr.md README.es.md docs/releasing.md desktop/README.md CHANGELOG.md .github/workflows/ci.yml tests/test_packaging.py tests/test_release_workflows.py
git commit -m "docs: add Windows install, limits, and CI"
```

---

### Task 7: End-to-end Windows verification and installation

**Files:**
- Create: `tests/test_windows_smoke.py`
- No product changes unless a smoke test exposes a bug.

**Interfaces:**
- Consumes: `tests.fakes.FakeResponses`, `tests.fakes.say`, `tests.fakes.call`, `freehand.cli`.
- Produces: proof that a headless CLI run executes a bash command and finishes on Windows.

- [ ] **Step 1: Add the native headless smoke test**

Create `tests/test_windows_smoke.py`:

```python
import os

import pytest

from fakes import FakeResponses, call, say
from freehand import cli


def test_native_headless_run_executes_a_bash_command(tmp_path, isolated_home, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FREEHAND_TEST_KEY", "test")
    srv = FakeResponses([[call("bash", 1, command="echo hello > hello.txt")], [say("done")]])
    try:
        rc = cli.main([
            "-p", "Create hello.txt containing hello.",
            "--provider", "openai-responses", "--model", "fake",
            "--api-base", srv.url, "--api-key-env", "FREEHAND_TEST_KEY",
        ])
    finally:
        srv.close()
    assert rc == 0
    assert (tmp_path / "hello.txt").read_text().strip() == "hello"
```

- [ ] **Step 2: Run the smoke test**

```powershell
uv run --no-sync pytest -q tests/test_windows_smoke.py
```
Expected: pass on Windows with Git Bash; on macOS/Linux it also passes.

- [ ] **Step 3: Run the full Windows-relevant suite**

```powershell
uv run --no-sync pytest -q tests/test_platform_compat.py tests/test_windows_cli.py tests/test_windows_smoke.py tests/test_runtime.py tests/test_inputs.py tests/test_hardening.py tests/test_windows_workbench.py
uv run --no-sync pyflakes src tests .github/scripts
```
Expected: pass; pyflakes silent.

- [ ] **Step 4: Install the fork as a tool**

```powershell
uv tool install --python 3.12 --force --editable C:\Users\chriv\source\FreeHand
$env:Path = "$HOME\.local\bin;$env:Path"
freehand --version
freehand doctor
```
Expected: `freehand 0.1.2`; doctor shows the Git Bash path, git, credentials state, and no `chmod` advice.

- [ ] **Step 5: Prove the installed command in a real project**

```powershell
New-Item -ItemType Directory -Force C:\Users\chriv\source\freehand-smoke | Out-Null
Set-Location C:\Users\chriv\source\freehand-smoke
freehand -p "Create hello.txt containing hello."
Get-Content hello.txt
```
Expected: `hello.txt` contains `hello`. This uses the real model and costs money; skip it if no credential is configured and rely on Step 2's fake-server proof instead.

- [ ] **Step 6: Interactive check (manual, user)**

```powershell
Set-Location C:\Users\chriv\source\freehand-smoke
freehand
```
Ask the model to list files, run a command, and exit. Expected: streaming Markdown, command output, and `/quit` all work in Windows Terminal. Report this as a manual check, not an automated one.

- [ ] **Step 7: Commit the smoke test**

```powershell
git add tests/test_windows_smoke.py
git commit -m "test: prove a native Windows headless run"
```

---

### Task 8: Integrated terminals on Windows (ConPTY)

**Files:**
- Modify: `src/freehand/terminals.py` (POSIX class, Windows class, factory, `alive`, `available`)
- Modify: `src/freehand/workbench.py:289,724-729`, `src/freehand/server.py:628` (`process.poll()` call sites)
- Modify: `src/freehand/server.py::overview` (`"terminal": Terminal.available()`)
- Modify: `pyproject.toml`, `uv.lock`, `THIRD_PARTY_NOTICES.md`
- Create: `tests/test_windows_terminal.py`
- Modify: `tests/test_windows_workbench.py`
- Modify: `docs/windows.md`, `CHANGELOG.md`, `.github/workflows/ci.yml`

**Interfaces:**
- Consumes: `pywinpty.PtyProcess` (`spawn`, `read`, `write`, `setwinsize`, `isalive`, `exitstatus`, `close`).
- Produces:
  - `Terminal.available() -> bool`
  - `Terminal(cwd, owner)` returns `_PosixTerminal` or `_WindowsTerminal`
  - `Terminal.alive() -> bool`
  - unchanged `read()`, `write(text)`, `resize(rows, cols)`, `close()`, `.id`, `.owner`, `.cwd`, `.name`.

- [ ] **Step 1: Add the Windows-only dependency**

```powershell
uv add "pywinpty>=3.1.2; sys_platform == 'win32'"
uv lock
uv sync --extra dev --python 3.12
uv run --no-sync python -c "import winpty; print('pywinpty ok')"
```
Expected: the marker installs pywinpty only on Windows; macOS/Linux lock resolution is unchanged.

- [ ] **Step 2: Write the failing ConPTY tests**

Create `tests/test_windows_terminal.py`:

```python
import os
import time

import pytest

from freehand.terminals import Terminal

pytestmark = pytest.mark.skipif(os.name != "nt", reason="ConPTY is Windows-only")


def wait_until(cond, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.02)
    raise AssertionError("timed out waiting for ConPTY output")


def test_conpty_terminal_runs_and_resizes(tmp_path):
    assert Terminal.available() is True
    term = Terminal(tmp_path, "owner")
    try:
        assert term.alive() is True
        term.write("echo conpty-ok\r\n")
        wait_until(lambda: "conpty-ok" in term.read()["output"])
        term.resize(40, 120)
        assert "conpty-ok" in term.read()["output"]
    finally:
        term.close()
```

In `tests/test_windows_workbench.py`, add `import os` and `import time` at the top, then add:

```python
def test_terminal_start_works_on_windows(client):
    from freehand.terminals import Terminal
    if os.name != "nt" or not Terminal.available():
        pytest.skip("ConPTY is unavailable")

    status, data = client.request("/api/sessions", {})
    assert status == 200, data
    sid = data["id"]
    status, term = client.request("/api/workbench/terminal", {"session": sid, "action": "start"})
    assert status == 200, term
    tid = term["id"]
    try:
        status, _ = client.request("/api/workbench/terminal",
                                   {"session": sid, "action": "input", "id": tid, "text": "echo conpty-workbench\r\n"})
        assert status == 200
        deadline = time.time() + 10
        output = ""
        while time.time() < deadline:
            status, data = client.request(f"/api/workbench/terminals?session={sid}&id={tid}")
            output = data["items"][0]["output"]
            if "conpty-workbench" in output:
                break
            time.sleep(0.05)
        assert "conpty-workbench" in output
    finally:
        client.request("/api/workbench/terminal", {"session": sid, "action": "close", "id": tid})
```

- [ ] **Step 3: Run them and confirm they fail**

```powershell
uv run --no-sync pytest -q tests/test_windows_terminal.py tests/test_windows_workbench.py::test_terminal_start_works_on_windows
```
Expected: `Terminal.available` is absent or the Windows path refuses with "require macOS or Linux".

- [ ] **Step 4: Implement the ConPTY terminal**

In `src/freehand/terminals.py`:

- Keep the current POSIX class but rename it `_PosixTerminal`; keep its `__init__` body and `process`.
- Add a guarded import:

```python
try:
    from winpty import PtyProcess as _WinPtyProcess
    _HAVE_PYWINPTY = True
except ImportError:                       # only possible on a Windows install missing its extra
    _WinPtyProcess = None
    _HAVE_PYWINPTY = False
```

- Add `alive()` to both classes:

```python
def alive(self) -> bool:
    return self.process.poll() is None          # POSIX

def alive(self) -> bool:
    return bool(self.process.isalive())         # Windows
```

- Add the factory and capability:

```python
class Terminal:
    def __new__(cls, cwd: Path, owner: str):
        if os.name == "nt":
            return _WindowsTerminal(cwd, owner)
        return _PosixTerminal(cwd, owner)

    @staticmethod
    def available() -> bool:
        return os.name == "posix" or _HAVE_PYWINPTY
```

- Implement `_WindowsTerminal` with the same public attributes and methods. Use `faithful` equivalents:

```python
class _WindowsTerminal:
    def __init__(self, cwd: Path, owner: str) -> None:
        if not _HAVE_PYWINPTY:
            raise ValueError("Integrated terminals on Windows require pywinpty; reinstall the Windows package.")
        self.id, self.owner, self.cwd, self.name = uuid.uuid4().hex, owner, str(cwd), ""
        self.lock = threading.Lock()
        self.output, self.offset = "", 0
        self.started = time.time()
        shell = (shutil.which("pwsh.exe") or shutil.which("powershell.exe")
                 or os.environ.get("COMSPEC") or "cmd.exe")
        env = {**os.environ, "TERM": "xterm-256color", "COLORTERM": "truecolor"}
        self.process = _WinPtyProcess.spawn([shell], cwd=str(cwd), env=env, dimensions=(30, 100))
        threading.Thread(target=self._read, daemon=True, name="freehand-terminal").start()

    def _read(self) -> None:
        try:
            while True:
                data = self.process.read(16384)
                if not data:
                    if not self.process.isalive():
                        break
                    continue
                with self.lock:
                    self.output += data
                    cut = max(0, len(self.output) - 1_000_000)
                    self.output = self.output[cut:]
                    self.offset += cut
        except (EOFError, OSError, ValueError):
            pass

    def alive(self) -> bool:
        return bool(self.process.isalive())

    def read(self, after: int = 0) -> dict[str, Any]:
        with self.lock:
            exit_code = None if self.process.isalive() else self.process.exitstatus
            return {"id": self.id, "cwd": self.cwd, "owner": self.owner, "started": self.started,
                    "name": self.name, "output": self.output[max(0, after - self.offset):],
                    "reset": after < self.offset, "cursor": self.offset + len(self.output),
                    "exit": exit_code}

    def write(self, text: str) -> None:
        if not self.process.isalive():
            raise ValueError("This terminal has exited. Start a new terminal.")
        if len(text.encode()) > 65536:
            raise ValueError("Terminal input is limited to 64 KB.")
        self.process.write(text)

    def resize(self, rows: int, cols: int) -> None:
        if self.process.isalive():
            self.process.setwinsize(max(2, min(rows, 200)), max(10, min(cols, 500)))

    def close(self) -> None:
        try:
            self.process.close(force=True)
        except Exception:  # noqa: BLE001
            pass
```

- Add `shutil` and `Any` imports if missing.
- Replace every `t.process.poll() is None` with `t.alive()` in `workbench.py` (file deletion check and `terminals_running`) and `server.py` (delete-session guard).
- In `server.py::overview`, replace the Task 5 capability with `"terminal": Terminal.available()`.
- In `tests/test_windows_workbench.py`, the 409 test still patches `Terminal` with `Refuse`, so it remains valid.

- [ ] **Step 5: Run the tests**

```powershell
uv run --no-sync pytest -q tests/test_windows_terminal.py tests/test_windows_workbench.py
```
Expected: pass on Windows with pywinpty; the 409 test still passes.

- [ ] **Step 6: Update docs, notices, and CI**

- `docs/windows.md`: replace "integrated terminals unavailable" with ConPTY behavior, default shell (`pwsh.exe`, then `powershell.exe`, then `cmd.exe`), and the `pywinpty` requirement.
- `CHANGELOG.md`: add "Integrated terminals on Windows use ConPTY through pywinpty."
- `THIRD_PARTY_NOTICES.md`: add a pywinpty MIT notice section.
- `.github/workflows/ci.yml` Windows job: add `tests/test_windows_terminal.py`.

- [ ] **Step 7: Manual web check**

Start `freehand web --no-open`, open the page, open the terminal drawer, run `Get-Location` (PowerShell), resize the window, press Ctrl-C, and close the tab. Expected: output, resize, interrupt, and close all work.

- [ ] **Step 8: Commit**

```powershell
git add src/freehand/terminals.py src/freehand/workbench.py src/freehand/server.py pyproject.toml uv.lock THIRD_PARTY_NOTICES.md tests/test_windows_terminal.py tests/test_windows_workbench.py docs/windows.md CHANGELOG.md .github/workflows/ci.yml
git commit -m "feat: add ConPTY terminals on Windows"
```

---

### Task 9: Native Windows desktop build

**Files:**
- Modify: `desktop/package.json` (`win`, `nsis`, `files`, `bundle:cli`)
- Modify: `desktop/main.js` (bundled `.exe`, PATH lookup, install hint, Windows package type)
- Modify: `desktop/updates.js` (Windows installer name and automatic update)
- Modify: `desktop/scripts/release-updates.js` (Windows assets and `latest.yml`)
- Create: `desktop/scripts/bundle-cli.js`; delete `desktop/scripts/bundle-cli.sh` after every caller moves
- Modify: `desktop/scripts/render-icons.py`, `desktop/build/icons.json`, add generated `desktop/build/icon.ico`
- Modify: `.github/workflows/desktop-release.yml`
- Modify: `desktop/README.md`, `README.md`, `docs/windows.md`
- Modify: `tests/desktop_updates.js`, `tests/desktop_release_updates.js`, `tests/test_brand_assets.py`, `tests/test_release_workflows.py`, `tests/test_ci.py`

**Interfaces:**
- Consumes: Task 8's ConPTY terminal code (bundled by PyInstaller), Task 1's fork.
- Produces: `npm run bundle:cli` on Windows and POSIX; `npm run dist` produces `desktop/dist/Freehand-<version>.exe`; update metadata `latest.yml`; release workflow matrix includes `windows-2022`.

- [ ] **Step 1: Cross-platform CLI bundling**

Create `desktop/scripts/bundle-cli.js`:

```js
const { spawnSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const root = path.resolve(__dirname, "..", "..");
const args = [
  "run", "--with", "pyinstaller", "pyinstaller", "--noconfirm", "--clean", "--onedir",
  "--name", "freehand", "--distpath", "desktop/runtime", "--workpath", "desktop/.pyinstaller",
  "--specpath", "desktop/.pyinstaller", "--collect-all", "freehand", "--collect-all", "anthropic",
  "--collect-all", "prompt_toolkit", "--collect-all", "rich",
  "--hidden-import", "freehand.terminal_child", "--hidden-import", "freehand.__main__",
  "desktop/bundle_entry.py",
];
// winpty exists only on Windows; asking PyInstaller to collect it elsewhere fails the build.
if (process.platform === "win32") args.splice(-1, 0, "--collect-all", "winpty");
const build = spawnSync(process.platform === "win32" ? "uv.exe" : "uv", args, { cwd: root, stdio: "inherit" });
if (build.status !== 0) process.exit(build.status ?? 1);
const exe = path.join(root, "desktop", "runtime", "freehand", process.platform === "win32" ? "freehand.exe" : "freehand");
const home = fs.mkdtempSync(path.join(os.tmpdir(), "freehand-bundle-"));
const check = spawnSync(exe, ["--version"], { cwd: root, stdio: "inherit", env: { ...process.env, FREEHAND_HOME: home } });
fs.rmSync(home, { recursive: true, force: true });
process.exit(check.status ?? 1);
```

Change `desktop/package.json` scripts to `"bundle:cli": "node scripts/bundle-cli.js"` and `"smoke": "node scripts/smoke.js"`. Create `desktop/scripts/smoke.js` so the environment variable is set on Windows too:

```js
const { spawnSync } = require("node:child_process");
const electron = require("electron");
const result = spawnSync(electron, ["."], {
  stdio: "inherit", env: { ...process.env, FREEHAND_DESKTOP_SMOKE: "1" },
});
process.exit(result.status ?? 1);
```

Delete `desktop/scripts/bundle-cli.sh`, and update every reference. If a POSIX-only consumer still needs the shell wrapper, keep a two-line shim; otherwise clean cutover.

- [ ] **Step 2: Windows packaging config**

In `desktop/package.json`:

```json
"win": {
  "icon": "build/icon.ico",
  "target": [{ "target": "nsis", "arch": ["x64"] }],
  "artifactName": "Freehand-${version}.${ext}"
},
"nsis": {
  "oneClick": false,
  "allowToChangeInstallationDirectory": true
}
```

Add `"build/icon.ico"` to `build.files`. Generate `icon.ico` in `desktop/scripts/render-icons.py`:

```python
ico = ROOT / "desktop/build/icon.ico"
icon.save(ico, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
```

Add `desktop/build/icon.ico` to the manifest hashes and to `tests/test_brand_assets.py` expectations (ICO header `\x00\x00\x01\x00`). Update `test_desktop_packages_use_the_current_icons` to assert `build["win"]["icon"] == "build/icon.ico"` and that the ICO is in `files`.

- [ ] **Step 3: Find the bundled CLI on Windows**

In `desktop/main.js`:

```js
const bundledName = process.platform === "win32" ? "freehand.exe" : "freehand";
const bundled = path.join(process.resourcesPath || __dirname, "freehand", bundledName);
...
const names = process.platform === "win32" ? ["freehand.exe"] : ["freehand"];
for (const name of names) {
  const candidate = path.join(dir, name);
  ...
}
```

Set `const INSTALL = process.platform === "win32"
  ? "powershell -ExecutionPolicy Bypass -Command \"irm https://raw.githubusercontent.com/Validity012/FreeHand/windows-native/install.ps1 | iex\""
  : "curl -LsSf ... | sh";` and use it in the missing-CLI dialog. Set `packageType` to `"nsis"` on Windows so the update path does not treat it as Linux/AppImage.

- [ ] **Step 4: Windows update discovery**

In `desktop/updates.js`:

```js
if (platform === "win32" && arch === "x64") return [`Freehand-${version}.exe`];
```

Allow automatic installation for `platform === "win32"` (NSIS) in the guard that currently allows `darwin` and Linux AppImage/deb. Keep `prepareMacInstall` macOS-only and keep the `freehandMacSigned` check macOS-only. Add Windows cases to `tests/desktop_updates.js`: installer URL, manual fallback for arm64, automatic NSIS update, and unsigned behavior.

In `desktop/scripts/release-updates.js`:

- Add `const win = [`Freehand-${version}.exe`]` to `assets()`.
- Add `["Freehand-windows-2022", "latest.yml", win]` to `sources`.
- Include Windows `.exe.blockmap` and `latest.yml` in the merged output and in `publish`'s expected list.
- Extend the manifest validation loop to `latest.yml`.
- Add Windows fixture and assertions to `tests/desktop_release_updates.js` (merged `latest.yml`, checksum count, `.exe` selection).

- [ ] **Step 5: Release workflow**

In `.github/workflows/desktop-release.yml`:

- Add `windows-2022` to the `package` matrix.
- Scope macOS signing secrets to macOS:

```yaml
env:
  CSC_LINK: ${{ runner.os == 'macOS' && secrets.MAC_CSC_LINK || '' }}
  CSC_KEY_PASSWORD: ${{ runner.os == 'macOS' && secrets.MAC_CSC_KEY_PASSWORD || '' }}
```
- Keep Linux packaging tools conditional on Linux.
- Split the build step by shell: the existing bash step gets `if: runner.os != 'Windows'`; add a Windows step:

```yaml
      - name: Build self-contained CLI and installer (Windows)
        if: runner.os == 'Windows'
        working-directory: desktop
        run: |
          npm run bundle:cli
          npx electron-builder --publish never `
            --config.extraMetadata.freehandUpdateChannel="$env:RELEASE_CHANNEL" `
            --config.extraMetadata.freehandMacSigned="$env:MAC_SIGNED"
```
- Upload `desktop/dist/*.exe`, `desktop/dist/latest.yml`, `desktop/dist/*.exe.blockmap`.
- Update `tests/test_release_workflows.py` to assert `windows-2022` in the matrix, the Windows assets, and `bundle-cli.js` (replace the old `bundle-cli.sh` assertion).

- [ ] **Step 6: Build and smoke-test locally**

```powershell
Set-Location C:\Users\chriv\source\FreeHand\desktop
npm ci
npm run bundle:cli
npm run app          # development build; or: npm run dist for the NSIS installer
npm run smoke
```
Expected: `desktop/dist/win-unpacked/Freehand.exe` (development) and `desktop/dist/Freehand-0.1.2.exe` (installer). `npm run smoke` prints one JSON line about the loaded page.

If `npm run smoke` needs a visible desktop session, run it interactively and report the visual result instead of claiming CI coverage. Add a Windows `desktop-smoke` job only if the runner can run Electron without a display.

- [ ] **Step 7: Commit**

```powershell
git add desktop/package.json desktop/package-lock.json desktop/main.js desktop/updates.js desktop/scripts/release-updates.js desktop/scripts/bundle-cli.js desktop/scripts/render-icons.py desktop/build/icons.json desktop/build/icon.ico .github/workflows/desktop-release.yml desktop/README.md README.md docs/windows.md tests/desktop_updates.js tests/desktop_release_updates.js tests/test_brand_assets.py tests/test_release_workflows.py tests/test_ci.py
git commit -m "feat: build an unsigned Windows desktop installer"
```

---

### Task 10: Full core-suite parity on Windows

**Files:**
- Modify: `.github/workflows/ci.yml` (Windows job runs the full core suite)
- Modify: `tests/test_workbench.py`, `tests/test_auth.py`, `tests/test_fullscreen.py`, `tests/test_terminal_theme.py`, `tests/test_terminal_startup_cleanup.py`, `tests/test_mcp_socket_paths.py`, and any other failure found
- Modify: `tests/test_release_workflows.py`, `tests/test_ci.py` if CI contracts change
- Modify: `docs/windows.md`, `CHANGELOG.md`

**Interfaces:**
- Produces: `uv run pytest -q --suite=core` passes on Windows with explicit POSIX-only skips; the CI `windows` job runs that command and uploads JUnit results.

- [ ] **Step 1: Run the full core suite on Windows and capture failures**

```powershell
uv run --no-sync pytest -q --suite=core -p no:cacheprovider --maxfail=50 *> C:\Users\chriv\source\freehand-windows-core.txt
```
Expected: failures from POSIX assumptions, not from the Phase 1/2 code. Triage into:
- Product bugs: fix in source; add a regression test.
- Test harness assumptions (`/bin/sh`, `python3`, symlinks, file modes, PTY): adapt to the Windows equivalents or skip with a reason.
- True POSIX-only behavior (POSIX PTY layout, Unix sockets, `chmod` modes): mark the module/test `@pytest.mark.skipif(os.name != "posix", reason=...)`.

- [ ] **Step 2: Adapt the known POSIX-only tests**

- `tests/test_fullscreen.py`, `tests/test_terminal_theme.py`: `pytestmark = pytest.mark.skipif(os.name != "posix", reason="drives a POSIX PTY")`.
- `tests/test_terminal_startup_cleanup.py`: skip on Windows; it monkeypatches `os.openpty`/`fcntl`.
- `tests/test_workbench.py`:
  - terminal interaction tests: skip on Windows (Task 8 covers ConPTY in `tests/test_windows_workbench.py`).
  - the `workbench.sqlite3` mode assertion: guard with `if os.name == "posix":`.
  - the symlink escape test: skip on Windows unless the test explicitly creates a junction.
- `tests/test_auth.py`: guard `stat` mode assertions with `os.name == "posix"`.
- `tests/test_mcp_socket_paths.py`: skip on Windows if `AF_UNIX` is unavailable; otherwise test the Windows socket path length.
- `tests/test_packaging.py` `install.sh` tests: skip on Windows; Task 6's `install.ps1` test covers the Windows path.

Do not skip a failure until you can name the Windows behavior that makes the test inapplicable.

- [ ] **Step 3: Re-run until green**

```powershell
uv run --no-sync pytest -q --suite=core -rs
```
Expected: `0 failed`, with a short `-rs` list of POSIX-only skips. Record the skip list in `docs/windows.md`.

- [ ] **Step 4: Promote the Windows CI job to the full core suite**

Change the `windows` job's pytest command to:

```yaml
      - run: >-
          uv run --no-sync pytest -q --suite=core -rs
          --durations=20 --junitxml=test-results/core-windows.xml
          -o faulthandler_timeout=120
      - uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02 # v4
        if: always()
        with:
          name: core-windows
          path: test-results/
          if-no-files-found: warn
          retention-days: 7
```

Update `tests/test_release_workflows.py` and `tests/test_ci.py` to assert the Windows job runs `--suite=core` and uploads its results. Keep the macOS/Linux `core` matrix unchanged.

- [ ] **Step 5: Prove no POSIX regression**

Run the same core suite on macOS/Linux CI:

```bash
uv run --no-sync pytest -q --suite=core
```
Expected: green.

- [ ] **Step 6: Commit**

```powershell
git add .github/workflows/ci.yml tests/test_workbench.py tests/test_auth.py tests/test_fullscreen.py tests/test_terminal_theme.py tests/test_terminal_startup_cleanup.py tests/test_mcp_socket_paths.py tests/test_release_workflows.py tests/test_ci.py docs/windows.md CHANGELOG.md
git commit -m "test: run the full core suite on Windows"
```

---

### Task 11: Final review and handoff

- [ ] **Step 1: Re-run the checks after the last edit**

```powershell
uv run --no-sync pytest -q --suite=core -rs
uv run --no-sync pytest -q tests/test_windows_terminal.py tests/test_windows_workbench.py
uv run --no-sync pyflakes src tests .github/scripts
node --check src/freehand/web/panels.js
npm --prefix desktop run test:build-deps
npm --prefix desktop run test:updates
npm --prefix desktop run bundle:cli
```
Expected: all green; pyflakes and node silent; the desktop bundle prints its version.

- [ ] **Step 2: Verify the desktop surface**

```powershell
npm --prefix desktop run smoke
```
Expected: smoke prints one JSON line. If the runner has no interactive desktop session, run it interactively and report that limitation.

- [ ] **Step 3: Review the diff for unintended POSIX changes**

```powershell
git diff upstream/main --stat
git diff upstream/main -- src/freehand/runtime/agent.py src/freehand/inputs.py src/freehand/workbench.py
```
Expected: POSIX branches still call `killpg`, `start_new_session`, and `/usr/bin/open` exactly as before; only Windows branches are new.

- [ ] **Step 4: Push only with explicit approval**

The repo's `AGENTS.md` says do not push unless asked. Ask the user before:

```powershell
git push -u origin windows-native
```

- [ ] **Step 5: Handoff**

Report:
- Fork URL and branch.
- Plan path in the repo.
- Installed command location and `freehand --version` output.
- Which checks ran and their results, including the full Windows core suite and the desktop smoke result.
- Remaining limitations: unsigned Windows desktop installer; upstream Microsoft has not been sent a PR; PyPI is not published.
