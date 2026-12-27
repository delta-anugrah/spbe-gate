import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures.ts";
import { TEXT } from "./i18n.ts";
import { type Account, hydrated, signIn } from "./session.ts";

const G = TEXT.gate;
const NEAR = { vehicle_id: "0190a000-0000-7000-8000-000000000001", plate: "D 1001 AA" };
const FAR = { vehicle_id: "0190a000-0000-7000-8000-000000000002", plate: "D 2002 BB" };

/** A message with its {placeholders} filled in. */
function fill(text: string, values: Record<string, string | number>): string {
  return text.replace(/\{(\w+)\}/g, (_, key: string) => String(values[key]));
}

const LANE = {
  lane: "IN-1",
  direction: "IN",
  since: "2026-12-23T01:00:00Z",
  flow: null,
  vehicle: null,
  plate: null,
  document: null,
  crew: null,
  face: null,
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
const CHOOSING = {
  ...LANE,
  state: "HOLD",
  hold: "TAG_CHOICE",
  rfid_epc: "E2000001",
  tag_choices: [
    { ...NEAR, type: "AGENT_TRUCK", strength: 95 },
    { ...FAR, type: "AGENT_TRUCK", strength: 40 },
  ],
};
const IDLE = {
  ...LANE,
  state: "IDLE",
  hold: null,
  rfid_epc: null,
  unknown_tag: "E2009999",
  tailgate: FAR.plate,
};

const NOTHING = [
  "/api/v1/documents",
  "/api/v1/crews",
  "/api/v1/face/cameras",
  "/api/v1/rfid/readers",
  "/api/v1/anpr/cameras",
  "/api/v1/anpr/sources",
];

/** One lane IN-1 whose snapshot is what `lane()` says; no device or document beside it. */
async function fakeLane(page: Page, lane: () => object): Promise<void> {
  await page.route(
    (url) => url.pathname === "/api/v1/lanes",
    (route) => route.fulfill({ json: [{ id: "IN-1", direction: "IN", purpose: "MIXED" }] }),
  );
  await page.route(
    (url) => NOTHING.includes(url.pathname),
    (route) => route.fulfill({ json: [] }),
  );
  await page.route(
    (url) => url.pathname.startsWith("/api/v1/lanes/"),
    (route) => route.fulfill({ json: lane() }),
  );
}

test("the gate keeper picks the truck among several tags; an idle lane names an unregistered tag and a truck that may have followed", async ({
  page,
  request,
}) => {
  const made = await request.post("/test-only/developer", { data: { clearRole: "PILIH_UJI" } });
  expect(made.ok()).toBe(true);
  let lane: Record<string, unknown> = CHOOSING;
  let picked: unknown = null;
  await fakeLane(page, () => lane);
  await page.route(
    (url) => url.pathname.endsWith("/pick-vehicle"),
    (route) => {
      picked = route.request().postDataJSON();
      lane = IDLE;
      return route.fulfill({ json: lane });
    },
  );

  await signIn(page, (await made.json()) as Account, "/gate");
  await hydrated(page);
  await expect(page.getByText(TEXT.holds.TAG_CHOICE).first()).toBeVisible();
  await expect(page.getByRole("button", { name: G.allow, exact: true })).toHaveCount(0);
  const choice = fill(G.pickChoice, { plate: FAR.plate, strength: 40 });
  await page.getByRole("button", { name: choice }).click();
  expect(picked).toBeNull(); // one tap asks first
  await page.getByRole("button", { name: G.pickConfirm }).click();

  await expect(page.getByText(fill(G.unknownTag, { epc: "E2009999" }))).toBeVisible();
  await expect(page.getByText(fill(G.tailgate, { plate: FAR.plate }))).toBeVisible();
  expect(picked).toEqual({ vehicle_id: FAR.vehicle_id });
});

// the tag named the truck, so its plate is known: the camera is not offered any more
const IDENTIFIED = {
  ...LANE,
  state: "DOC_CHECK",
  hold: null,
  attempt_id: "0190a000-0000-7000-8000-000000000003",
  rfid_epc: "E2000001",
  plate: NEAR.plate,
  plate_source: "RFID",
  vehicle: { id: NEAR.vehicle_id, plate: NEAR.plate, type: "AGENT_TRUCK" },
};

test("the plate camera is offered only until the plate is known, and runs by itself when the gate keeper must choose", async ({
  page,
  request,
}) => {
  const made = await request.post("/test-only/developer", { data: { clearRole: "PILIH_UJI" } });
  expect(made.ok()).toBe(true);
  let lane: object = {
    ...IDENTIFIED,
    state: "IDENTIFYING",
    rfid_epc: null,
    plate: null,
    vehicle: null,
  };
  let streams = 0;
  await fakeLane(page, () => lane);
  await page.route(
    (url) => url.pathname.endsWith("/plate.mjpg"),
    (route) => {
      streams += 1;
      const headers = { "content-type": "multipart/x-mixed-replace; boundary=frame" };
      return route.fulfill({ headers, body: "" }); // a camera with no picture yet
    },
  );

  await signIn(page, (await made.json()) as Account, "/gate");
  await hydrated(page);
  const show = page.getByRole("button", { name: G.showCamera });
  const picture = page.getByRole("figure").getByText(G.platePreview, { exact: true });
  await expect(show).toBeVisible();
  await expect(picture).toHaveCount(0);
  expect(streams).toBe(0);

  await show.click();
  await expect(picture).toBeVisible();
  await expect.poll(() => streams).toBeGreaterThan(0);
  const hide = page.getByRole("button", { name: G.hideCamera });
  await hide.click();
  await expect(show).toBeVisible();

  await show.click();
  await expect(hide).toBeVisible();
  lane = IDENTIFIED; // the plate is in: an opened camera closes and its button goes
  await expect(hide).toHaveCount(0);
  await expect(show).toHaveCount(0);
  await expect(picture).toHaveCount(0);

  lane = CHOOSING;
  streams = 0;
  await expect(picture).toBeVisible();
  await expect.poll(() => streams).toBeGreaterThan(0);
  await expect(show).toHaveCount(0);
});

test("a truck the OUT antenna read first: the gate keeper is asked, and Keluar moves the page to gate out", async ({
  page,
  request,
}) => {
  const made = await request.post("/test-only/developer", { data: { clearRole: "ARAH_UJI" } });
  expect(made.ok()).toBe(true);
  const vehicle = { id: NEAR.vehicle_id, plate: NEAR.plate, type: "AGENT_TRUCK" };
  const pass = { ...LANE, state: "FACE_CHECK", hold: null, rfid_epc: "E2000001", vehicle };
  const out = { ...pass, lane: "OUT-1", direction: "OUT", state: "HOLD", hold: "NO_OPEN_VISIT" };
  const free = { ...IDLE, unknown_tag: null, tailgate: null };
  const lanes: Record<string, object> = {
    "IN-1": { ...pass, attempt_id: "A1", to_exit: "likely" },
    "OUT-1": { ...free, lane: "OUT-1", direction: "OUT" },
  };
  await fakeLane(page, () => free);
  await page.route(
    (url) => url.pathname === "/api/v1/lanes",
    (route) =>
      route.fulfill({
        json: Object.keys(lanes).map((id) => ({
          id,
          direction: id.split("-")[0],
          purpose: "MIXED",
        })),
      }),
  );
  await page.route(
    (url) => url.pathname.startsWith("/api/v1/lanes/"),
    (route) => {
      const [id = "", action] = new URL(route.request().url()).pathname.split("/").slice(4);
      if (action !== "to-exit") return route.fulfill({ json: lanes[id] });
      lanes["IN-1"] = free;
      lanes["OUT-1"] = { ...out, can_allow: true };
      return route.fulfill({ json: lanes["OUT-1"] });
    },
  );

  await signIn(page, (await made.json()) as Account, "/gate");
  await hydrated(page);
  const asked = page.getByText(fill(G.whichWay, { plate: NEAR.plate }));
  const leaving = page.getByRole("button", { name: G.toExit });
  await expect(asked).toBeVisible();
  await page.getByRole("button", { name: G.entering, exact: true }).click();
  await expect(asked).toHaveCount(0); // answered: only the button stays, for a second thought
  await leaving.click();
  await page.getByRole("button", { name: G.toExitConfirm }).click();

  await expect(page.getByRole("heading", { level: 1 })).toHaveText(G.title.OUT);
  await expect(page.getByText(TEXT.holds.NO_OPEN_VISIT).first()).toBeVisible();
});
