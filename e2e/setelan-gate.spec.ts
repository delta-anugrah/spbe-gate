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
    await page.getByRole("button", { name: TEXT.gateSettingsPage.save }).click();
    await expect(page.getByText(TEXT.gateSettingsPage.saved)).toBeVisible();
    await page.reload(); // the sidebar reads the switches when the page loads
  };

  await signIn(page, developer, "/developer/setelan-gate");
  await save(true);
  await expect(box).toBeChecked();
  await expect(nav(page).getByRole("link", { name: menu })).toBeVisible();

  await save(false);
  await expect(box).not.toBeChecked();
  await expect(nav(page).getByRole("link", { name: menu })).toHaveCount(0);
});
