import { z } from "zod";

const SECRET_MIN = 32; // the length of an HMAC-SHA256 key
const LOOPBACK_HOSTS = new Set(["127.0.0.1", "localhost", "[::1]"]); // URL.hostname keeps the brackets of an IPv6 host

// Project-owned: add this project's env keys here and in .env.example; copier update keeps this file.
export const projectEnvSchema = z.object({
  // The edge's processing service (FastAPI: cameras, ANPR, face, gate lanes); the web app forwards the /api routes it does not answer to it.
  EDGE_PROCESS_URL: z.url().default("http://127.0.0.1:8011"),
  // The edge's Postgres: the web app's data routes query it directly; its schema is Alembic's (edge/migrations).
  DATABASE_URL: z.string().min(1).default("postgresql://postgres@127.0.0.1:5432/spbe_edge"),
  // Files the DB refers to (QC signatures); relative to the web app's working directory unless absolute.
  SPBE_DATA_DIR: z.string().min(1).default("data"),
  // The location agent's server for /api/pc; loopback only, so the serah-token bearer cannot leave the PC by a typo.
  AGEN_URL: z
    .url()
    .refine((url) => LOOPBACK_HOSTS.has(new URL(url).hostname), "AGEN_URL must be a loopback host")
    .default("http://127.0.0.1:8472"),
  // The agent's serah-token file (0600, same Linux user as the web app), read on every call; empty: the agent counts as down.
  AGEN_TOKEN_FILE: z.string().default(""),
  // Signs the staff sessions (8 h cookies); prod refuses the change-me placeholder.
  SESSION_SECRET: z.string().min(SECRET_MIN).default("change-me-local-session-secret-0123456789"),
  // The first gate keeper's PIN (code SPV-001), used while the edge has no gate keeper; empty: none. 123456 for now: per PC or removed before production (docs/TODO.md).
  SUPERVISOR_PIN: z.union([z.literal(""), z.string().regex(/^\d{4,8}$/)]).default("123456"),
});
