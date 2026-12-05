# Freehand on Windows

Freehand runs natively on Windows 10 22H2 and Windows 11 x64. It uses Git for Windows'
`bash.exe` as the shell provider; WSL is not required.

## Requirements

- Windows 10 22H2 or Windows 11, x64.
- [Git for Windows](https://git-scm.com/download/win), which provides `bash.exe`.
- [uv](https://docs.astral.sh/uv/), which installs the Python Freehand needs.
- Windows Terminal or another terminal with ANSI/VT support for the interactive interface.

`freehand doctor` shows the resolved bash, Git, credentials and clipboard tool. If detection picks the
wrong shell, point Freehand at the right one:

```powershell
$env:FREEHAND_BASH = "C:\Program Files\Git\bin\bash.exe"
freehand doctor
```

Never point `FREEHAND_BASH` at `%LOCALAPPDATA%\Microsoft\WindowsApps\bash.exe`; that is the WSL launcher,
not a bash.

## Install

From this fork:

```powershell
.\install.ps1
```

Or install directly with uv:

```powershell
uv tool install --python 3.12 "git+https://github.com/Validity012/FreeHand@windows-native"
```

Then:

```powershell
freehand login          # Continue with ChatGPT, or: freehand login openai | anthropic
cd your\project
freehand
```

`freehand update` upgrades the uv tool installation from the same source.

## What works

- The interactive terminal interface, including streaming Markdown, interrupts, sessions, resume, undo and
  model switching.
- `freehand -p` headless runs, `freehand web`, `freehand doctor`, sessions, skills and MCP servers.
- The model's bash tool, `!command`, hooks, and snapshots through Git for Windows.
- Image attachments from a path and from the Windows clipboard.
- Integrated web terminals through ConPTY (`pywinpty`), defaulting to `pwsh.exe`, then `powershell.exe`, then
  `cmd.exe`.

The fork also builds an unsigned NSIS desktop installer. See [desktop/README.md](../desktop/README.md) for the
build and smoke-test commands; Windows SmartScreen may warn because the installer is unsigned.

## Security

The security model is the same as on macOS and Linux: there is no sandbox, and the model's commands run with
your permissions. Use a container or VM for code you do not trust.

## Known limitations

- The Windows desktop installer is not part of this phase; see [desktop/README.md](../desktop/README.md).
- POSIX-only test modules are skipped on Windows; the core suite runs on Windows CI.

## Tests

The core suite runs on Windows in two deterministic shards (CI uses the same split):

```powershell
uv run pytest -q --suite=core --shard=1/2
uv run pytest -q --suite=core --shard=2/2
```

Tests that need a POSIX console, POSIX signals/process groups, `fcntl` locks, symlinks, Unix sockets, or
`/bin/sh` skip on Windows with an explicit reason. The Windows-specific tests are
`tests/test_platform_compat.py`, `tests/test_windows_cli.py`, `tests/test_windows_smoke.py`,
`tests/test_windows_terminal.py`, and `tests/test_windows_workbench.py`.
