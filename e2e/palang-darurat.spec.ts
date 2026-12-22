import type { Page } from "@playwright/test";
import { AGEN_URL } from "./fake-agent-config.ts";
import { expect, test } from "./fixtures.ts";
import { TEXT } from "./i18n.ts";
import { type Account, signIn } from "./session.ts";

const E = TEXT.emergency;
const B = TEXT.barriers;
const PORTAL = B.shared.replace("{n}", "1"); // "Gate 1 (masuk & keluar)": IN-1 and OUT-1 on one portal

/** A message with its {placeholders} filled in. */
function fill(text: string, values: Record<string, string>): string {
  return text.replace(/\{(\w+)\}/g, (_, key: string) => values[key] ?? "");
}

/** An empty lane IN-1: the edge's lanes are played here; the barriers come from e2e/fake-agent.ts. */
async function idleLane(page: Page): Promise<void> {
  await page.route(
    (url) => url.pathname === "/api/lanes",
    (route) => route.fulfill({ json: [{ id: "IN-1", direction: "IN", purpose: "MIXED" }] }),
  );
  await page.route(
    (url) => url.pathname.startsWith("/api/lanes/"),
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
        "/api/face/cameras",
        "/api/crews",
        "/api/rfid/readers",
        "/api/anpr/cameras",
        "/api/anpr/sources",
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

test("Palang Darurat needs a reason, raises and holds the portal, and refuses a Turun onto a truck", async ({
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
  const up = portal.getByRole("button", { name: B.both_up, exact: true });
  await expect(up).toBeDisabled(); // no reason yet
  await expect(dialog.getByText(E.reasonFirst)).toBeVisible();

  // Lainnya with a character the edge refuses: said under the field, nothing can be pressed
  await dialog.getByRole("button", { name: E.reasons.other, exact: true }).click();
  await dialog.getByRole("textbox", { name: E.otherLabel }).fill("Api di pos Ma'ruf");
  await expect(dialog.getByRole("alert")).toHaveText(fill(E.unsafe, { chars: "< > \" ' & `" }));
  await expect(up).toBeDisabled();

  const reason = E.reasons.evacuation;
  await dialog.getByRole("button", { name: reason, exact: true }).click();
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
