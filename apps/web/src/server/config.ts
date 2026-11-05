import "server-only";

import { loadProcessConfig } from "@spbe-gate/core";

/** The edge's processing service (FastAPI) at `path` under its /api, server to server. */
export function processUrl(path: string): string {
  return `${loadProcessConfig().EDGE_PROCESS_URL}/api${path}`;
}

/** Where the files the DB refers to go (QC signatures). */
export function dataDir(): string {
  return loadProcessConfig().SPBE_DATA_DIR;
}
