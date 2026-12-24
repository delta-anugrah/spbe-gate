import type { Page } from "@playwright/test";
import { AGEN_URL } from "./fake-agent-config.ts";
import { expect, test } from "./fixtures.ts";
import { TEXT } from "./i18n.ts";
import { type Account, signIn } from "./session.ts";

const E = TEXT.emergency;
const B = E.buttons;
const PORTAL = TEXT.barriers.shared.replace("{n}", "1"); // "Gate 1 (masuk & keluar)": IN-1 and OUT-1 on one portal

/** A message with its {placeholders} filled in. */
function fill(text: string, values: Record<string, string>): string {
  return text.replace(/\{(\w+)\}/g, (_, key: string) => values[key] ?? "");
}

/** An empty lane IN-1: the edge's lanes are played here; the barriers come from e2e/fake-agent.ts. */
async function idleLane(page: Page): Promise<void> {
  await page.route(
    (url) => url.pathname === "/api/v1/lanes",
    (route) => route.fulfill({ json: [{ id: "IN-1", direction: "IN", purpose: "MIXED" }] }),
  );
  await page.route(
    (url) => url.pathname.startsWith("/api/v1/lanes/"),
    (route) =>
      route.fulfill({
        json: {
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
        },
      }),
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

/** Answers the confirmation `title` with its `button`. */
async function confirm(page: Page, title: string, button: string): Promise<void> {
  const ask = page.getByRole("dialog", { name: title });
  await ask.getByRole("button", { name: button, exact: true }).click();
  await expect(ask).toBeHidden();
}

test.use({ allowedConsoleErrors: /status of 409/ }); // the refused Turun

test("Palang Darurat shows six buttons, raises and holds the portal with no reason, and refuses a Turun onto a truck", async ({
  page,
  request,
}) => {
  expect((await request.post(`${AGEN_URL}/test/barriers`)).ok()).toBe(true);
  const made = await request.post("/test-only/developer", { data: { clearRole: "PALANG_UJI" } });
  expect(made.ok()).toBe(true);
  await idleLane(page);
  await signIn(page, (await made.json()) as Account, "/gate");

  await page.getByRole("button", { name: E.button, exact: true }).click();
  const dialog = page.getByRole("dialog", { name: E.title });
  const portal = dialog.getByRole("region", { name: PORTAL });
  // Palang 1 Naik | Turun, Palang 2 Naik | Turun, Palang 1 & 2 Naik | Turun; no reason to pick
  for (const label of [B.left_up, B.left_down, B.right_up, B.right_down, B.both_up, B.both_down])
    await expect(portal.getByRole("button", { name: label, exact: true })).toBeEnabled();
  await expect(dialog.getByRole("textbox")).toHaveCount(0);
  const up = portal.getByRole("button", { name: B.both_up, exact: true });
  await up.click();
  await confirm(page, fill(E.confirmTitle, { action: B.both_up, name: PORTAL }), B.both_up);
  await expect(dialog.getByRole("status")).toHaveText(
    fill(E.done, { action: B.both_up, name: PORTAL }),
  );
  await expect(portal.getByText(E.held, { exact: true })).toBeVisible();

  await portal.getByRole("button", { name: B.both_down, exact: true }).click();
  await confirm(page, fill(E.confirmTitle, { action: B.both_down, name: PORTAL }), B.both_down);
  await expect(dialog.getByRole("alert")).toHaveText(TEXT.reasons.LOOP_OCCUPIED);
  await expect(portal.getByText(E.held, { exact: true })).toBeVisible(); // still held: nothing moved

  await portal.getByRole("button", { name: E.endHold, exact: true }).click();
  await confirm(page, fill(E.confirmTitle, { action: E.endHold, name: PORTAL }), E.endHold);
  await expect(dialog.getByRole("status")).toHaveText(fill(E.ended, { name: PORTAL }));
  await expect(portal.getByText(E.held, { exact: true })).toHaveCount(0);
});
