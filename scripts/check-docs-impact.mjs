// managed by project-template: change it upstream
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const DOCS_MAP = "docs/DOCS-MAP.md";
const WAIVER = /^- Docs: not needed: (\S.*)$/m;
const GLOB_TOKEN = /\*\*\/|\*\*|\*|\?|[.+^${}()|[\]\\]/g;
/** @type {Record<string, string>} */
const GLOB_PARTS = { "**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]" };

/** @param {string} glob @returns {RegExp} */
export function globToRegExp(glob) {
  const source = glob.replace(GLOB_TOKEN, (token) => GLOB_PARTS[token] ?? `\\${token}`);
  return new RegExp(`^${source}$`);
}

/** @typedef {{ area: string; docs: string[] }} DocsRule */

/** @param {string} markdown @returns {DocsRule[]} */
export function parseDocsMap(markdown) {
  return markdown
    .split("\n")
    .filter((line) => line.startsWith("|"))
    .map((line) => line.split("|").slice(1, -1))
    .map(([area = "", docs = ""]) => ({ area: spans(area)[0] ?? "", docs: spans(docs) }))
    .filter((row) => row.area !== "" && row.docs.length > 0);
}

/** @param {string} cell @returns {string[]} */
const spans = (cell) => [...cell.matchAll(/`([^`]+)`/g)].map((match) => match[1] ?? "");

/** @param {string} file @param {string} doc */
const isDoc = (file, doc) =>
  doc.endsWith("/") ? file.startsWith(doc) : globToRegExp(doc).test(file);

/** @typedef {{ changedFiles: string[]; map: DocsRule[]; prBody: string; author: string }} Change */

/** @param {Change} change @returns {string[]} */
export function checkDocsImpact({ changedFiles, map, prBody, author }) {
  if (author.endsWith("[bot]") || WAIVER.test(prBody)) return [];
  return map
    .filter(({ area }) => changedFiles.some((file) => globToRegExp(area).test(file)))
    .filter(({ docs }) => !changedFiles.some((file) => docs.some((doc) => isDoc(file, doc))))
    .map(({ area, docs }) => `docs not updated for ${area}: touch one of ${docs.join(", ")}`);
}

/** @param {string} changedList */
function main(changedList) {
  const changedFiles = readFileSync(changedList, "utf8").split("\n").filter(Boolean);
  const map = parseDocsMap(readFileSync(DOCS_MAP, "utf8"));
  // eslint-disable-next-line no-restricted-properties -- CLI entry reads the CI inputs
  const { PR_BODY: prBody = "", PR_AUTHOR: author = "" } = process.env;
  const found = checkDocsImpact({ changedFiles, map, prBody, author });
  for (const message of found) process.stderr.write(`${message}\n`);
  return found.length === 0 ? 0 : 1;
}

const [, entry = "", flag = "", changedList = ""] = process.argv;
if (import.meta.url === pathToFileURL(entry).href) {
  if (flag === "--changed") {
    process.exitCode = main(changedList);
  } else {
    process.stderr.write("usage: check-docs-impact.mjs --changed <file>\n");
    process.exitCode = 1;
  }
}
