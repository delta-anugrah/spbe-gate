import type { Locator, Page } from "@playwright/test";
import { expect, test } from "./fixtures.ts";
import { TEXT } from "./i18n.ts";
import { type Account, hydrated, nav, seeSuccess, signIn } from "./session.ts";

const NOT_FOUND = 404;
const SUPERVISOR: Account = { code: "SPV-001", pin: "123456" }; // the first gate keeper, SUPERVISOR_PIN's default (migration 0022)
const PIN = "246810";
const STAFF_NAME = "Admin Uji";
// desktop and mobile run side by side on one database, so each makes its own role
const ROLES = {
  desktop: { name: "Admin SPBE", prefix: "ADM" },
  mobile: { name: "Admin SPBE Ponsel", prefix: "ADP" },
} as const;

let developer: Account;
let account: Account;

test.describe.configure({ mode: "serial" });

/** The project's role: name, code prefix and the code the server makes from the name. */
function role() {
  const r = ROLES[test.info().project.name as keyof typeof ROLES];
  return { ...r, code: r.name.toUpperCase().replaceAll(" ", "_") };
}

/** A message with its {placeholders} filled in. */
function fill(text: string, values: Record<string, string | number>): string {
  return text.replace(/\{(\w+)\}/g, (_, key: string) => String(values[key]));
}

async function open(page: Page, path: string): Promise<void> {
  await page.goto(path);
  await hydrated(page);
}

/** Chooses an option of the app's Select: open its list, then press the option. */
async function pick(page: Page, field: Locator, option: string): Promise<void> {
  await field.click();
  await page.getByRole("option", { name: option, exact: true }).click();
  await expect(field).toHaveText(option);
}

async function openRowMenu(page: Page, name: string): Promise<void> {
  await page.getByRole("button", { name: fill(TEXT.table.actions, { name }), exact: true }).click();
}

test("a Developer makes a role, grants it Logbook and gives it an account", async ({
  page,
  request,
}) => {
  const r = role();
  const made = await request.post("/test-only/developer", { data: { clearRole: r.code } });
  expect(made.ok()).toBe(true);
  developer = (await made.json()) as Account;

  await signIn(page, developer, "/developer/peran-akses");
  await page.getByRole("button", { name: TEXT.rolesPage.addTitle }).click();
  await page.getByLabel(TEXT.rolesPage.name).fill(r.name);
  await page.getByLabel(TEXT.rolesPage.prefix).fill(r.prefix);
  await page.getByRole("button", { name: TEXT.rolesPage.save }).click();
  await seeSuccess(page, fill(TEXT.rolesPage.saved, { name: r.name }));

  await page.getByRole("button", { name: TEXT.accessPage.tabs.hakAkses, exact: true }).click();
  const cell = (feature: string, roleName: string) =>
    page.getByRole("combobox", {
      name: fill(TEXT.grantsPage.cell, { feature, role: roleName }),
      exact: true,
    });
  // locked: the Developer's own column and a Developer-only feature
  await expect(page.getByRole("img", { name: TEXT.grantsPage.locked }).first()).toBeVisible();
  await expect(cell(TEXT.features.logbook, "Developer")).toHaveCount(0);
  await expect(cell(TEXT.features["hak-akses"], r.name)).toHaveCount(0);
  await pick(page, cell(TEXT.features.logbook, r.name), TEXT.grantsPage.VIEW);
  await page.getByRole("button", { name: fill(TEXT.grantsPage.save, { count: 1 }) }).click();
  await seeSuccess(page, TEXT.grantsPage.saved);

  await open(page, "/petugas");
  await page.getByRole("button", { name: TEXT.staffPage.formTitle }).click();
  await page.getByLabel(TEXT.staffPage.name).fill(STAFF_NAME);
  await pick(page, page.getByRole("combobox", { name: TEXT.staffPage.role }), r.name);
  await page.getByLabel(TEXT.staffPage.pin).fill(PIN);
  await page.getByLabel(TEXT.staffPage.pinAgain).fill(PIN);
  await page.getByRole("button", { name: TEXT.staffPage.save }).click();
  account = { code: `${r.prefix}-001`, pin: PIN };
  await seeSuccess(page, fill(TEXT.staffPage.saved, { name: STAFF_NAME, code: account.code }));

  // a Developer may reset an account's PIN, switch it off and change its role
  await page.getByLabel(TEXT.table.search).fill(account.code);
  await expect(page.getByRole("cell", { name: r.name, exact: true })).toBeVisible();
  await openRowMenu(page, STAFF_NAME);
  await expect(page.getByRole("button", { name: TEXT.staffPage.changePin })).toBeVisible();
  await expect(page.getByRole("button", { name: TEXT.staffPage.deactivate })).toBeVisible();
  await expect(page.getByRole("button", { name: TEXT.staffPage.changeRole })).toBeVisible();
});

test("the role's account sees only Logbook, and Petugas sends it back", async ({ page }) => {
  await signIn(page, account, "/logbook");
  await expect(nav(page).getByRole("link", { includeHidden: true })).toHaveText([
    TEXT.shell.nav.logbook,
  ]);
  await page.goto("/petugas");
  await expect(page).toHaveURL(/\/logbook$/);
});

test("a Developer ticks a Dokumen action for the role, and it stays after a reload", async ({
  page,
}) => {
  const r = role();
  await signIn(page, developer, "/developer/peran-akses");
  await page.getByRole("button", { name: TEXT.accessPage.tabs.hakAkses, exact: true }).click();
  const name = (feature: string) => fill(TEXT.grantsPage.cell, { feature, role: r.name });
  const edit = page.getByRole("checkbox", { name: name(TEXT.actions.dokumen.ubah), exact: true });
  await expect(edit).toBeDisabled(); // no Dokumen level yet
  await pick(
    page,
    page.getByRole("combobox", { name: name(TEXT.shell.nav.documents), exact: true }),
    TEXT.grantsPage.VIEW,
  );
  await edit.check();
  await page.getByRole("button", { name: fill(TEXT.grantsPage.save, { count: 2 }) }).click();
  await seeSuccess(page, TEXT.grantsPage.saved);

  await open(page, "/developer/peran-akses?tab=hak-akses");
  await expect(edit).toBeChecked();
  const cancel = page.getByRole("checkbox", {
    name: name(TEXT.actions.dokumen.batal),
    exact: true,
  });
  await expect(cancel).not.toBeChecked();
});

test.describe("with the refusal's console error", () => {
  test.use({ allowedConsoleErrors: /status of 409/ });

  test("a role still in use is not deleted", async ({ page }) => {
    const r = role();
    await signIn(page, developer, "/petugas");
    await open(page, "/developer/peran"); // the old address opens its tab
    await expect(page).toHaveURL(/\/developer\/peran-akses\?tab=peran$/);
    await openRowMenu(page, r.name);
    await page.getByRole("button", { name: TEXT.rolesPage.remove }).click();
    await page.getByRole("dialog").getByRole("button", { name: TEXT.rolesPage.remove }).click();
    await expect(page.getByText(fill(TEXT.reasons.ROLE_IN_USE, { count: 1 }))).toBeVisible();
    await expect(page.getByRole("cell", { name: r.name, exact: true })).toBeVisible();
  });
});

test("the first gate keeper adds staff but never resets, switches off or re-roles another", async ({
  page,
  request,
}) => {
  await signIn(page, SUPERVISOR, "/petugas");
  await expect(
    nav(page).getByRole("link", { includeHidden: true, name: TEXT.shell.nav.staff }),
  ).toBeAttached();
  await expect(
    nav(page).getByRole("group", { includeHidden: true, name: TEXT.shell.groups.developer }),
  ).toHaveCount(0);
  await expect(page.getByRole("button", { name: TEXT.staffPage.formTitle })).toBeVisible();
  await expect(page.getByRole("cell", { name: SUPERVISOR.code, exact: true })).toBeVisible();
  // no row menu: another's PIN, switch-off and role are a Developer's
  await expect(page.getByRole("button", { name: /^Aksi untuk / })).toHaveCount(0);

  const staff = (await (await page.request.get("/api/v1/staff")).json()) as {
    id: string;
    code: string;
  }[];
  const id = staff.find((s) => s.code === account.code)?.id;
  expect(id).toBeDefined();
  const refused = [
    await page.request.put(`/api/v1/staff/${id}/pin`, { data: { pin: "135790" } }),
    await page.request.delete(`/api/v1/staff/${id}`),
    await page.request.put(`/api/v1/staff/${id}/role`, { data: { role: "GATE_KEEPER" } }),
  ];
  expect(refused.map((r) => r.status())).toEqual([403, 403, 403]);
  const login = await request.post("/api/v1/auth/login", { data: account });
  expect(login.ok()).toBe(true); // its PIN unchanged, still in service
});

test("the developer test route is absent outside the test env", async ({
  request,
  outsideTestURL,
}) => {
  const res = await request.post(`${outsideTestURL}/test-only/developer`, { data: {} });
  expect(res.status()).toBe(NOT_FOUND);
});
