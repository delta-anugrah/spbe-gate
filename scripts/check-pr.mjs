// managed by project-template: change it upstream
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { findAttribution } from "./check-attribution.mjs";

const TITLE =
  /^(build|chore|ci|docs|feat|fix|perf|refactor|revert|style|test)(\([a-z0-9-]+\))?!?: \S/;
const MAX_TITLE = 72;
const TEMPLATE_URL = new URL("../.github/pull_request_template.md", import.meta.url);
const SECTIONS = ["Summary", "Changes", "Verification", "Risk & rollback", "Checklist"];
const NEEDS_TEXT = ["Summary", "Changes"];
const TABLE_HEADER_LINES = 2;
const RESULT_CELL = 2;

/** @param {string} body @returns {Map<string, string>} */
function parseSections(body) {
  const clean = body.replace(/<!--[\s\S]*?-->/g, "");
  const parts = clean.split(/^## +/m).slice(1);
  return new Map(
    parts.map((part) => {
      const [heading = "", ...rest] = part.split("\n");
      return [heading.trim(), rest.join("\n").trim()];
    }),
  );
}

/** @param {string} verification @returns {string[][]} cells of each data row */
const tableRows = (verification) =>
  verification
    .split("\n")
    .filter((line) => line.trim().startsWith("|"))
    .slice(TABLE_HEADER_LINES)
    .map((line) => line.split("|").map((cell) => cell.trim()));

/** @param {string[][]} rows */
function checkVerification(rows) {
  if (rows.length < 1) return ["Verification needs at least one row"];
  return rows.some((cells) => (cells[RESULT_CELL] ?? "") !== "")
    ? []
    : ["Verification needs a row with a result"];
}

/** @param {string} line */
const isBullet = (line) => line.startsWith("-");

/** @param {Map<string, string>} sections @param {Map<string, string>} blank @returns {string[]} */
function checkPlaceholders(sections, blank) {
  const summary = sections.get("Summary") ?? "";
  const changes = sections.get("Changes") ?? "";
  const stock = (blank.get("Changes") ?? "")
    .split("\n")
    .filter((line) => !line.startsWith("- Docs:"));
  const found = [];
  if (summary === blank.get("Summary")) found.push("placeholder text left in Summary");
  if (changes.split("\n").some((line) => isBullet(line) && stock.includes(line))) {
    found.push("placeholder text left in Changes");
  }
  if (/^- Docs:.*</m.test(changes)) found.push("Docs line still has a placeholder");
  return found;
}

/** @param {Map<string, string>} sections @returns {string[]} */
function checkChanges(sections) {
  const changes = sections.get("Changes") ?? "";
  if (changes === "") return [];
  if (!/^-/m.test(changes)) return ["empty section: Changes (needs at least one bullet)"];
  return /^- Docs:/m.test(changes) ? [] : ["missing Docs line in Changes"];
}

/** @param {string} body @returns {string[]} */
function checkBody(body) {
  const sections = parseSections(body);
  const missing = SECTIONS.filter((name) => !sections.has(name)).map(
    (name) => `missing section: ${name}`,
  );
  const empty = NEEDS_TEXT.filter((name) => sections.get(name) === "").map(
    (name) => `empty section: ${name}`,
  );
  const blank = parseSections(readFileSync(TEMPLATE_URL, "utf8"));
  const table = sections.has("Verification")
    ? checkVerification(tableRows(sections.get("Verification") ?? ""))
    : [];
  return [
    ...missing,
    ...empty,
    ...checkChanges(sections),
    ...checkPlaceholders(sections, blank),
    ...table,
  ];
}

/** @param {{ title: string; body: string; author: string }} pr @returns {string[]} */
export function checkPr({ title, body, author }) {
  const found = TITLE.test(title)
    ? []
    : ["title must be a Conventional Commit: type(scope): summary"];
  if (title.length > MAX_TITLE) found.push(`title must be at most ${MAX_TITLE} characters`);
  const hit = findAttribution(title) ?? findAttribution(body);
  if (hit !== null) found.push(`AI attribution is not allowed: ${hit}`);
  return author.endsWith("[bot]") ? found : [...found, ...checkBody(body)];
}

function main() {
  // eslint-disable-next-line no-restricted-properties -- CLI entry reads the CI inputs
  const { PR_TITLE: title = "", PR_BODY: body = "", PR_AUTHOR: author = "" } = process.env;
  const found = checkPr({ title, body, author });
  for (const message of found) process.stderr.write(`${message}\n`);
  return found.length === 0 ? 0 : 1;
}

const [, entry = ""] = process.argv;
if (import.meta.url === pathToFileURL(entry).href) process.exitCode = main();
