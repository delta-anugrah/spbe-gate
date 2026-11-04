import "server-only";

import { loadProcessConfig } from "@spbe-gate/core";

/** The edge's processing service (FastAPI) at `path` under its /api, server to server. */
export function processUrl(path: string): string {
  return `${loadProcessConfig().EDGE_PROCESS_URL}/api${path}`;
}
