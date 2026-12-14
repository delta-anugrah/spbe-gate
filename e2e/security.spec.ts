import { expect, test } from "./fixtures.ts";
import { TEXT } from "./i18n.ts";

const NOT_FOUND = 404;
const NONCE = /'nonce-([^']+)'/;

test("security headers and csp are set", async ({ page }) => {
  const response = await page.goto("/login");
  const headers = response?.headers() ?? {};
  const csp = headers["content-security-policy"] ?? "";
  expect(csp).toMatch(/script-src 'self' 'nonce-[^']+' 'strict-dynamic'/);
  expect(csp).not.toContain("unsafe-inline");
  expect(csp).not.toContain("unsafe-eval");
  for (const directive of ["object-src 'none'", "base-uri 'self'", "frame-ancestors 'none'"]) {
    expect(csp).toContain(directive);
  }
  expect(headers).toMatchObject({
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "strict-origin-when-cross-origin",
    "cross-origin-opener-policy": "same-origin",
  });
  expect(headers["strict-transport-security"]).toContain("max-age=");
  expect(headers["permissions-policy"]).toContain("camera=(self)");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(TEXT.meta.title);
  // Next must put this response's nonce on every script, or the browser blocks them (the page guard sees that too).
  const nonce = NONCE.exec(csp)?.[1];
  const nonces = await page
    .locator("script")
    .evaluateAll((scripts) => scripts.map((script) => (script as HTMLScriptElement).nonce));
  expect(nonces.length).toBeGreaterThan(0);
  expect(new Set(nonces)).toEqual(new Set([nonce]));
  const again = await page.request.get("/login");
  expect(NONCE.exec(again.headers()["content-security-policy"] ?? "")?.[1]).not.toBe(nonce);
});

test("source maps are not served", async ({ page, request }) => {
  const scripts: string[] = [];
  page.on("response", (response) => {
    if (response.request().resourceType() === "script") scripts.push(response.url());
  });
  await page.goto("/login");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(TEXT.meta.title);
  expect(scripts.length).toBeGreaterThan(0);
  for (const script of scripts) {
    const map = await request.get(`${script}.map`);
    expect(map.status(), `${script}.map`).toBe(NOT_FOUND);
  }
});
