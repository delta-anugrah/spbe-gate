import { expect, test } from "./fixtures.ts";
import { TEXT } from "./i18n.ts";

const NOT_FOUND = 404;
const UNPROCESSABLE = 422;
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

// The PC SPBE serves the tablet over HTTPS (apps/web/tools/tls-proxy.ts): 500 on every call from v0.1.43 to v0.1.46.
for (const proto of ["http", "https"]) {
  test(`the public api address answers behind ${proto}`, async ({ request }) => {
    const answer = await request.post("/api/v1/auth/login", {
      data: {},
      headers: { "x-forwarded-proto": proto },
    });
    expect(answer.status()).toBe(UNPROCESSABLE); // the route's own answer: no PIN in the body
  });
}

// A prefetch header skips the sign-in check on pages, so no other spelling of /api may reach an API route.
for (const path of [
  "/API/v1",
  "/api/V1",
  "/Api/V1",
  "/%61pi/v1",
  "/api/%761",
  "//api/v1",
  "/API",
]) {
  test(`${path} does not reach an api route`, async ({ request, baseURL }) => {
    const answer = await request.post(`${baseURL ?? ""}${path}/auth/login`, {
      data: {},
      headers: { "x-forwarded-proto": "https", purpose: "prefetch" },
      maxRedirects: 0,
    });
    expect(answer.status()).not.toBe(UNPROCESSABLE);
  });
}
