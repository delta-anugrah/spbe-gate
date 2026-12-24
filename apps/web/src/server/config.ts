import "server-only";

import { loadProcessConfig } from "@spbe-gate/core";

/** The edge's processing service (FastAPI) at `path` under its /api/v1, server to server. */
export function processUrl(path: string): string {
  return `${loadProcessConfig().EDGE_PROCESS_URL}/api/v1${path}`;
}

/** Where the files the DB refers to go (QC signatures). */
export function dataDir(): string {
  return loadProcessConfig().SPBE_DATA_DIR;
}
