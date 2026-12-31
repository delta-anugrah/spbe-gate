import { randomInt } from "node:crypto";
import { createRequire } from "node:module";

import { expect, test } from "./fixtures.ts";
import { TEXT } from "./i18n.ts";
import { type Account, seeSuccess, signIn } from "./session.ts";

type Row = { code: string; data: object };
type Client = {
  connect: () => Promise<void>;
  end: () => Promise<void>;
  query: (sql: string, values: string[]) => Promise<{ rows: Row[] }>;
};
// pg is the web app's dependency, not the workspace root's
const pg = createRequire(new URL("../apps/web/package.json", import.meta.url))("pg") as {
  Client: new (config: { connectionString: string | undefined }) => Client;
};
const UNAUTHORIZED = 401;
const NAME = `PT Uji Pemakaian ${randomInt(1_000_000)}`; // a name is used once, and the database outlives the run
const FOUR_SIGN_INS_MS = 90_000;

test.use({ allowedConsoleErrors: /status of 401/ }); // the wrong PIN

test("with event_log on, a sign-in, a wrong PIN, a new company and the sign-out are recorded, and nothing with it off", async ({
  page,
  request,
}) => {
  test.setTimeout(FOUR_SIGN_INS_MS);
  const made = await request.post("/test-only/developer", { data: { clearRole: "PEMAKAIAN_UJI" } });
  expect(made.ok()).toBe(true);
  const developer = (await made.json()) as Account;
  // eslint-disable-next-line no-restricted-properties -- make e2e passes its own Postgres
  const db = new pg.Client({ connectionString: process.env.DATABASE_URL });
  await db.connect();
  await db.query("DELETE FROM gate_settings WHERE key = 'event_log'", []); // off, whatever a stopped run left
  const rows = async () => {
    const sql = "SELECT code, data FROM site_events WHERE data->>'who' = $1 ORDER BY at, id";
    return (await db.query(sql, [developer.code])).rows;
  };
  const box = page.getByRole("checkbox", { name: TEXT.gateSettingsPage.event_log.label });
  const save = async (on: boolean) => {
    await box.setChecked(on);
    await page.getByRole("button", { name: TEXT.gateSettingsPage.save, exact: true }).click();
    await seeSuccess(page, TEXT.gateSettingsPage.saved);
  };
  const signOut = async () => {
    await page.getByRole("button", { name: TEXT.shell.logout, exact: true }).click();
    await expect(page).toHaveURL(/\/login/);
  };

  await signIn(page, developer, "/developer/setelan-gate");
  expect(await rows()).toEqual([]);
  await save(true);
  await signOut();

  await page.getByLabel(TEXT.login.code).fill(developer.code);
  await page.getByLabel(TEXT.login.pin, { exact: true }).fill("0000");
  const refused = page.waitForResponse((r) => r.url().endsWith("/auth/login"));
  await page.getByRole("button", { name: TEXT.login.signIn }).click();
  expect((await refused).status()).toBe(UNAUTHORIZED);

  await signIn(page, developer, "/perusahaan");
  await page.getByRole("button", { name: TEXT.companies.addTitle }).click();
  const add = page.getByRole("dialog", { name: TEXT.companies.addTitle });
  await add.getByRole("textbox", { name: TEXT.companies.name }).fill(NAME);
  await add.getByRole("button", { name: TEXT.companies.save }).click();
  await seeSuccess(page, NAME);
  await signOut();

  const who = { who: developer.code, name: "Developer Uji", role: "Developer" };
  await expect.poll(rows).toEqual([
    { code: "SIGN_OUT", data: who },
    { code: "SIGN_IN", data: { ...who, result: "wrong" } },
    { code: "SIGN_IN", data: { ...who, result: "ok" } },
    { code: "STAFF_ACTION", data: { ...who, what: "COMPANY", act: "ADD" } },
    { code: "SIGN_OUT", data: who },
  ]);

  await signIn(page, developer, "/developer/setelan-gate"); // recorded too: the switch is still on
  await save(false);
  const kept = (await rows()).length;
  await signOut();
  await signIn(page, developer, "/perusahaan");
  expect(await rows()).toHaveLength(kept);
  await db.end();
});
