// managed by project-template: change it upstream
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const USES = /^\s*(?:-\s+)?uses:\s*(?<ref>\S+)(?<rest>.*)$/;
const PINNED = /^[\w.-]+\/[\w.-]+(?:\/[\w./-]+)?@[0-9a-f]{40}$/;
const JOB_KEY = /^ {2}[\w-]+:\s*$/;

/** @param {string[]} lines @param {number} start @returns {string} */
function stepBlock(lines, start) {
  const indent = (lines[start] ?? "").search(/\S/);
  const end = lines.findIndex(
    (line, i) => i > start && /^\s*- /.test(line) && line.search(/\S/) <= indent,
  );
  return lines.slice(start, end === -1 ? undefined : end).join("\n");
}

/** @param {string[]} lines @returns {string[][]} */
function jobBlocks(lines) {
  const first = lines.findIndex((line) => line === "jobs:");
  if (first === -1) return [];
  const body = lines.slice(first + 1);
  const starts = body.flatMap((line, i) => (JOB_KEY.test(line) ? [i] : []));
  return starts.map((from, n) => body.slice(from, starts[n + 1]));
}

/** @param {string[]} lines @param {string} file @returns {string[]} */
function checkUses(lines, file) {
  return lines.flatMap((line, i) => {
    const match = USES.exec(line);
    const { ref, rest = "" } = match?.groups ?? {};
    if (ref === undefined || ref.startsWith("./")) return [];
    if (!PINNED.test(ref)) return [`${file}: ${ref} must pin to a full commit SHA`];
    const found = [];
    if (!/#\s*v\d/.test(rest)) found.push(`${file}: ${ref} needs a version comment (# vX.Y.Z)`);
    if (
      ref.startsWith("actions/checkout@") &&
      !/persist-credentials:\s*false/.test(stepBlock(lines, i))
    ) {
      found.push(`${file}: actions/checkout needs persist-credentials: false`);
    }
    return found;
  });
}

/** @param {string[]} code @param {string} file @returns {string[]} */
function checkTopLevel(code, file) {
  const found = [];
  const permissions = code.find((line) => /^permissions:/.test(line));
  if (permissions === undefined) found.push(`${file}: top-level permissions is missing`);
  else if (!/^permissions:\s*\{\s*\}\s*$/.test(permissions)) {
    found.push(`${file}: top-level permissions must be exactly {}`);
  }
  if (code.some((line) => /\bpull_request\b/.test(line))) {
    const start = code.findIndex((line) => /^concurrency:/.test(line));
    const block = start === -1 ? [] : code.slice(start + 1).filter((line) => /^\s/.test(line));
    if (!block.some((line) => /^\s+cancel-in-progress:\s*\S/.test(line))) {
      found.push(`${file}: pull_request workflows need concurrency with cancel-in-progress`);
    }
  }
  return found;
}

/** @param {string} text @param {string} file @returns {string[]} */
export function checkWorkflow(text, file) {
  const lines = text.split("\n");
  const code = lines.filter((line) => !line.trimStart().startsWith("#"));
  const found = checkTopLevel(code, file);
  if (code.some((line) => /\bpull_request_target\b/.test(line))) {
    found.push(`${file}: pull_request_target is not allowed`);
  }
  for (const job of jobBlocks(lines)) {
    const isCall = job.some((line) => /^ {4}uses:/.test(line));
    if (!isCall && !job.some((line) => /^ {4}timeout-minutes:/.test(line))) {
      found.push(`${file}: job ${(job[0] ?? "").trim().replace(/:$/, "")} needs timeout-minutes`);
    }
  }
  return [...found, ...checkUses(lines, file)];
}

/** @param {string} dir */
function main(dir) {
  const files = readdirSync(dir).filter((name) => /\.ya?ml$/.test(name));
  const found = files.flatMap((name) => checkWorkflow(readFileSync(join(dir, name), "utf8"), name));
  for (const message of found) process.stderr.write(`${message}\n`);
  return found.length === 0 ? 0 : 1;
}

const [, entry = "", dir = ".github/workflows"] = process.argv;
if (import.meta.url === pathToFileURL(entry).href) process.exitCode = main(dir);
