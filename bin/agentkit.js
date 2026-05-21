#!/usr/bin/env node

const { spawnSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");

const packageRoot = path.resolve(__dirname, "..");
const userArgs = process.argv.slice(2);

function pythonCandidates() {
  if (process.env.AGENTKIT_PYTHON) {
    return [{ command: process.env.AGENTKIT_PYTHON, prefixArgs: [] }];
  }
  if (process.platform === "win32") {
    return [
      { command: "python", prefixArgs: [] },
      { command: "py", prefixArgs: ["-3"] },
      { command: "python3", prefixArgs: [] }
    ];
  }
  return [
    { command: "python3", prefixArgs: [] },
    { command: "python", prefixArgs: [] }
  ];
}

function runAgentKit(candidate) {
  const args = [
    ...candidate.prefixArgs,
    "-m",
    "agentkit",
    ...userArgs
  ];
  const originalCwd = process.cwd();
  const hasLocalResources = fs.existsSync(path.join(originalCwd, "resources"));
  const env = {
    ...process.env,
    AGENTKIT_PROJECT_CWD: originalCwd,
    ...(hasLocalResources ? {} : { AGENTKIT_REPO_ROOT: packageRoot }),
    PYTHONPATH: process.env.PYTHONPATH
      ? `${packageRoot}${path.delimiter}${process.env.PYTHONPATH}`
      : packageRoot
  };
  return spawnSync(candidate.command, args, {
    cwd: originalCwd,
    env,
    stdio: "inherit"
  });
}

let lastError = null;
for (const candidate of pythonCandidates()) {
  const result = runAgentKit(candidate);
  if (result.error && result.error.code === "ENOENT") {
    lastError = result.error;
    continue;
  }
  if (result.error) {
    console.error(result.error.message);
    process.exit(1);
  }
  process.exit(result.status ?? 0);
}

console.error("agentkit requires Python 3.10 or newer on PATH.");
if (lastError) {
  console.error(lastError.message);
}
process.exit(1);
