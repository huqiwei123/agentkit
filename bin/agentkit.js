#!/usr/bin/env node

const { spawnSync } = require("node:child_process");
const path = require("node:path");

const packageRoot = path.resolve(__dirname, "..");
const userArgs = process.argv.slice(2);

function hasRepoArgument(args) {
  return args.some((arg) => arg === "--repo" || arg.startsWith("--repo="));
}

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
    ...(hasRepoArgument(userArgs) ? [] : ["--repo", packageRoot]),
    ...userArgs
  ];
  const env = {
    ...process.env,
    PYTHONPATH: process.env.PYTHONPATH
      ? `${packageRoot}${path.delimiter}${process.env.PYTHONPATH}`
      : packageRoot
  };
  return spawnSync(candidate.command, args, {
    cwd: process.cwd(),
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
