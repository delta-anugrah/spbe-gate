import { expect, test } from "./fixtures.ts";
import { TEXT } from "./i18n.ts";
import { type Account, nav, signIn } from "./session.ts";

// desktop and mobile run side by side on one database, so each flips its own switch
const SWITCH = {
  desktop: { key: "exit_check", menu: TEXT.shell.nav.process },
  mobile: { key: "doc_check", menu: TEXT.shell.nav.documents },
} as const;

test("a Developer switches an optional check on and its menu shows, then off again", async ({
  page,
  request,
}) => {
  const { key, menu } = SWITCH[test.info().project.name as keyof typeof SWITCH];
  const made = await request.post("/test-only/developer", { data: { clearRole: "SETELAN_UJI" } });
  expect(made.ok()).toBe(true);
  const developer = (await made.json()) as Account;
  const box = page.getByRole("checkbox", { name: TEXT.gateSettingsPage[key].label });
  const save = async (on: boolean) => {
    await box.setChecked(on);
    await page.getByRole("button", { name: TEXT.gateSettingsPage.save, exact: true }).click();
    await expect(page.getByText(TEXT.gateSettingsPage.saved)).toBeVisible();
    await page.reload(); // the sidebar reads the switches when the page loads
  };

  await signIn(page, developer, "/developer/setelan-gate");
  await save(true);
  await expect(box).toBeChecked();
  await expect(nav(page).getByRole("link", { includeHidden: true, name: menu })).toBeAttached();

  await save(false);
  await expect(box).not.toBeChecked();
  // a Developer still sees the page, marked off; every other role is refused it
  await expect(nav(page).getByRole("link", { includeHidden: true, name: menu })).toContainText(
    TEXT.shell.off,
  );
});

const OK = 200;
const REDIRECT = 307;
const SUPERVISOR: Account = { code: "SPV-001", pin: "123456" }; // the first supervisor, SUPERVISOR_PIN's default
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
    await page.context().clearCookies();
    // the page switches: Peran & Akses, tab Halaman
    await signIn(page, developer, "/developer/peran-akses");
    await page.getByRole("button", { name: TEXT.accessPage.tabs.halaman, exact: true }).click();
    await box.setChecked(on);
    await page.getByRole("button", { name: TEXT.gateSettingsPage.pages.save }).click();
    await expect(page.getByText(TEXT.gateSettingsPage.pages.saved)).toBeVisible();
  };
  const supervisorOpens = async () => {
    await page.context().clearCookies();
    await signIn(page, SUPERVISOR, "/petugas");
    return page.request.get(path, { maxRedirects: 0 });
  };

  await asDeveloper(false);
  const refused = await supervisorOpens();
  expect(refused.status()).toBe(REDIRECT);
  expect(refused.headers().location).not.toContain(path);
  await expect(nav(page).getByRole("link", { includeHidden: true, name: menu })).toHaveCount(0);

  await asDeveloper(true);
  expect((await supervisorOpens()).status()).toBe(OK);
});
