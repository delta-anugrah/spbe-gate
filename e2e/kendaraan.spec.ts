import { randomBytes, randomInt } from "node:crypto";

import type { Page } from "@playwright/test";

import { TAG_OFFLINE, TAG_TAKEN } from "./fake-agent-config.ts";
import { expect, test } from "./fixtures.ts";
import { TEXT } from "./i18n.ts";
import { type Account, seeSuccess, signIn } from "./session.ts";

const V = TEXT.vehicles;
const PLATE = "B 9123 KXA";
const COMPANY = {
  id: "c1",
  code: "TRP-001",
  name: "PT Transportir Uji",
  kind: "TRANSPORTER",
  created_at: "2026-12-01T02:00:00Z",
  vehicles: 0,
  crews: 0,
  documents: 0,
};
const VEHICLE = {
  id: "v1",
  plate: PLATE,
  plate_key: "B9123KXA",
  type: "SKID_TANK",
  company_code: COMPANY.code,
  company_name: COMPANY.name,
  status: "ACTIVE",
  kir_valid_until: null,
  capacity: null,
  created_at: "2026-12-01T02:00:00Z",
  tags: [],
};

/** Signed in on Kendaraan, Tambah kendaraan open with the plate typed. */
async function openAdd(page: Page, account: Account) {
  await signIn(page, account, "/kendaraan");
  await page.getByRole("button", { name: V.addTitle }).click();
  const add = page.getByRole("dialog", { name: V.addTitle });
  await add.getByRole("textbox", { name: V.plate }).fill("b9123kxa");
  return add;
}

test("a new vehicle goes straight on to its RFID tag, and Nanti saja leaves it without one", async ({
  page,
  request,
}) => {
  const made = await request.post("/test-only/developer", { data: { clearRole: "KENDARAAN_UJI" } });
  expect(made.ok()).toBe(true);
  // the saves are the server's own tests; here the answers are fixed, so the flow is what is tested
  const saved: unknown[] = [];
  await page.route(
    (url) => url.pathname === "/api/v1/companies",
    (route) => route.fulfill({ json: [COMPANY] }),
  );
  await page.route(
    (url) => url.pathname === "/api/v1/vehicles",
    (route) => {
      if (route.request().method() !== "POST")
        return route.fulfill({ json: saved.length ? [VEHICLE] : [] });
      saved.push(route.request().postDataJSON());
      return route.fulfill({ status: 201, json: VEHICLE });
    },
  );
  await page.route(
    (url) => url.pathname === "/api/v1/rfid/readers",
    (route) => route.fulfill({ json: [] }),
  );
  const add = await openAdd(page, (await made.json()) as Account);
  await add.getByRole("button", { name: V.save }).click();

  const tag = page.getByRole("dialog", { name: V.tagTitleSet.replace("{plate}", PLATE) });
  await seeSuccess(page, V.savedTagNext.replace("{plate}", PLATE));
  await expect(tag).toBeVisible();
  expect(saved).toHaveLength(1);
  await tag.getByRole("button", { name: V.tagLater }).click();
  await expect(tag).toHaveCount(0);
  await seeSuccess(page, V.savedNoTag.replace("{plate}", PLATE));
  await expect(page.getByRole("row", { name: new RegExp(PLATE) })).toBeVisible();
});

test("a tag is stored only once the cloud registered it, and older tags go to the cloud from Tag RFID", async ({
  page,
  request,
}) => {
  const made = await request.post("/test-only/developer", { data: { clearRole: "KENDARAAN_UJI" } });
  expect(made.ok()).toBe(true);
  await page.route(
    (url) => url.pathname === "/api/v1/rfid/readers", // the edge's live reads: no edge here
    (route) => route.fulfill({ json: [] }),
  );
  await signIn(page, (await made.json()) as Account, "/kendaraan");
  const api = page.request; // signed in as that Developer
  const hex = randomBytes(8).toString("hex").toUpperCase();
  const company = await api.post("/api/v1/companies", {
    data: { name: `PT Tag Uji ${hex}`, kind: "TRANSPORTER" },
  });
  const digits = String(randomInt(1000, 10_000));
  const letters = String.fromCharCode(65 + randomInt(26), 65 + randomInt(26), 65 + randomInt(26));
  const vehicle = await api.post("/api/v1/vehicles", {
    data: {
      plate: `B ${digits} ${letters}`,
      type: "SKID_TANK",
      company_code: ((await company.json()) as { code: string }).code,
    },
  });
  expect(vehicle.status()).toBe(201);
  const { id } = (await vehicle.json()) as { id: string };
  const put = (epc: string) =>
    api.put(`/api/v1/vehicles/${id}/tag`, { data: { epc, side: "SOPIR" } });

  expect((await put(`${TAG_OFFLINE}${hex}`)).status()).toBe(503);
  expect((await put(`${TAG_TAKEN}${hex}`)).status()).toBe(409);
  const stored = await put(`E2${hex}`);
  expect(stored.status()).toBe(200);
  expect(((await stored.json()) as { tags: unknown[] }).tags).toEqual([
    { epc: `E2${hex}`, status: "ACTIVE", side: "SOPIR" },
  ]);

  const tabs = page.getByRole("group", { name: V.title }); // the list's column has the same name
  await tabs.getByRole("button", { name: V.tabs.tag }).click();
  await page.getByRole("button", { name: TEXT.rfidTags.upload.send }).click();
  await expect(page.getByRole("status", { name: TEXT.rfidTags.upload.result })).toBeVisible();
});

test("no company of the fitting kind yet: one is made in a modal and the vehicle form keeps its plate", async ({
  page,
  request,
}) => {
  const made = await request.post("/test-only/developer", { data: { clearRole: "KENDARAAN_UJI" } });
  expect(made.ok()).toBe(true);
  const C = TEXT.companies;
  const vehiclePosts: unknown[] = [];
  await page.route(
    (url) => url.pathname === "/api/v1/companies",
    (route) =>
      route.request().method() === "POST"
        ? route.fulfill({ status: 201, json: COMPANY })
        : route.fulfill({ json: [] }),
  );
  await page.route(
    (url) => url.pathname === "/api/v1/vehicles",
    (route) => {
      if (route.request().method() === "POST") vehiclePosts.push(route.request().postDataJSON());
      return route.fulfill({ json: [] });
    },
  );
  const add = await openAdd(page, (await made.json()) as Account);
  await add.getByRole("button", { name: C.addNew }).click();
  const company = page.getByRole("dialog", { name: C.addTitle });
  await company.getByRole("textbox", { name: C.name }).fill(COMPANY.name);
  await company.getByRole("button", { name: C.save }).click();

  await expect(company).toBeHidden();
  await expect(add).toContainText(COMPANY.name);
  await expect(add.getByRole("textbox", { name: V.plate })).toHaveValue("B9123KXA");
  expect(vehiclePosts).toEqual([]); // saving the company did not submit the vehicle form
});

test("Pasang Tag says how many tags each vehicle has, those without one first, and finds one by plate", async ({
  page,
  request,
  hasTouch,
}) => {
  const made = await request.post("/test-only/developer", { data: { clearRole: "KENDARAAN_UJI" } });
  expect(made.ok()).toBe(true);
  const R = TEXT.rfidRegister;
  const tag = (epc: string) => ({ epc, status: "ACTIVE", side: "SOPIR" });
  await page.route(
    (url) => url.pathname === "/api/v1/vehicles",
    (route) =>
      route.fulfill({
        json: [
          { ...VEHICLE, id: "v1", plate: "D 8083 FU", tags: [tag("E2AA")] },
          { ...VEHICLE, id: "v2", plate: "D 8265 FE", tags: [] },
          { ...VEHICLE, id: "v3", plate: "D 8710 FU", tags: [tag("E2BB"), tag("E2CC")] },
        ],
      }),
  );
  await page.route(
    (url) => url.pathname === "/api/v1/rfid/readers",
    (route) => route.fulfill({ json: [] }),
  );
  await signIn(page, (await made.json()) as Account, "/kendaraan");
  await page
    .getByRole("group", { name: V.title })
    .getByRole("button", { name: V.tabs.pasang })
    .click();
  const field = page.getByRole("combobox", { name: R.pick });
  const options = page.getByRole("listbox", { name: R.pick }).getByRole("option");
  await field.click();
  await expect(options).toHaveText([
    R.pick,
    `D 8265 FE · ${COMPANY.name} · Belum ada tag RFID`,
    `D 8083 FU · ${COMPANY.name} · Sudah 1 tag`,
  ]);

  const search = page.getByRole("searchbox", { name: TEXT.searchSelect.search });
  // a touch screen's keyboard would cover the list, so there the field keeps the focus
  await expect(hasTouch ? field : search).toBeFocused();
  await search.fill("zz");
  await expect(page.getByText(TEXT.searchSelect.none)).toBeVisible();
  await search.fill("d8083");
  await expect(options).toHaveCount(1);
  await search.press("Enter");
  await expect(field).toBeFocused();
  await expect(field).toContainText("D 8083 FU");
  await expect(page.getByText("E2AA")).toBeVisible();

  await field.click();
  await search.press("Escape");
  await expect(options).toHaveCount(0);
  await expect(field).toContainText("D 8083 FU");
});
