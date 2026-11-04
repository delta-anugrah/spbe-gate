// managed by project-template: change it upstream
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const ROOT_DOCS = ["CLAUDE.md", "README.md", "CONTRIBUTING.md"];
const DOC_DIRS = ["docs", ".claude"];
const STANDARD = "docs/CODING-STANDARD.md";
const RULE_ID = /\b(?:SEC|PROD|DATA|SCALE|EFF|MAINT|GIT)-\d+\b/g;
const SKIPPED_START = /^(?:http|~|\$|-)/;
const SKIPPED_ANYWHERE = /[\s<*{@]/;
const FILE_EXTENSION = /\.[A-Za-z0-9]+$/;

/** @param {string} dir @returns {string[]} */
function markdownFiles(dir) {
  if (!existsSync(dir)) return [];
  return readdirSync(dir, { withFileTypes: true, recursive: true })
    .filter((entry) => entry.isFile() && entry.name.endsWith(".md"))
    .map((entry) => join(entry.parentPath, entry.name));
}

/** @param {string} root @returns {string[]} paths relative to root */
function listDocs(root) {
  const found = ROOT_DOCS.filter((name) => existsSync(join(root, name)));
  const nested = DOC_DIRS.flatMap((dir) => markdownFiles(join(root, dir)));
  return [...found, ...nested.map((file) => file.slice(root.length + 1))];
}

/** @param {string} text @returns {string} text without fenced code blocks */
function withoutFences(text) {
  let inFence = false;
  return text
    .split("\n")
    .filter((line) => {
      if (/^\s*(?:```|~~~)/.test(line)) inFence = !inFence;
      return !inFence && !/^\s*(?:```|~~~)/.test(line);
    })
    .join("\n");
}

/** @typedef {{ file: string; path: string }} MissingPath */

/** @param {string} span */
function isPathCandidate(span) {
  if (SKIPPED_START.test(span) || SKIPPED_ANYWHERE.test(span)) return false;
  return span.includes("/") || FILE_EXTENSION.test(span);
}

/** @param {string} text @returns {string[]} */
export function citedPaths(text) {
  const spans = [...withoutFences(text).matchAll(/`([^`\n]+)`/g)].map((match) => match[1] ?? "");
  return spans.filter(isPathCandidate);
}

/** @typedef {{ file: string; id: string }} UnknownRuleId */

/** @param {string} root @returns {Set<string>} */
function knownRuleIds(root) {
  const file = join(root, STANDARD);
  if (!existsSync(file)) return new Set();
  const rows = readFileSync(file, "utf8").matchAll(/^\| ([A-Z]+-\d+) \|/gm);
  return new Set([...rows].map((row) => row[1] ?? ""));
}

/** @param {string} root @returns {{ missingPaths: MissingPath[]; unknownRuleIds: UnknownRuleId[] }} */
export function checkDocs(root) {
  const known = knownRuleIds(root);
  /** @type {MissingPath[]} */
  const missingPaths = [];
  /** @type {UnknownRuleId[]} */
  const unknownRuleIds = [];
  for (const file of listDocs(root)) {
    const text = readFileSync(join(root, file), "utf8");
    for (const path of citedPaths(text)) {
      if (!existsSync(join(root, path))) missingPaths.push({ file, path });
    }
    for (const id of new Set(text.match(RULE_ID) ?? [])) {
      if (!known.has(id)) unknownRuleIds.push({ file, id });
    }
  }
  return { missingPaths, unknownRuleIds };
}

/** @param {string} root */
function main(root) {
  const { missingPaths, unknownRuleIds } = checkDocs(root);
  for (const { file, path } of missingPaths)
    process.stderr.write(`${file}: missing path ${path}\n`);
  for (const { file, id } of unknownRuleIds) process.stderr.write(`${file}: unknown rule ${id}\n`);
  return missingPaths.length + unknownRuleIds.length === 0 ? 0 : 1;
}

const [, entry = ""] = process.argv;
if (import.meta.url === pathToFileURL(entry).href) process.exitCode = main(process.cwd());
