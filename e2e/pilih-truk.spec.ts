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

test("the gate keeper picks the truck among several tags; an idle lane names an unregistered tag and a truck that may have followed", async ({
  page,
  request,
}) => {
  const made = await request.post("/test-only/developer", { data: { clearRole: "PILIH_UJI" } });
  expect(made.ok()).toBe(true);
  let lane: Record<string, unknown> = CHOOSING;
  let picked: unknown = null;
  const none = [
    "/api/v1/face/cameras",
    "/api/v1/rfid/readers",
    "/api/v1/anpr/cameras",
    "/api/v1/anpr/sources",
  ];
  await page.route(
    (url) => url.pathname === "/api/v1/lanes",
    (route) => route.fulfill({ json: [{ id: "IN-1", direction: "IN", purpose: "MIXED" }] }),
  );
  await page.route(
    (url) => none.includes(url.pathname) || url.pathname === "/api/v1/crews",
    (route) => route.fulfill({ json: [] }),
  );
  await page.route(
    (url) => url.pathname.startsWith("/api/v1/lanes/"),
    (route) => {
      if (route.request().url().endsWith("/pick-vehicle")) {
        picked = route.request().postDataJSON();
        lane = IDLE;
      }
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
