// managed by project-template: change it upstream
import type { Dispatcher } from "undici";
import { describe, expect, it } from "vitest";
import type { Clock } from "../clock.js";
import { runWithContext } from "../context.js";
import { isAppError } from "../errors/app-error.js";
import { createHttpClient, type HttpClientOptions } from "./client.js";

type Call = { url: string; init: RequestInit };

function manualClock(start = 0): Clock & { advance(ms: number): void } {
  let ms = start;
  return { now: () => new Date(ms), advance: (step) => void (ms += step) };
}

function fakeFetch(statuses: number[]) {
  const calls: Call[] = [];
  const fetchImpl = (url: string, init: RequestInit = {}) => {
    calls.push({ url, init });
    const status = statuses[Math.min(calls.length, statuses.length) - 1] ?? 200;
    return Promise.resolve(new Response(null, { status }));
  };
  return { calls, fetchImpl: fetchImpl as unknown as typeof fetch };
}

function redirectingFetch(locations: string[]) {
  const calls: Call[] = [];
  const fetchImpl = (url: string, init: RequestInit = {}) => {
    calls.push({ url, init });
    const location = locations[calls.length - 1];
    const response = location
      ? new Response(null, { status: 302, headers: { location } })
      : new Response("ok", { status: 200 });
    return Promise.resolve(response);
  };
  return { calls, fetchImpl: fetchImpl as unknown as typeof fetch };
}

const publicResolve = () => Promise.resolve(["93.184.216.34"]);
const fakeDispatcher = {} as Dispatcher;

function client(overrides: Partial<HttpClientOptions> & Pick<HttpClientOptions, "fetchImpl">) {
  const delays: number[] = [];
  const http = createHttpClient({
    timeoutMs: 1000,
    retries: 2,
    clock: manualClock(),
    sleep: (ms) => {
      delays.push(ms);
      return Promise.resolve();
    },
    random: () => 0.5,
    ...overrides,
  });
  return { http, delays };
}

async function rejection(promise: Promise<unknown>): Promise<unknown> {
  try {
    await promise;
  } catch (error) {
    return error;
  }
  throw new Error("expected a rejection");
}

describe("createHttpClient", () => {
  it("times out", async () => {
    const hanging = ((_url: string, init: RequestInit) =>
      new Promise((_resolve, reject) => {
        init.signal?.addEventListener("abort", () => reject(new Error("aborted")));
      })) as unknown as typeof fetch;
    const { http } = client({ fetchImpl: hanging, timeoutMs: 10, retries: 0 });
    const error = await rejection(http.request("https://example.com/slow"));
    expect(isAppError(error) && error.code).toBe("UNAVAILABLE");
  });

  it("retries GET with jitter but never POST", async () => {
    const get = fakeFetch([503, 503, 200]);
    const { http, delays } = client({ fetchImpl: get.fetchImpl });
    const res = await http.request("https://example.com/a");
    expect(res.status).toBe(200);
    expect(get.calls).toHaveLength(3);
    expect(delays).toEqual([50, 100]);

    const post = fakeFetch([503, 200]);
    const { http: poster } = client({ fetchImpl: post.fetchImpl });
    const posted = await poster.request("https://example.com/a", { method: "POST" });
    expect(posted.status).toBe(503);
    expect(post.calls).toHaveLength(1);
  });

  it("retries a POST marked idempotent and stops after the retry budget", async () => {
    const post = fakeFetch([503]);
    const { http } = client({ fetchImpl: post.fetchImpl });
    const res = await http.request("https://example.com/a", { method: "POST", idempotent: true });
    expect(res.status).toBe(503);
    expect(post.calls).toHaveLength(3);
  });

  it("does not retry a 4xx", async () => {
    const get = fakeFetch([404]);
    const { http } = client({ fetchImpl: get.fetchImpl });
    expect((await http.request("https://example.com/a")).status).toBe(404);
    expect(get.calls).toHaveLength(1);
  });

  it("breaker opens after N failures and half-opens after reset", async () => {
    const clock = manualClock();
    const upstream = fakeFetch([500, 500, 200]);
    const { http } = client({
      fetchImpl: upstream.fetchImpl,
      retries: 0,
      clock,
      breaker: { failures: 2, resetMs: 5000 },
    });
    await http.request("https://example.com/a");
    await http.request("https://example.com/a");
    const open = await rejection(http.request("https://example.com/a"));
    expect(isAppError(open) && open.code).toBe("UNAVAILABLE");
    expect(upstream.calls).toHaveLength(2);

    clock.advance(5000);
    expect((await http.request("https://example.com/a")).status).toBe(200);
    expect((await http.request("https://example.com/a")).status).toBe(200);
    expect(upstream.calls).toHaveLength(4);
  });

  it("a failed half-open trial opens the breaker again", async () => {
    const clock = manualClock();
    const upstream = fakeFetch([500]);
    const { http } = client({
      fetchImpl: upstream.fetchImpl,
      retries: 0,
      clock,
      breaker: { failures: 1, resetMs: 1000 },
    });
    await http.request("https://example.com/a");
    clock.advance(1000);
    await http.request("https://example.com/a");
    const open = await rejection(http.request("https://example.com/a"));
    expect(isAppError(open) && open.code).toBe("UNAVAILABLE");
    expect(upstream.calls).toHaveLength(2);
  });

  it("a trial aborted by the caller does not keep the breaker shut", async () => {
    const clock = manualClock();
    const upstream = fakeFetch([500, 200]);
    let abortNext = false;
    const fetchImpl = ((url: string, init: RequestInit) =>
      abortNext
        ? Promise.reject(new Error("aborted by caller"))
        : upstream.fetchImpl(url, init)) as unknown as typeof fetch;
    const { http } = client({
      fetchImpl,
      retries: 0,
      clock,
      breaker: { failures: 1, resetMs: 1000 },
    });
    await http.request("https://example.com/a");
    clock.advance(1000);
    abortNext = true;
    const controller = new AbortController();
    controller.abort();
    await rejection(http.request("https://example.com/a", { signal: controller.signal }));
    abortNext = false;
    clock.advance(1000);
    expect((await http.request("https://example.com/a")).status).toBe(200);
  });

  it("user-supplied failures leave the breaker closed", async () => {
    const upstream = fakeFetch([500, 500, 500, 200]);
    const { http } = client({
      fetchImpl: upstream.fetchImpl,
      retries: 0,
      breaker: { failures: 2, resetMs: 5000 },
      resolve: publicResolve,
      dispatcher: fakeDispatcher,
    });
    for (let i = 0; i < 3; i += 1) {
      const res = await http.request("https://attacker.example/", { userSupplied: true });
      expect(res.status).toBe(500);
    }
    expect((await http.request("https://api.example.com/")).status).toBe(200);
  });

  it("propagates request id", async () => {
    const upstream = fakeFetch([200]);
    const { http } = client({ fetchImpl: upstream.fetchImpl });
    await runWithContext({ requestId: "req-123" }, () => http.request("https://example.com/a"));
    expect(new Headers(upstream.calls[0]?.init.headers).get("x-request-id")).toBe("req-123");
  });

  it("checks user-supplied urls before fetching", async () => {
    const upstream = fakeFetch([200]);
    const { http } = client({ fetchImpl: upstream.fetchImpl });
    const error = await rejection(
      http.request("http://169.254.169.254/latest/meta-data", { userSupplied: true }),
    );
    expect(isAppError(error) && error.code).toBe("VALIDATION");
    expect(upstream.calls).toHaveLength(0);
  });
});

describe("user-supplied redirects", () => {
  function userClient(fetchImpl: typeof fetch) {
    return client({ fetchImpl, resolve: publicResolve, dispatcher: fakeDispatcher }).http;
  }

  it("blocks a redirect to the metadata address", async () => {
    const upstream = redirectingFetch(["http://169.254.169.254/latest/meta-data"]);
    const http = userClient(upstream.fetchImpl);
    const error = await rejection(http.request("https://example.com/a", { userSupplied: true }));
    expect(isAppError(error) && error.code).toBe("VALIDATION");
    expect(upstream.calls).toHaveLength(1);
  });

  it("follows a public to public redirect", async () => {
    const upstream = redirectingFetch(["/b", "https://example.org/c"]);
    const http = userClient(upstream.fetchImpl);
    const res = await http.request("https://example.com/a", { userSupplied: true });
    expect(res.status).toBe(200);
    expect(upstream.calls.map((call) => call.url)).toEqual([
      "https://example.com/a",
      "https://example.com/b",
      "https://example.org/c",
    ]);
  });

  it("fails after 5 redirects", async () => {
    const hops = ["/1", "/2", "/3", "/4", "/5", "/6"];
    const ok = redirectingFetch(hops.slice(0, 5));
    expect(
      (await userClient(ok.fetchImpl).request("https://example.com/", { userSupplied: true }))
        .status,
    ).toBe(200);
    const tooMany = redirectingFetch(hops);
    const error = await rejection(
      userClient(tooMany.fetchImpl).request("https://example.com/", { userSupplied: true }),
    );
    expect(isAppError(error) && error.code).toBe("VALIDATION");
    expect(tooMany.calls).toHaveLength(6);
  });

  it("forces manual redirects and the pinned dispatcher", async () => {
    const upstream = redirectingFetch([]);
    const http = userClient(upstream.fetchImpl);
    await http.request("https://example.com/a", { userSupplied: true, redirect: "follow" });
    const init = upstream.calls[0]?.init as RequestInit & { dispatcher?: unknown };
    expect(init.redirect).toBe("manual");
    expect(init.dispatcher).toBe(fakeDispatcher);
  });

  it("drops credentials on a cross-origin redirect", async () => {
    const upstream = redirectingFetch(["https://example.org/b"]);
    const http = userClient(upstream.fetchImpl);
    const headers = { authorization: "Bearer t", accept: "text/plain" };
    await http.request("https://example.com/a", { userSupplied: true, headers });
    const second = new Headers(upstream.calls[1]?.init.headers);
    expect(second.get("authorization")).toBeNull();
    expect(second.get("accept")).toBe("text/plain");
  });

  it("leaves redirects to fetch for internal calls", async () => {
    const upstream = redirectingFetch([]);
    await userClient(upstream.fetchImpl).request("https://example.com/a");
    expect(upstream.calls[0]?.init.redirect).toBeUndefined();
  });
});
