// managed by project-template: change it upstream
import "server-only";
import { readFile } from "node:fs/promises";
import { SourceMap, type SourceMapPayload } from "node:module";
import { resolve, sep } from "node:path";
import { createByteLru } from "./byte-lru";

export interface MappedStack {
  stack: string;
  /** `<path from repo root>:<line>` of the first mapped frame outside node_modules. */
  at?: string;
}

interface MappedFrame {
  text: string;
  location?: string;
}

const CHUNK_FRAME =
  /(?:https?:\/\/[^\s()@/]*)?\/_next\/static\/(?<rel>[^\s()?#:]+\.js)(?:[?#][^\s():]*)?:(?<line>\d+):(?<column>\d+)/;
const SCHEME = /^[a-z][a-z0-9+.-]*:\/\/\/?/i;
const MAX_MAPPED_LINES = 50;
const MAX_CACHED_MAP_BYTES = 33_554_432;
const cache = createByteLru<SourceMap>(MAX_CACHED_MAP_BYTES);

function mapFile(mapsDir: string, rel: string): string | undefined {
  let decoded: string;
  try {
    decoded = decodeURIComponent(rel);
  } catch {
    return undefined;
  }
  const root = resolve(mapsDir);
  const file = resolve(root, `${decoded}.map`);
  return file.startsWith(`${root}${sep}`) ? file : undefined;
}

async function loadMap(mapsDir: string, rel: string): Promise<SourceMap | undefined> {
  const file = mapFile(mapsDir, rel);
  if (!file) return undefined;
  const cached = cache.get(file);
  if (cached) return cached;
  try {
    // The path is checked to stay inside the maps folder, so Turbopack must not trace the project for it.
    const text = await readFile(/* turbopackIgnore: true */ file, "utf8");
    const map = new SourceMap(JSON.parse(text) as SourceMapPayload);
    cache.set(file, map, Buffer.byteLength(text));
    return map;
  } catch {
    return undefined;
  }
}

function sourcePath(source: string): string {
  return source
    .replace(SCHEME, "")
    .replace(/^\[project\]\//, "")
    .replace(/^\.\//, "");
}

function original(map: SourceMap, line: number, column: number) {
  const entry: object = map.findEntry(line - 1, column - 1);
  if (!("originalSource" in entry) || typeof entry.originalSource !== "string") return undefined;
  if (!("originalLine" in entry) || typeof entry.originalLine !== "number") return undefined;
  const originalColumn = "originalColumn" in entry ? Number(entry.originalColumn) : 0;
  return {
    path: sourcePath(entry.originalSource),
    line: entry.originalLine + 1,
    column: originalColumn + 1,
  };
}

async function mapFrame(text: string, mapsDir: string): Promise<MappedFrame> {
  const found = CHUNK_FRAME.exec(text);
  const { rel, line, column } = found?.groups ?? {};
  if (!found || !rel || !line || !column) return { text };
  const map = await loadMap(mapsDir, rel);
  const source = map && original(map, Number(line), Number(column));
  if (!source) return { text };
  const place = `${source.path}:${source.line}`;
  const mapped = `${text.slice(0, found.index)}${place}:${source.column}${text.slice(found.index + found[0].length)}`;
  return { text: mapped, location: place };
}

/** Rewrites the first 50 lines of a browser stack to source files using the private maps; other lines stay as they were. */
export async function mapStack(stack: string, mapsDir: string): Promise<MappedStack> {
  const frames: MappedFrame[] = [];
  for (const [index, line] of stack.split("\n").entries()) {
    frames.push(index < MAX_MAPPED_LINES ? await mapFrame(line, mapsDir) : { text: line });
  }
  const at = frames.find(
    (frame) => frame.location && !frame.location.includes("node_modules"),
  )?.location;
  const mapped = frames.map((frame) => frame.text).join("\n");
  return at === undefined ? { stack: mapped } : { stack: mapped, at };
}
