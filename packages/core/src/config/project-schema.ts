import { z } from "zod";

// Project-owned: add this project's env keys here and in .env.example; copier update keeps this file.
export const projectEnvSchema = z.object({
  // The edge's processing service (FastAPI: cameras, ANPR, face, gate lanes); the web app forwards the /api routes it does not answer to it.
  EDGE_PROCESS_URL: z.url().default("http://127.0.0.1:8001"),
});
