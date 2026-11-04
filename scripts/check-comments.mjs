// managed by project-template: change it upstream
import { execFileSync } from "node:child_process";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { extname, join } from "node:path";
import { pathToFileURL } from "node:url";

const EXTENSIONS = new Set([".ts", ".tsx", ".js", ".mjs", ".cjs", ".py", ".sh"]);
const SKIPPED_DIRS = new Set(["generated", "dist", "node_modules"]);
const GENERATED_FILE = /\.gen\.[cm]?[jt]s$/;
const TRIPLE = 3;
const PAIR = 2;
const REGEX_PRECEDERS = "(,=:[!&|?{};";
const TOO_LONG = "comment longer than one line";
const COMMENTED_CODE = "commented-out code";
const CODE_START = /^(?:import|const|let|return|await) /;
const CODE_END = /[;{}]$/;
const ESLINT_WITH_REASON = /^eslint-\S+.*\s--\s+\S/;

/** @typedef {{ marker: string; blocks: boolean; triple: boolean; backtick: boolean }} Syntax */

/** @param {string} file @returns {Syntax} */
function syntaxOf(file) {
  const ext = extname(file);
  if (ext === ".py") return { marker: "#", blocks: false, triple: true, backtick: false };
  if (ext === ".sh") return { marker: "#", blocks: false, triple: false, backtick: false };
  return { marker: "//", blocks: true, triple: false, backtick: true };
}

/** @typedef {{ line: number; endLine: number; text: string; alone: boolean }} Comment */

/** @param {string} text @param {number} index */
function onlyWhitespaceBefore(text, index) {
  const lineStart = text.lastIndexOf("\n", index - 1) + 1;
  return text.slice(lineStart, index).trim() === "";
}

/** @param {string} text @param {number} index @param {Syntax} syntax */
function startsLineComment(text, index, syntax) {
  if (!text.startsWith(syntax.marker, index)) return false;
  if (syntax.marker === "//") return true;
  return index === 0 || /\s/.test(text.charAt(index - 1));
}

/** @param {string} text @param {number} index @param {Syntax} syntax @returns {string | null} */
function stringDelimiterAt(text, index, syntax) {
  const char = text.charAt(index);
  const triple = char.repeat(TRIPLE);
  if (syntax.triple && (char === '"' || char === "'") && text.startsWith(triple, index)) {
    return triple;
  }
  if (char === '"' || char === "'") return char;
  return char === "`" && syntax.backtick ? char : null;
}

/** @param {string} text @param {number} from @param {string} delimiter @returns {number} */
function stringEnd(text, from, delimiter) {
  let index = from;
  while (index < text.length) {
    if (text.charAt(index) === "\\") index += PAIR;
    else if (text.startsWith(delimiter, index)) return index + delimiter.length;
    else if (text.charAt(index) === "\n" && delimiter.length === 1 && delimiter !== "`") {
      return index;
    } else index += 1;
  }
  return text.length;
}

/** @param {string} text @param {number} index */
function startsRegex(text, index) {
  if (text.charAt(index) !== "/" || "/*".includes(text.charAt(index + 1))) return false;
  const before = text.slice(0, index).trimEnd().slice(-1);
  return before === "" || REGEX_PRECEDERS.includes(before);
}

/** @param {string} text @param {number} from @returns {number} */
function regexEnd(text, from) {
  let inClass = false;
  for (let index = from; index < text.length; index += 1) {
    const char = text.charAt(index);
    if (char === "\\") index += 1;
    else if (char === "\n") return index;
    else if (char === "[") inClass = true;
    else if (char === "]") inClass = false;
    else if (char === "/" && !inClass) return index + 1;
  }
  return text.length;
}

/** @param {string} text @param {number} index @param {Syntax} syntax @returns {number} end of a string or regex literal, or -1 */
function literalEnd(text, index, syntax) {
  const delimiter = stringDelimiterAt(text, index, syntax);
  if (delimiter !== null) return stringEnd(text, index + delimiter.length, delimiter);
  return syntax.blocks && startsRegex(text, index) ? regexEnd(text, index + 1) : -1;
}

/** @param {string} text @param {Syntax} syntax @returns {Comment[]} */
function readComments(text, syntax) {
  /** @type {Comment[]} */
  const comments = [];
  let index = 0;
  let line = 1;
  /** @param {number} to */
  const advance = (to) => {
    line += text.slice(index, to).split("\n").length - 1;
    index = to;
  };
  while (index < text.length) {
    const skipTo = literalEnd(text, index, syntax);
    const isLine = startsLineComment(text, index, syntax);
    const isBlock = syntax.blocks && text.startsWith("/*", index);
    if (skipTo !== -1) {
      advance(skipTo);
    } else if (isLine || isBlock) {
      const closer = isBlock ? text.indexOf("*/", index + PAIR) : text.indexOf("\n", index);
      const end = closer === -1 ? text.length : closer + (isBlock ? PAIR : 0);
      const alone = onlyWhitespaceBefore(text, index);
      const body = text.slice(index, end);
      const start = line;
      advance(end);
      comments.push({ line: start, endLine: line, text: body, alone });
    } else advance(index + 1);
  }
  return comments;
}

/** @param {string} raw @returns {string} */
function commentBody(raw) {
  return raw
    .replace(/^(?:\/\*+|\/\/+|#+)/, "")
    .replace(/\*+\/$/, "")
    .replace(/^[\s*]+/, "")
    .trim();
}

/** @param {string} body */
const isExempt = (body) => body.startsWith("!") || ESLINT_WITH_REASON.test(body);

/** @param {string} body */
const looksLikeCode = (body) =>
  !body.startsWith("@") && (CODE_START.test(body) || CODE_END.test(body));

/** @param {string} text @param {string} file @returns {string[]} */
export function checkComments(text, file) {
  const comments = readComments(text, syntaxOf(file))
    .map((comment) => ({ ...comment, body: commentBody(comment.text) }))
    .filter((comment) => !isExempt(comment.body));
  /** @type {string[]} */
  const found = [];
  /** @param {number} line @param {string} reason */
  const report = (line, reason) => found.push(`${file}:${line}: ${reason}`);
  let previousAloneLine = -1;
  for (const comment of comments) {
    if (comment.endLine > comment.line) report(comment.line, TOO_LONG);
    else if (comment.alone && previousAloneLine === comment.line - 1)
      report(comment.line, TOO_LONG);
    if (looksLikeCode(comment.body)) report(comment.line, COMMENTED_CODE);
    previousAloneLine = comment.alone ? comment.endLine : -1;
  }
  return found;
}

/** @param {string} path */
export const isChecked = (path) =>
  EXTENSIONS.has(extname(path)) &&
  !GENERATED_FILE.test(path) &&
  !path.split("/").some((part) => SKIPPED_DIRS.has(part));

/** @param {string} path @returns {string[]} */
function expand(path) {
  if (!statSync(path).isDirectory()) return [path];
  const entries = readdirSync(path, { recursive: true });
  return entries.map((entry) => join(path, String(entry))).filter((p) => statSync(p).isFile());
}

/** @param {string[]} args @returns {string[]} */
function filesToCheck(args) {
  const paths =
    args.length > 0
      ? args.flatMap(expand)
      : execFileSync("git", ["ls-files"], { encoding: "utf8" }).split("\n");
  return paths.filter((path) => path !== "" && isChecked(path) && existsSync(path));
}

/** @param {string[]} args */
function main(args) {
  const files = filesToCheck(args);
  const found = files.flatMap((file) => checkComments(readFileSync(file, "utf8"), file));
  for (const message of found) process.stderr.write(`${message}\n`);
  process.stdout.write(`check-comments: checked ${files.length} files\n`);
  return found.length === 0 ? 0 : 1;
}

const [, entry = "", ...args] = process.argv;
if (import.meta.url === pathToFileURL(entry).href) process.exitCode = main(args);
