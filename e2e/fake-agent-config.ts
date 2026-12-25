import { resolve } from "node:path";

// Shared by playwright.config.ts (where the web servers find the agent), the fake agent and the specs.
export const AGEN_HOST = "127.0.0.1";
// eslint-disable-next-line no-restricted-properties -- a second session's make e2e on this machine picks its own port
export const AGEN_PORT = Number(process.env.E2E_AGEN_PORT ?? 3199);
export const AGEN_URL = `http://${AGEN_HOST}:${AGEN_PORT}`;
export const AGEN_TOKEN = "e2e-agen-token";
export const AGEN_TOKEN_FILE = resolve(import.meta.dirname, ".output/agen-token");
// the code the fake agent accepts, as the Bengkel page shows it; fixtures/qr-kode.png is a QR of exactly this text
export const GOOD_CODE = "7K2M-9QXD-4TRV";
// the cloud's tag registration by the EPC's start: out of reach, or the tag active on another truck
export const TAG_OFFLINE = "0FF11E";
export const TAG_TAKEN = "DA1A";
