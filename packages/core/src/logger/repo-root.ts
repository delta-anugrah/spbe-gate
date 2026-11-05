// managed by project-template: change it upstream
import { existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const WORKSPACE_MARKER = "pnpm-workspace.yaml";

export function findRepoRoot(
  startDir: string,
  exists: (path: string) => boolean = existsSync,
): string | undefined {
  let dir = startDir;
  for (;;) {
    if (exists(join(dir, WORKSPACE_MARKER))) return dir;
    const parent = dirname(dir);
    if (parent === dir) return undefined;
    dir = parent;
  }
}

export function defaultRepoRoot(): string {
  return findRepoRoot(dirname(fileURLToPath(import.meta.url))) ?? process.cwd();
}
