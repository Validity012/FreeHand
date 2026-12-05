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
const exe = path.join(root, "desktop", "runtime", "freehand",
  process.platform === "win32" ? "freehand.exe" : "freehand");
const home = fs.mkdtempSync(path.join(os.tmpdir(), "freehand-bundle-"));
const check = spawnSync(exe, ["--version"], { cwd: root, stdio: "inherit",
  env: { ...process.env, FREEHAND_HOME: home } });
fs.rmSync(home, { recursive: true, force: true });
process.exit(check.status ?? 1);
