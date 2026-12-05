const { spawnSync } = require("node:child_process");
const electron = require("electron");
const result = spawnSync(electron, ["."], {
  stdio: "inherit", env: { ...process.env, FREEHAND_DESKTOP_SMOKE: "1" },
});
process.exit(result.status ?? 1);
