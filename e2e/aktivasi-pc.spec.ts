import type { APIRequestContext } from "@playwright/test";
import { AGEN_URL, GOOD_CODE } from "./fake-agent-config.ts";
import { expect, test } from "./fixtures.ts";
import { TEXT } from "./i18n.ts";
import { type Account, signIn } from "./session.ts";

const PATH = "/developer/aktivasi-pc";
const SUPERVISOR: Account = { code: "SPV-001", pin: "123456" }; // the first gate keeper, SUPERVISOR_PIN's default (migration 0022)
const REFUSAL =
  "Kode aktivasi tidak sah atau sudah tidak berlaku. Buat kode baru di halaman Bengkel.";
const PC_NAME = "PL-00012";
const QR_PHOTO = "e2e/fixtures/qr-kode.png";
// a valid 1x1 picture with no QR in it
const BLANK_PHOTO = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
  "base64",
);

let developer: Account;

test.describe.configure({ mode: "serial" });

async function agent(request: APIRequestContext, mode: "reset" | "down"): Promise<void> {
  const res = await request.post(`${AGEN_URL}/test/mode`, { data: { mode } });
  expect(res.ok()).toBe(true);
}

test("a Developer sees the PC is not activated, and a QR photo fills in the code", async ({
  page,
  request,
}) => {
  await agent(request, "reset");
  const made = await request.post("/test-only/developer", { data: { clearRole: "AKTIVASI_UJI" } });
  expect(made.ok()).toBe(true);
  developer = (await made.json()) as Account;

  await signIn(page, developer, PATH);
  await expect(page.getByText(TEXT.pcPage.notActive)).toBeVisible();
  await expect(page.getByText("mesin.pertapas.id")).toBeVisible();

  const code = page.getByLabel(TEXT.pcPage.code);
  await page.locator('input[type="file"]').setInputFiles({
    name: "foto.png",
    mimeType: "image/png",
    buffer: BLANK_PHOTO,
  });
  await expect(page.getByText(TEXT.pcPage.qrFailed)).toBeVisible();
  await expect(code).toHaveValue("");

  await page.locator('input[type="file"]').setInputFiles(QR_PHOTO);
  await expect(code).toHaveValue(GOOD_CODE);
  await expect(page.getByText(TEXT.pcPage.qrFailed)).toHaveCount(0);
});

test.describe("with the refusal's console error", () => {
  test.use({ allowedConsoleErrors: /status of 422/ });

  test("a wrong code shows the agent's own words", async ({ page }) => {
    await signIn(page, developer, PATH);
    await page.getByLabel(TEXT.pcPage.code).fill("aaaa bbbb cccc");
    await page.getByRole("button", { name: TEXT.pcPage.activate, exact: true }).click(); // not the Cloud light's "Belum aktivasi"
    await expect(page.getByText(REFUSAL)).toBeVisible();
    await expect(page.getByText(TEXT.pcPage.notActive)).toBeVisible();
  });
});

test("a typed code, in any case, activates the PC", async ({ page }) => {
  await signIn(page, developer, PATH);
  const activate = page.getByRole("button", { name: TEXT.pcPage.activate, exact: true });
  await expect(activate).toBeDisabled();
  await page.getByLabel(TEXT.pcPage.code).fill(GOOD_CODE.toLowerCase().replaceAll("-", " "));
  await activate.click();
  await expect(page.getByText(TEXT.pcPage.activeAs.replace("{name}", PC_NAME))).toBeVisible();
  await expect(activate).toHaveCount(0);
  await expect(page.getByText(TEXT.pcPage.noAlarms)).toBeVisible();
});

test("a Developer sees the update card and asks for a check once", async ({ page }) => {
  const card = page.getByRole("region", { name: TEXT.pcPage.update.title });
  await signIn(page, developer, PATH);
  await expect(card.getByText("0.1.7")).toBeVisible();
  await expect(card.getByText(TEXT.pcPage.update.steps["tunggu-lajur"])).toBeVisible();
  await expect(card.getByText(TEXT.pcPage.update.reasons["tujuan-berubah"])).toBeVisible();

  const check = card.getByRole("button", { name: TEXT.pcPage.update.check });
  await check.click();
  await expect(card.getByText(TEXT.pcPage.update.asked)).toBeVisible();
  await expect(card.getByText(TEXT.pcPage.update.request, { exact: true })).toBeVisible();
  await page.screenshot({ path: "e2e/.output/pembaruan-aplikasi.png", fullPage: true });
  await check.click();
  await expect(card.getByText(TEXT.pcPage.update.already)).toBeVisible();
});

test.describe("with the agent's refusal in the console", () => {
  test.use({ allowedConsoleErrors: /status of 502/ });

  test("a stopped agent says so in plain words", async ({ page, request }) => {
    await agent(request, "down");
    await signIn(page, developer, PATH);
    await expect(page.getByText(TEXT.reasons.AGEN_DOWN)).toBeVisible();
    await agent(request, "reset");
  });
});

test.describe("sent to the gate, which asks the edge the e2e run lacks (docs/TODO.md T-31)", () => {
  test.use({ allowedConsoleErrors: /status of 502/ });

  test("a Supervisor cannot open the screen", async ({ page }) => {
    await signIn(page, SUPERVISOR, "/petugas");
    await page.goto(PATH);
    await expect(page).not.toHaveURL(new RegExp(`${PATH}$`));
  });
});
