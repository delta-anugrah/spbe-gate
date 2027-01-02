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

test("with the loop unreadable Selesai asks first, and an unanswered question does not wait for the next truck", async ({
  page,
  request,
}) => {
  const made = await request.post("/test-only/developer", { data: { clearRole: "KONEKSI_UJI" } });
  expect(made.ok()).toBe(true);
  const passing = { ...EMPTY_LANE, state: "PASSING", barrier: "open", loop_sensor: true };
  let lane: object = { ...passing, attempt_id: "a1", loop_lost: true };
  let left = 0;
  await fakeGate(page);
  await page.route(
    (url) => url.pathname.startsWith("/api/v1/lanes/"),
    (route) => {
      if (route.request().method() === "POST") left += 1;
      return route.fulfill({ json: lane });
    },
  );
  await signIn(page, (await made.json()) as Account, "/gate");
  const finish = page.getByRole("button", { name: TEXT.gate.done, exact: true });
  const question = page.getByText(TEXT.gate.doneMessage);
  await finish.click();
  await expect(question).toBeVisible();

  lane = { ...passing, attempt_id: "a1", loop_lost: false }; // the loop reads again
  await expect(question).toHaveCount(0);
  lane = { ...passing, attempt_id: "a2", loop_lost: true }; // the next truck
  await expect(finish).toBeVisible();
  await expect(question).toHaveCount(0);
  expect(left).toBe(0);

  await finish.click();
  await page.getByRole("button", { name: TEXT.gate.doneConfirm }).click();
  await expect.poll(() => left).toBe(1);
});

test("barriers left up are said in red, and Turun lowers them through Palang Darurat's press", async ({
  page,
  request,
}) => {
  const made = await request.post("/test-only/developer", { data: { clearRole: "KONEKSI_UJI" } });
  expect(made.ok()).toBe(true);
  let lane = { ...EMPTY_LANE, barrier: "open", barrier_up: true };
  const sent: unknown[] = [];
  await fakeGate(page);
  await page.route(
    (url) => url.pathname.startsWith("/api/v1/lanes/"),
    (route) => route.fulfill({ json: lane }),
  );
  const relay = { module: "relay-wifi", driver: "esp32_http", coils: [1, 3], close_coils: [2, 4] };
  const row = { ...relay, ok: true, relays: "0000", emergency: { held: false, since: null } };
  await page.route("**/api/v1/io/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/emergency")) {
      sent.push([path, route.request().postDataJSON()]);
      lane = { ...EMPTY_LANE, barrier: "closed", barrier_up: false };
      return route.fulfill({ status: 204 });
    }
    const lanes = ["IN-1", "OUT-1"];
    const json = path.endsWith("/loops")
      ? lanes.map((l) => ({ lane: l, sensor: true }))
      : lanes.map((l) => ({ ...row, lane: l, holdable: true }));
    return route.fulfill({ json });
  });
  await signIn(page, (await made.json()) as Account, "/gate");
  const line = page.getByText(TEXT.emergency.up.open);
  await expect(line).toBeVisible();
  await expect(page.getByText(TEXT.gate.barrierClosed)).toHaveCount(0);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/palang-terbuka.png` });
  const turun = page.getByRole("button", { name: TEXT.emergency.buttons.both_down });
  await turun.click();
  await turun.last().click(); // the question's yes
  await expect(line).toHaveCount(0);
  await expect(page.getByText(TEXT.gate.barrierClosed)).toBeVisible();
  expect(sent).toEqual([
    [
      "/api/v1/io/barriers/IN-1/emergency",
      { action: "close", which: "both", confirm_no_loop: false },
    ],
  ]);
});

test("a truck of an inactive company is held, and a dialog says why by itself", async ({
  page,
  request,
}) => {
  const made = await request.post("/test-only/developer", { data: { clearRole: "KONEKSI_UJI" } });
  expect(made.ok()).toBe(true);
  const held = {
    ...EMPTY_LANE,
    state: "HOLD",
    hold: "COMPANY_INACTIVE",
    attempt_id: "a1",
    vehicle: { id: "v1", plate: "B 9123 KXA", type: "SKID_TANK" },
  };
  await fakeGate(page);
  await page.route(
    (url) => url.pathname.startsWith("/api/v1/lanes/"),
    (route) => route.fulfill({ json: held }),
  );
  await signIn(page, (await made.json()) as Account, "/gate");
  const dialog = page.getByRole("dialog", { name: TEXT.gate.companyInactive.title });
  await expect(dialog).toContainText("B 9123 KXA");
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/pt-nonaktif.png` });
  await dialog.getByRole("button", { name: TEXT.gate.companyInactive.ok }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByText(TEXT.holds.COMPANY_INACTIVE)).toBeVisible();
  await expect(page.getByRole("button", { name: TEXT.gate.allow, exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: TEXT.gate.reject, exact: true })).toBeVisible();
});

test("a tag that just passed counts down, and Proses sekarang takes it after a yes", async ({
  page,
  request,
}) => {
  const made = await request.post("/test-only/developer", { data: { clearRole: "KONEKSI_UJI" } });
  expect(made.ok()).toBe(true);
  const plate = "B 9001 UJI";
  const sent: unknown[] = [];
  await fakeGate(page);
  await page.route(
    (url) => url.pathname.startsWith("/api/v1/lanes/"),
    (route) => {
      const skip = route.request().method() === "POST";
      if (skip)
        sent.push([new URL(route.request().url()).pathname, route.request().postDataJSON()]);
      const tag_rest = sent.length > 0 ? null : { plate, left_s: 42 };
      return route.fulfill({ json: { ...EMPTY_LANE, tag_rest } });
    },
  );
  await signIn(page, (await made.json()) as Account, "/gate");
  const told = TEXT.gate.tagRest.replace("{plate}", plate).replace("{left}", "42");
  await expect(page.getByText(told)).toBeVisible();
  await page.getByRole("button", { name: TEXT.gate.skipRest, exact: true }).click();
  expect(sent).toEqual([]);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/skip-rest.png` });
  await page.getByRole("button", { name: TEXT.gate.skipRestConfirm }).click();
  await expect(page.getByText(told)).toHaveCount(0);
  expect(sent).toEqual([["/api/v1/lanes/IN-1/skip-rest", { plate }]]);
});
