import { expect, test } from "./fixtures.ts";
import { TEXT } from "./i18n.ts";
import { type Account, nav, seeSuccess, signIn } from "./session.ts";

// desktop and mobile run side by side on one database, so each flips its own switch (doc_check is dokumen-gate.spec's)
const SWITCH = {
  desktop: { key: "exit_check", menu: TEXT.shell.nav.process, path: "/proses" },
  mobile: { key: "live_gate", menu: TEXT.shell.nav.gateLive, path: "/gate-langsung" },
} as const;
const OK = 200;
const REDIRECT = 307;

test("a Developer switches an optional check on and its menu shows, then off again", async ({
  page,
  request,
}) => {
  const { key, menu, path } = SWITCH[test.info().project.name as keyof typeof SWITCH];
  const made = await request.post("/test-only/developer", { data: { clearRole: "SETELAN_UJI" } });
  expect(made.ok()).toBe(true);
  const developer = (await made.json()) as Account;
  const box = page.getByRole("checkbox", { name: TEXT.gateSettingsPage[key].label });
  const save = async (on: boolean) => {
    await box.setChecked(on);
    await page.getByRole("button", { name: TEXT.gateSettingsPage.save, exact: true }).click();
    await seeSuccess(page, TEXT.gateSettingsPage.saved);
    await page.reload(); // the sidebar reads the switches when the page loads
  };

  await signIn(page, developer, "/developer/setelan-gate");
  await save(true);
  await expect(box).toBeChecked();
  await expect(
    nav(page).getByRole("link", { exact: true, includeHidden: true, name: menu }),
  ).toBeAttached();
  expect((await page.request.get(path, { maxRedirects: 0 })).status()).toBe(OK);

  await save(false);
  await expect(box).not.toBeChecked();
  // the page is gone for every role, a Developer too: no menu, its address sends it elsewhere
  await expect(
    nav(page).getByRole("link", { exact: true, includeHidden: true, name: menu }),
  ).toHaveCount(0);
  const refused = await page.request.get(path, { maxRedirects: 0 });
  expect(refused.status()).toBe(REDIRECT);
  expect(refused.headers().location).not.toContain(path);
});

const SUPERVISOR: Account = { code: "SPV-001", pin: "123456" }; // the first gate keeper, SUPERVISOR_PIN's default (migration 0022)
const PAGE = {
  desktop: { path: "/skid-tank", menu: TEXT.shell.nav.tank, name: TEXT.features["skid-tank"] },
  mobile: { path: "/truk-agen", menu: TEXT.shell.nav.truck, name: TEXT.features["truk-agen"] },
} as const;

test("a page switched off is refused to a Supervisor by its address, then opens again", async ({
  page,
  request,
}) => {
  const { path, menu, name } = PAGE[test.info().project.name as keyof typeof PAGE];
  const made = await request.post("/test-only/developer", { data: { clearRole: "HALAMAN_UJI" } });
  expect(made.ok()).toBe(true);
  const developer = (await made.json()) as Account;
  const box = page.getByRole("checkbox", { name, exact: true });
  const asDeveloper = async (on: boolean) => {
    await page.goto("about:blank"); // a page still polling would turn to the login in the middle of the next sign-in
    await page.context().clearCookies();
    // the page switches: Setelan Gate, tab Halaman
    await signIn(page, developer, "/developer/setelan-gate");
    await page.getByRole("button", { name: TEXT.gateSettingsPage.tabs.pages, exact: true }).click();
    await box.setChecked(on);
    await page.getByRole("button", { name: TEXT.gateSettingsPage.pages.save }).click();
    await seeSuccess(page, TEXT.gateSettingsPage.pages.saved);
  };
  const supervisorOpens = async () => {
    await page.goto("about:blank"); // a page still polling would turn to the login in the middle of the next sign-in
    await page.context().clearCookies();
    await signIn(page, SUPERVISOR, "/petugas");
    return page.request.get(path, { maxRedirects: 0 });
  };

  await asDeveloper(false);
  await page.reload(); // a Developer still sees a page switched off here, marked off
  await expect(nav(page).getByRole("link", { includeHidden: true, name: menu })).toContainText(
    TEXT.shell.off,
  );
  const refused = await supervisorOpens();
  expect(refused.status()).toBe(REDIRECT);
  expect(refused.headers().location).not.toContain(path);
  await expect(nav(page).getByRole("link", { includeHidden: true, name: menu })).toHaveCount(0);

  await asDeveloper(true);
  expect((await supervisorOpens()).status()).toBe(OK);
});
