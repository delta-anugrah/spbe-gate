import { expect, test } from "./fixtures.ts";
import { TEXT } from "./i18n.ts";
import { type Account, signIn } from "./session.ts";

const T = TEXT.faceFailures;
const failure = (n: number, scan: string, reason: string, hint: string | null) => ({
  id: `178304040000${n}-${scan}-${reason}`,
  ts: `2026-12-30T0${n}:00:00Z`,
  scan,
  reason,
  hint,
});
const KEPT = [
  failure(2, "gate", "NO_MATCH", "YAW"),
  failure(1, "register", "MULTIPLE_FACES", null),
];

test("a Developer sees why a face scan failed, and its picture once asked for", async ({
  page,
  request,
}) => {
  const made = await request.post("/test-only/developer", { data: { clearRole: "GAGAL_UJI" } });
  expect(made.ok()).toBe(true);
  await page.route("**/api/v1/rfid/readers", (route) => route.fulfill({ json: [] })); // the first tab
  await page.route("**/api/v1/face-failures", (route) => route.fulfill({ json: KEPT }));
  await page.route("**/api/v1/face-failures/*.jpg", (route) =>
    route.fulfill({
      contentType: "image/svg+xml",
      body: '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="360"/>',
    }),
  );
  await signIn(page, (await made.json()) as Account, "/developer/perangkat");

  await page.getByRole("button", { name: TEXT.devicesPage.tabs.faceFailures, exact: true }).click();
  const gate = page.getByRole("row", { name: `${T.reason.NO_MATCH}, ${T.reason.YAW}` });
  const register = page.getByRole("row", { name: T.reason.MULTIPLE_FACES });
  await expect(gate).toContainText(T.scan.gate);
  await expect(register).toContainText(T.scan.register);

  await page.getByRole("searchbox").fill(T.reason.YAW);
  await expect(register).toHaveCount(0);
  await expect(gate.getByRole("img")).toHaveCount(0); // no face before it is asked for
  await gate.getByRole("button", { name: T.photo }).click();
  await expect(gate.getByRole("img")).toBeVisible();
});
