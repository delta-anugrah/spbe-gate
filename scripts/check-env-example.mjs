// managed by project-template: change it upstream
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { projectEnvSchema } from "../packages/core/src/config/project-schema.ts";
import { coreEnvSchema } from "../packages/core/src/config/schema.ts";

/** @param {string} text @returns {string[]} */
export function readEnvKeys(text) {
  return text
    .split("\n")
    .map((line) => line.trim())
    .filter((line) => line !== "" && !line.startsWith("#"))
    .map((line) => line.split("=")[0]?.trim() ?? "");
}

/** @param {string[]} schemaKeys @param {string[]} fileKeys */
export function compareEnvKeys(schemaKeys, fileKeys) {
  return {
    missing: schemaKeys.filter((key) => !fileKeys.includes(key)),
    extra: fileKeys.filter((key) => !schemaKeys.includes(key)),
  };
}

/** @param {string} file */
function main(file) {
  const fileKeys = readEnvKeys(readFileSync(file, "utf8"));
  const schemaKeys = Object.keys({ ...projectEnvSchema.shape, ...coreEnvSchema.shape });
  const { missing, extra } = compareEnvKeys(schemaKeys, fileKeys);
  if (missing.length === 0 && extra.length === 0) {
    process.stdout.write(`check-env-example: ok (${fileKeys.length} keys)\n`);
    return 0;
  }
  for (const key of missing) process.stderr.write(`missing in ${file}: ${key}\n`);
  for (const key of extra) process.stderr.write(`not in the config schema: ${key}\n`);
  return 1;
}

const [, entry = "", file = ".env.example"] = process.argv;
if (import.meta.url === pathToFileURL(entry).href) process.exitCode = main(file);
