import { expect, test } from "./fixtures.ts";
import { TEXT } from "./i18n.ts";
import { type Account, signIn } from "./session.ts";

test("the status row lights the plate cameras and RFID readers and names the ones down", async ({
  page,
  request,
}) => {
  const made = await request.post("/test-only/developer", { data: { clearRole: "STATUS_UJI" } });
  expect(made.ok()).toBe(true);
  await signIn(page, (await made.json()) as Account, "/akun"); // a page that asks the edge nothing else
  await page.route("**/api/v1/health", (route) =>
    route.fulfill({
      json: {
        status: "degraded",
        db: true,
        cameras: {},
        anpr: { "ANPR-001": true },
        rfid: { "RFID-001": true, "RFID-002": false },
        outbox: { pending: 12, oldest_age_s: 301 }, // past 5 minutes: the cloud is behind
      },
    }),
  );
  await page.reload();

  const row = page.locator(".statuses");
  const plate = row.locator(".status", { hasText: TEXT.shell.plateCamera });
  const rfid = row.locator(".status", { hasText: TEXT.shell.rfidReader });
  const cloud = row.locator(".status", { hasText: TEXT.shell.cloud });
  await expect(plate).toHaveClass(/\bok\b/);
  await expect(rfid).toHaveClass(/\bdown\b/);
  await expect(rfid).toContainText(TEXT.shell.downWhich.replace("{codes}", "RFID-002"));
  await expect(rfid).not.toContainText("RFID-001");
  await expect(cloud).toHaveClass(/\bdown\b/);
  await expect(cloud).toContainText(TEXT.shell.unsent.replace("{count}", "12"));
  // the header keeps only one red dot, named for screen readers
  await expect(page.getByRole("img", { name: TEXT.shell.someDown })).toBeVisible();
  await expect(row.getByText(TEXT.shell.allUp)).toHaveCount(0);

  // all up: one line, which lists them when pressed
  await page.route("**/api/v1/health", (route) =>
    route.fulfill({
      json: {
        status: "ok",
        db: true,
        cameras: {},
        anpr: { "ANPR-001": true },
        rfid: { "RFID-001": true },
        outbox: { pending: 0, oldest_age_s: null },
      },
    }),
  );
  await page.reload();
  const all = row.locator("button", { hasText: TEXT.shell.allUp });
  await expect(all).toHaveAttribute("aria-expanded", "false");
  await expect(plate).toHaveCount(0);
  await all.dispatchEvent("click"); // on a tablet or phone it sits in the closed drawer
  await expect(plate).toHaveClass(/\bok\b/);
});
