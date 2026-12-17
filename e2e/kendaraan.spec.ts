import type { Page } from "@playwright/test";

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
    (url) => url.pathname === "/api/companies",
    (route) => route.fulfill({ json: [COMPANY] }),
  );
  await page.route(
    (url) => url.pathname === "/api/vehicles",
    (route) => {
      if (route.request().method() !== "POST")
        return route.fulfill({ json: saved.length ? [VEHICLE] : [] });
      saved.push(route.request().postDataJSON());
      return route.fulfill({ status: 201, json: VEHICLE });
    },
  );
  await page.route(
    (url) => url.pathname === "/api/rfid/readers",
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

test("no company of the fitting kind yet: one is made in a modal and the vehicle form keeps its plate", async ({
  page,
  request,
}) => {
  const made = await request.post("/test-only/developer", { data: { clearRole: "KENDARAAN_UJI" } });
  expect(made.ok()).toBe(true);
  const C = TEXT.companies;
  const vehiclePosts: unknown[] = [];
  await page.route(
    (url) => url.pathname === "/api/companies",
    (route) =>
      route.request().method() === "POST"
        ? route.fulfill({ status: 201, json: COMPANY })
        : route.fulfill({ json: [] }),
  );
  await page.route(
    (url) => url.pathname === "/api/vehicles",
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
