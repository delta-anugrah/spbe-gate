import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures.ts";
import { TEXT } from "./i18n.ts";
import { type Account, hydrated, seeSuccess, signIn } from "./session.ts";

const G = TEXT.gate;
const D = TEXT.documents;
const REASON = "LO kertas dari agen, belum ada di cloud";
const USED = "LO-SUDAH-DIPAKAI";

const letters = (n: number): string =>
  Array.from({ length: n }, () => String.fromCharCode(65 + Math.floor(Math.random() * 26))).join(
    "",
  );
const digits = (): string => String(1000 + Math.floor(Math.random() * 9000));

type Lane = Record<string, unknown>;

/** A message with its {placeholders} filled in. */
function fill(text: string, values: Record<string, string | number>): string {
  return text.replace(/\{(\w+)\}/g, (_, key: string) => String(values[key]));
}

/** An agent truck at lane IN-1 waiting for its LO number; the lane is the edge's, so it is played here. */
function laneAt(vehicle: { id: string; plate: string }): Lane {
  return {
    lane: "IN-1",
    direction: "IN",
    state: "DOC_CHECK",
    since: "2026-12-16T01:00:00Z",
    flow: "DISPATCH",
    vehicle: { ...vehicle, type: "AGENT_TRUCK" },
    rfid_epc: null,
    plate: vehicle.plate,
    document: null,
    crew: null,
    face: null,
    hold: null,
    can_allow: false,
    flags: [],
    barrier: "closed",
    visit_id: null,
    doc_check: true,
    cargo_check: false,
    exit_check: false,
    kir_check: false,
    exit_plate_check: true,
    tag_check: true,
    sop: false,
    manager_hold: false,
    facility_ready: true,
    checklist: [],
  };
}

/** The edge's lane answers: the number typed decides the hold, as the edge's document check would. */
async function fakeLane(page: Page, start: Lane, made: () => string | null): Promise<void> {
  let lane = start;
  await page.route(
    (url) => url.pathname === "/api/v1/lanes",
    (route) => route.fulfill({ json: [{ id: "IN-1", direction: "IN", purpose: "MIXED" }] }),
  );
  await page.route(
    (url) => url.pathname.startsWith("/api/v1/lanes/"),
    (route) => {
      if (route.request().method() === "POST") {
        const { number } = route.request().postDataJSON() as { number: string };
        if (number === made()) lane = { ...lane, state: "PASSING", barrier: "open", hold: null };
        else
          lane = { ...lane, state: "HOLD", hold: number === USED ? "DOC_USED" : "DOC_NOT_FOUND" };
      }
      return route.fulfill({ json: lane });
    },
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

/** Switches the document check on Setelan Gate, the page already open. */
async function docCheck(page: Page, on: boolean): Promise<void> {
  const S = TEXT.gateSettingsPage;
  await page.getByRole("checkbox", { name: S.doc_check.label }).setChecked(on);
  await page.getByRole("button", { name: S.save, exact: true }).click();
  await seeSuccess(page, S.saved);
}

test("an unknown number makes a manual LO with a note, the barrier opens, and Dokumen shows who and why", async ({
  page,
  request,
}) => {
  const made = await request.post("/test-only/developer", { data: { clearRole: "DOKUMEN_UJI" } });
  expect(made.ok()).toBe(true);
  await signIn(page, (await made.json()) as Account, "/developer/setelan-gate");
  await docCheck(page, true); // Dokumen is gone, a Developer's too, while the check is off

  const company = await page.request.post("/api/v1/companies", {
    data: { name: `PT Agen Uji ${letters(6)}`, kind: "AGENT" },
  });
  expect(company.ok()).toBe(true);
  const { code } = (await company.json()) as { code: string };
  const truck = await page.request.post("/api/v1/vehicles", {
    data: { plate: `B ${digits()} ${letters(3)}`, type: "AGENT_TRUCK", company_code: code },
  });
  expect(truck.ok()).toBe(true);
  const vehicle = (await truck.json()) as { id: string; plate: string };
  const number = `LO-UJI-${digits()}${letters(4)}`;
  let saved: string | null = null;
  await fakeLane(page, laneAt(vehicle), () => saved);

  await page.goto("/gate");
  await hydrated(page);
  await page.getByLabel(G.docNumber).fill(USED);
  await page.getByRole("button", { name: G.docCheck, exact: true }).click();
  await expect(page.getByText(TEXT.holds.DOC_USED).first()).toBeVisible();

  await page.getByLabel(G.docNumber).fill(number);
  await page.getByRole("button", { name: G.docCheck, exact: true }).click();
  await expect(page.getByText(TEXT.holds.DOC_NOT_FOUND).first()).toBeVisible();
  await page.getByRole("button", { name: G.manualMake }).click();

  const form = page.getByRole("dialog", { name: G.manualTitle });
  await expect(form.getByLabel(D.number)).toHaveValue(number);
  await form.getByLabel(fill(D.qtyLabel, { unit: TEXT.unit.CYL })).fill("560");
  const save = form.getByRole("button", { name: D.save });
  await expect(save).toBeEnabled(); // the note is optional
  const reason = form.getByLabel(D.noteLabel, { exact: true });
  // drawn like the other fields: their border and corners, not the browser's bare box
  const look = (e: Element) => [
    getComputedStyle(e).borderTopColor,
    getComputedStyle(e).borderRadius,
  ];
  expect(await reason.evaluate(look)).toEqual(await form.getByLabel(D.number).evaluate(look));
  await reason.fill(REASON);
  saved = number;
  await save.click();
  await expect(page.getByText(G.barrierOpen, { exact: true })).toBeVisible();

  await page.goto("/dokumen");
  await hydrated(page);
  // "Tarik data" sits under the sidebar's lights, no longer on Dokumen, and names what came down
  await expect(page.locator("main").getByRole("button", { name: TEXT.shell.pullData })).toHaveCount(
    0,
  );
  await page.locator(".sidebar").getByRole("button", { name: TEXT.shell.pullData }).click();
  await seeSuccess(page, TEXT.shell.pulled.ok);
  // the row is compact; a tap on it opens the detail with who and why, and the actions
  await page
    .getByRole("row", { name: new RegExp(number) })
    .getByText(number)
    .click();
  const detail = page.getByRole("dialog", { name: `LO ${number}` });
  await expect(detail).toContainText(D.source.GATE);
  await expect(detail).toContainText("Developer Uji");
  await expect(detail).toContainText(REASON);
  await expect(detail).toContainText(D.checked);
  await detail.getByRole("button", { name: D.history }).click();
  const history = page.getByRole("dialog", { name: fill(D.historyTitle, { type: "LO", number }) });
  await expect(history.getByText(D.historyEmpty)).toBeVisible();
  await page.keyboard.press("Escape"); // back to the detail under it
  await expect(history).toBeHidden();
  await detail.getByRole("button", { name: D.edit, exact: true }).click();
  const edit = page.getByRole("dialog", { name: fill(D.editTitle, { type: "LO", number }) });
  await expect(edit.getByRole("button", { name: D.saveEdit })).toBeDisabled(); // nothing changed yet
  await edit.getByRole("button", { name: TEXT.modal.cancel }).click();
  await expect(edit).toBeHidden();

  await page.goto("/developer/setelan-gate");
  await hydrated(page);
  await docCheck(page, false);
});
