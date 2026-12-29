import { EMPTY_LANE, fakeGate } from "./fake-lane.ts";
import { expect, test } from "./fixtures.ts";
import { TEXT } from "./i18n.ts";
import { type Account, signIn } from "./session.ts";

// eslint-disable-next-line no-restricted-properties -- a folder for the screenshots, only when asked
const SHOTS = process.env.KONEKSI_SHOTS;

test("the sign-in says the signal is weak while an answer is late, and clears once it is quick", async ({
  page,
}) => {
  let release: (() => void) | undefined;
  let hang = true;
  await page.route("**/api/v1/ping", async (route) => {
    if (hang)
      await new Promise<void>((resolve) => {
        release = resolve;
      });
    await route.fulfill({ status: 204 }).catch(() => undefined); // the page gave this one up
  });
  await page.goto("/login");
  await expect(page.getByText(TEXT.shell.linkSlow)).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/login-lemah.png` });
  hang = false;
  release?.();
  await expect(page.getByText(TEXT.shell.linkSlow)).toHaveCount(0, { timeout: 10_000 });
});

test("the gate says the barrier's relay is cut off, and the lane that it did not respond", async ({
  page,
  request,
}) => {
  const made = await request.post("/test-only/developer", { data: { clearRole: "KONEKSI_UJI" } });
  expect(made.ok()).toBe(true);
  await fakeGate(page);
  await page.route(
    (url) => url.pathname.startsWith("/api/v1/lanes/"),
    (route) => route.fulfill({ json: { ...EMPTY_LANE, barrier: "fault" } }),
  );
  await signIn(page, (await made.json()) as Account, "/gate");
  let relay = false; // after the sign-in, whose own fake health would win
  await page.route("**/api/v1/health", (route) =>
    route.fulfill({
      json: { status: "ok", db: true, cameras: {}, io: { "relay-wifi": relay }, outbox: null },
    }),
  );
  await page.reload();
  await expect(page.getByText(TEXT.shell.relayDown)).toBeVisible();
  await expect(page.getByText(TEXT.gate.barrierFault)).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/gate-relay.png` });
  relay = true;
  await page.reload();
  await expect(page.getByText(TEXT.gate.barrierFault)).toBeVisible();
  await expect(page.getByText(TEXT.shell.relayDown)).toHaveCount(0);
});
