import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures.ts";
import { TEXT } from "./i18n.ts";
import { type Account, hydrated, signIn } from "./session.ts";

const L = TEXT.learn;
const SAVE_DRIVER = L.steps.register.saveDriver.title;
const TABLET = { width: 533, height: 837 };
// a Tab A11 in Chrome, and what its keyboard takes from the bottom
const HELD = [
  { how: "upright", size: { width: 534, height: 790 }, taken: 360 },
  { how: "on its side", size: { width: 894, height: 430 }, taken: 285 },
];
const SLOW_MS = 1500;
const MOST_STEPS = 40; // more than any mission has
// a whole mission is played through; without motion the light and the page move at once
const MISSION_MS = 90_000;
test.use({ viewport: TABLET, contextOptions: { reducedMotion: "reduce" } });

/** The real gate as Belajar watches it: two lanes, empty until `busy`; every request that leaves the browser is kept. */
async function realGate(page: Page) {
  const gate = { busy: false, asked: [] as string[] };
  // answered at once: a clip still loading as the practice closes is cancelled, which the page guard calls a failure
  await page.route("**/suara/*.mp3", (route) =>
    route.fulfill({ contentType: "audio/mpeg", body: "" }),
  );
  await page.route(
    (url) => url.pathname.startsWith("/api/v1/lanes"),
    (route) => {
      const { pathname } = new URL(route.request().url());
      const lane = pathname.split("/")[4];
      if (!lane)
        return route.fulfill({
          json: [
            { id: "IN-1", direction: "IN" },
            { id: "OUT-1", direction: "OUT" },
          ],
        });
      return route.fulfill({ json: { lane, state: gate.busy ? "IDENTIFYING" : "IDLE" } });
    },
  );
  page.on("request", (r) => {
    const { pathname } = new URL(r.url());
    if (pathname.startsWith("/api/")) gate.asked.push(`${r.method()} ${pathname}`);
  });
  return gate;
}

/** The gate's address answers a blank page: its own screen has its own specs. */
async function blankGate(page: Page): Promise<void> {
  await page.route("**/mulai", (route) =>
    route.fulfill({ contentType: "text/html", body: "<h1>gate</h1>" }),
  );
}

const card = (page: Page) => page.locator('.tour-card[data-shown="true"]');

/** Presses what the light is on; a dropdown it opens gets its first real choice. */
async function pressLit(page: Page): Promise<void> {
  const box = await page.locator(".tour-ring").boundingBox();
  if (!box) throw new Error("nothing is lit");
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  const choices = page.getByRole("option");
  if ((await choices.count()) > 0) await choices.nth(1).click();
}

/** A save still on its way after its form has shut, as on a slow tablet: the step gets done only then. */
async function slowSave(page: Page): Promise<void> {
  await page.evaluate((ms) => {
    const saving = document.createElement("dialog");
    saving.append(document.createElement("form"));
    saving.setAttribute("open", "");
    saving.className = "saving";
    document.body.append(saving);
    setTimeout(() => saving.remove(), ms);
  }, SLOW_MS);
}

/** Does what the card says, step by step, until the mission's last card. */
async function play(
  page: Page,
  mission: string,
  typing: (page: Page) => Promise<void> = async () => {},
): Promise<void> {
  await page.goto(`/belajar/latihan?misi=${mission}`);
  const end = card(page).getByRole("heading", { name: L.end });
  for (let i = 0; i < MOST_STEPS; i++) {
    await expect(card(page)).toBeVisible();
    if (await end.isVisible()) return;
    const at = await card(page).locator(".tour-head").innerText();
    if (await card(page).getByRole("heading", { name: SAVE_DRIVER }).isVisible())
      await slowSave(page);
    const sample = card(page).getByRole("button", { name: L.sample });
    const moved = expect(page.locator(".tour-head", { hasText: at.split("\n").at(-1) }));
    if (await card(page).locator(".tour-ask").isVisible()) {
      // something to press: the page's own focus must not keep the on-screen keyboard over it
      await expect(page.locator("input:not([type=checkbox]):focus, textarea:focus")).toHaveCount(0);
      // a press while the gate is still busy with the one before does nothing: press again, as a person would
      await expect(async () => {
        if (await card(page).locator(".tour-ask").isVisible()) await pressLit(page);
        await moved.toHaveCount(0, { timeout: SLOW_MS * 2 });
      }).toPass();
    } else {
      if (await sample.isVisible()) {
        await typing(page);
        await sample.click();
      }
      await card(page).getByRole("button", { name: L.next, exact: true }).click();
      await moved.toHaveCount(0);
    }
  }
  throw new Error(`${mission} did not end`);
}

async function developer(page: Page, next: string): Promise<void> {
  const made = await page.request.post("/test-only/developer", { data: { clearRole: "BELAJAR" } });
  expect(made.ok()).toBe(true);
  await signIn(page, (await made.json()) as Account, next);
}

/** Daftar Baru follows the cloud's switch: on for this browser only. */
async function allPages(page: Page): Promise<void> {
  await page.route("**/api/v1/auth/me", async (route) => {
    const me = (await (await route.fetch()).json()) as { switches: object; disabled: string[] };
    const switches = { ...me.switches, tablet_register: true, doc_check: true };
    await route.fulfill({ json: { ...me, switches, disabled: [] } });
  });
}

for (const mission of ["tour", "in", "out", "held", "register"] as const) {
  test(`mission ${mission} plays to its end and asks nothing of the real gate`, async ({
    page,
  }) => {
    test.setTimeout(MISSION_MS);
    const gate = await realGate(page);
    await developer(page, "/belajar");
    await allPages(page);
    gate.asked.length = 0;
    await play(page, mission);
    if (mission === "register")
      await expect(page.getByRole("link", { name: TEXT.registerFlow.toGate })).toHaveAttribute(
        "href",
        "/mulai",
      );
    const allowed = /^GET \/api\/v1\/(lanes(\/[\w-]+)?|auth\/me|ping)$/; // ping: the WiFi's own check
    expect(gate.asked.filter((r) => !allowed.test(r))).toEqual([]);

    await card(page).getByRole("button", { name: L.toList }).click();
    await hydrated(page);
    const row = page
      .getByRole("listitem")
      .filter({ has: page.getByRole("heading", { name: L.missions[mission].title }) });
    await expect(row.getByText(L.finished)).toBeVisible();
  });
}

/** Chrome on a tablet: the keyboard takes from the visual viewport alone, which moves to the field; the page keeps its size. */
async function keyboard(page: Page, taken: number): Promise<void> {
  await page.addInitScript((px) => {
    const typing = () => document.activeElement?.matches("input[type=text]") === true;
    const height = () => innerHeight - (typing() ? px : 0);
    const offsetTop = () => {
      const box = document.activeElement?.getBoundingClientRect();
      if (!box || !typing()) return 0;
      return Math.min(px, Math.max(0, box.y + box.height / 2 - height() / 2));
    };
    const seen = { offsetLeft: 0, width: innerWidth };
    Object.defineProperties(seen, { height: { get: height }, offsetTop: { get: offsetTop } });
    Object.defineProperty(window, "visualViewport", { value: seen });
  }, taken);
}

/** Types in the lit field: with the keyboard up, the field and the card are both in sight, neither over the other. */
async function typeInSight(page: Page): Promise<void> {
  await pressLit(page);
  await expect(page.locator("input:focus")).toBeVisible();
  await expect(async () => {
    const [words, field, seen] = await Promise.all([
      card(page).boundingBox(),
      page.locator("input:focus").boundingBox(),
      page.evaluate(() => [visualViewport?.offsetTop ?? 0, visualViewport?.height ?? 0] as const),
    ]);
    if (!words || !field) throw new Error("no card or no field");
    const [top, height] = seen;
    for (const box of [words, field]) {
      expect(box.y).toBeGreaterThanOrEqual(top);
      expect(box.y + box.height).toBeLessThanOrEqual(top + height);
    }
    const apart = words.y >= field.y + field.height || words.y + words.height <= field.y;
    const beside = words.x >= field.x + field.width || words.x + words.width <= field.x;
    expect(apart || beside).toBe(true);
  }).toPass({ timeout: SLOW_MS * 2 });
}

for (const { how, size, taken } of HELD) {
  test(`the keyboard hides neither the field nor the card, the tablet ${how}`, async ({ page }) => {
    test.setTimeout(MISSION_MS);
    await page.setViewportSize(size);
    await realGate(page);
    await keyboard(page, taken);
    await developer(page, "/belajar");
    await allPages(page);
    let fields = 0;
    await play(page, "register", async (at) => {
      await typeInSight(at);
      fields += 1;
    });
    expect(fields).toBe(4); // company, plate, AMT, paper
  });
}

for (const mission of ["in", "held"] as const) {
  test(`mission ${mission} shows nothing of the lesson while its screen loads`, async ({
    page,
  }) => {
    await realGate(page);
    await developer(page, "/belajar");
    await page.addInitScript(() => {
      const seen: string[] = ((window as unknown as { early: string[] }).early = []);
      const look = () => {
        const shown = (s: string) =>
          document.querySelector(s)?.checkVisibility({ visibilityProperty: true }) === true;
        if (shown(".memuat"))
          for (const part of [".tour-shade", ".tour-ring", ".tour-card"])
            if (shown(part)) seen.push(part);
        requestAnimationFrame(look);
      };
      requestAnimationFrame(look);
    });
    await page.goto(`/belajar/latihan?misi=${mission}`);
    await expect(card(page)).toBeVisible();
    const early = await page.evaluate(() => (window as unknown as { early: string[] }).early);
    expect(early).toEqual([]);
  });
}

test("a real truck closes the practice and opens the gate", async ({ page }) => {
  const gate = await realGate(page);
  await blankGate(page);
  await developer(page, "/belajar");
  await page.goto("/belajar/latihan?misi=in");
  await expect(card(page)).toBeVisible();
  gate.busy = true;
  await expect(page.getByRole("heading", { name: L.truckCame })).toBeVisible();
  await expect(page).toHaveURL(/\/mulai$/);
});

test("a gate keeper's first sign-in on a tablet opens Belajar, the next one the gate", async ({
  page,
}) => {
  await realGate(page);
  await blankGate(page);
  await page.route("**/api/v1/health", (route) => route.fulfill({ json: { status: "ok" } }));
  const made = await page.request.post("/test-only/developer", { data: { clearRole: "BELAJAR" } });
  const who = (await made.json()) as Account;
  // the test account is a Developer, who is never sent to Belajar: the answer names a gate keeper
  await page.route("**/api/v1/auth/login", async (route) => {
    const answer = await route.fetch();
    await route.fulfill({
      response: answer,
      json: { ...((await answer.json()) as object), role: "GATE_KEEPER" },
    });
  });
  const enter = async (): Promise<void> => {
    await page.goto("/login");
    await page.getByLabel(TEXT.login.code).fill(who.code);
    await page.getByLabel(TEXT.login.pin, { exact: true }).fill(who.pin);
    await page.getByRole("button", { name: TEXT.login.signIn }).click();
  };
  await enter();
  await expect(page).toHaveURL(/\/belajar$/);
  await expect(page.getByRole("heading", { name: L.missions.tour.title })).toBeVisible();
  await page.context().clearCookies();
  await enter();
  await expect(page).toHaveURL(/\/mulai$/);
});
