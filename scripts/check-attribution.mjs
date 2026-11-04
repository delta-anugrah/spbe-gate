// managed by project-template: change it upstream
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const PATTERNS = [
  /^co-authored-by:.*(claude|anthropic)/i,
  /generated with \[?claude code/i,
  /noreply@anthropic\.com/i,
  /🤖 generated with/iu,
];

/** @param {string} text @returns {string | null} */
export function findAttribution(text) {
  return text.split("\n").find((line) => PATTERNS.some((p) => p.test(line))) ?? null;
}

/** @param {string} file */
function main(file) {
  const hit = findAttribution(readFileSync(file, "utf8"));
  if (hit === null) return 0;
  process.stderr.write(`AI attribution is not allowed: ${hit}\n`);
  return 1;
}

const [, entry = "", file = ""] = process.argv;
if (import.meta.url === pathToFileURL(entry).href) process.exitCode = main(file);
