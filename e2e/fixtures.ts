// managed by project-template: change it upstream
import { test as base, expect } from "@playwright/test";

export interface E2EOptions {
  /** The console errors a test expects, such as the error an error page caught; any other one fails the test. */
  allowedConsoleErrors: RegExp | undefined;
  /** The api's base URL with the api; the page may call it besides the app itself. */
  apiURL: string | undefined;
  /** The same build served without APP_ENV=test, where test-only routes must stay closed. */
  outsideTestURL: string;
  /** The test web server's log file, where frontend reports land as JSON lines. */
  webLog: string;
}

const CANCELLED = "net::ERR_ABORTED";
const PREFETCH_HEADER = "next-router-prefetch";

function originOf(url: string | undefined): string | undefined {
  return url ? new URL(url).origin : undefined;
}

/** The page guard: blocks requests to any other origin, and fails the test on console errors and failed requests. */
export const test = base.extend<E2EOptions>({
  allowedConsoleErrors: [undefined, { option: true }],
  apiURL: [undefined, { option: true }],
  outsideTestURL: ["", { option: true }],
  webLog: ["", { option: true }],
  page: async ({ page, baseURL, apiURL, allowedConsoleErrors }, use) => {
    const allowed = new Set([originOf(baseURL), originOf(apiURL)]);
    const problems: string[] = [];
    await page.route("**/*", (route) =>
      allowed.has(new URL(route.request().url()).origin)
        ? route.continue()
        : route.abort("blockedbyclient"),
    );
    page.on("console", (message) => {
      const text = message.text();
      if (message.type() !== "error") return;
      if (!allowedConsoleErrors?.test(text)) problems.push(`console error: ${text}`);
    });
    page.on("pageerror", (error) => problems.push(`uncaught error: ${error.message}`));
    page.on("requestfailed", (request) => {
      const reason = request.failure()?.errorText ?? "";
      // Next's router cancelled its own prefetch when the page moved on; a blocked request has its own reason.
      if (reason === CANCELLED && request.headers()[PREFETCH_HEADER] !== undefined) return;
      problems.push(`failed request: ${request.url()} (${reason})`);
    });
    await use(page);
    expect(problems, "the page guard found problems").toEqual([]);
  },
});

export { expect };
