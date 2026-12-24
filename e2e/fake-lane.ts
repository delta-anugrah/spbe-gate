import type { Page } from "@playwright/test";

/** An empty lane IN-1 as the edge's snapshot has it. */
export const EMPTY_LANE = {
  lane: "IN-1",
  direction: "IN",
  state: "IDLE",
  since: "2026-12-22T01:00:00Z",
  flow: null,
  vehicle: null,
  rfid_epc: null,
  plate: null,
  document: null,
  crew: null,
  face: null,
  hold: null,
  can_allow: false,
  flags: [],
  barrier: "closed",
  visit_id: null,
  doc_check: false,
  cargo_check: false,
  exit_check: false,
  kir_check: false,
  exit_plate_check: true,
  tag_check: true,
  sop: false,
  manager_hold: false,
  facility_ready: true,
  checklist: [],
  mode: "AUTO",
  scan_left_s: null as number | null,
};

/** The Gate page's other reads: one lane, IN-1, and no devices or crews. */
export async function fakeGate(page: Page): Promise<void> {
  await page.route(
    (url) => url.pathname === "/api/v1/lanes",
    (route) => route.fulfill({ json: [{ id: "IN-1", direction: "IN", purpose: "MIXED" }] }),
  );
  await page.route(
    (url) =>
      [
        "/api/v1/face/cameras",
        "/api/v1/crews",
        "/api/v1/rfid/readers",
        "/api/v1/anpr/cameras",
        "/api/v1/anpr/sources",
      ].includes(url.pathname),
    (route) => route.fulfill({ json: [] }),
  );
}
