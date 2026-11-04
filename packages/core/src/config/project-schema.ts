import { z } from "zod";

// Project-owned: add this project's env keys here and in .env.example; copier update keeps this file.
export const projectEnvSchema = z.object({
  // The edge's processing service (FastAPI: cameras, ANPR, face, gate lanes); the web app forwards the /api routes it does not answer to it.
  EDGE_PROCESS_URL: z.url().default("http://127.0.0.1:8001"),
  // The edge's Postgres: the web app's data routes query it directly; its schema is Alembic's (edge/migrations).
  DATABASE_URL: z.string().min(1).default("postgresql://postgres@127.0.0.1:5432/spbe_edge"),
  // Files the DB refers to (QC signatures); relative to the web app's working directory unless absolute.
  SPBE_DATA_DIR: z.string().min(1).default("data"),
});
