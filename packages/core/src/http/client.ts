// managed by project-template: change it upstream
import type { Clock } from "../clock.js";
import { currentContext } from "../context.js";
import { AppError, isAppError } from "../errors/app-error.js";
import { type Breaker, type BreakerOptions, createBreaker } from "./breaker.js";
import type { Dispatcher } from "undici";
import { createPinnedDispatcher } from "./pinned.js";
import { type Hop, nextHop } from "./redirect.js";
import { assertPublicUrl, type Resolve } from "./ssrf.js";

export type HttpRequestInit = RequestInit & { idempotent?: boolean; userSupplied?: boolean };

export interface HttpClient {
  request(url: string, init?: HttpRequestInit): Promise<Response>;
}

export type HttpClientOptions = {
  timeoutMs: number;
  retries: number;
  breaker?: BreakerOptions;
  clock: Clock;
  fetchImpl?: typeof fetch;
  sleep?: (ms: number) => Promise<void>;
  random?: () => number;
  resolve?: Resolve;
  /** Dispatcher for user-supplied urls; defaults to one pinned to SSRF-vetted addresses. */
  dispatcher?: Dispatcher;
};

const BASE_DELAY_MS = 100;
const MAX_DELAY_MS = 5000;
const BACKOFF_FACTOR = 2;
const STATUS_REQUEST_TIMEOUT = 408;
const STATUS_TOO_MANY_REQUESTS = 429;
const SERVER_ERROR_MIN = 500;
const MAX_REDIRECTS = 5;
const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);
const NO_BREAKER: Breaker = { allow: () => true, success: () => {}, failure: () => {} };

const realSleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

type Attempt = { response: Response } | { error: unknown };

function isIdempotent(init: HttpRequestInit): boolean {
  return init.idempotent ?? SAFE_METHODS.has((init.method ?? "GET").toUpperCase());
}

function withRequestId(headers: HeadersInit | undefined): Headers {
  const result = new Headers(headers);
  const requestId = currentContext()?.requestId;
  if (requestId) result.set("x-request-id", requestId);
  return result;
}

function backoff(attempt: number, random: () => number): number {
  return random() * Math.min(MAX_DELAY_MS, BASE_DELAY_MS * BACKOFF_FACTOR ** attempt);
}

function isRetryable(result: Attempt): boolean {
  if ("error" in result) return true;
  const { status } = result.response;
  return (
    status === STATUS_REQUEST_TIMEOUT ||
    status === STATUS_TOO_MANY_REQUESTS ||
    status >= SERVER_ERROR_MIN
  );
}

function blockedCause(error: unknown): AppError | undefined {
  for (let cause = error; cause instanceof Error; cause = cause.cause) {
    if (isAppError(cause)) return cause;
  }
  return undefined;
}

function settle(result: Attempt): Response {
  if ("error" in result) {
    throw new AppError("UNAVAILABLE", "the upstream service did not answer", {
      cause: result.error,
    });
  }
  return result.response;
}

type Send = (url: string, init: RequestInit, retries: number) => Promise<Response>;

function createSender(options: HttpClientOptions, breaker: Breaker): Send {
  const fetchImpl = options.fetchImpl ?? fetch;
  const sleep = options.sleep ?? realSleep;
  const random = options.random ?? Math.random;

  async function attempt(url: string, init: RequestInit): Promise<Attempt> {
    if (!breaker.allow()) throw new AppError("UNAVAILABLE", "the upstream circuit is open");
    const timeout = AbortSignal.timeout(options.timeoutMs);
    const signal = init.signal ? AbortSignal.any([init.signal, timeout]) : timeout;
    try {
      const response = await fetchImpl(url, { ...init, signal });
      if (response.status >= SERVER_ERROR_MIN) breaker.failure();
      else breaker.success();
      return { response };
    } catch (error) {
      const blocked = blockedCause(error);
      if (blocked) throw blocked;
      if (init.signal?.aborted) throw error;
      breaker.failure();
      return { error };
    }
  }

  async function send(url: string, init: RequestInit, retries: number): Promise<Response> {
    for (let tries = 0; ; tries += 1) {
      const result = await attempt(url, init);
      if (!isRetryable(result) || tries >= retries) return settle(result);
      if ("response" in result) await result.response.body?.cancel();
      await sleep(backoff(tries, random));
    }
  }

  return send;
}

/** One client per upstream; user-supplied urls skip its breaker so attacker hosts cannot open it (SEC-7). */
export function createHttpClient(options: HttpClientOptions): HttpClient {
  const breaker = options.breaker ? createBreaker(options.breaker, options.clock) : NO_BREAKER;
  const send = createSender(options, breaker);
  const sendUserSupplied = createSender(options, NO_BREAKER);

  let pinned: Dispatcher | undefined;
  async function followUserSupplied(first: Hop, retries: number): Promise<Response> {
    pinned ??= options.dispatcher ?? createPinnedDispatcher(options.resolve);
    let hop = first;
    for (let redirects = 0; ; redirects += 1) {
      await assertPublicUrl(hop.url, options.resolve);
      const init = { ...hop.init, redirect: "manual", dispatcher: pinned } as RequestInit;
      const response = await sendUserSupplied(hop.url, init, retries);
      const next = nextHop(response, hop);
      if (!next) return response;
      await response.body?.cancel();
      if (redirects >= MAX_REDIRECTS) {
        throw new AppError("VALIDATION", "the url redirected too many times");
      }
      hop = next;
    }
  }

  return {
    async request(url, { idempotent, userSupplied, ...rest } = {}) {
      const init = { ...rest, headers: withRequestId(rest.headers) };
      const retries = isIdempotent({ ...init, idempotent }) ? options.retries : 0;
      if (userSupplied) return followUserSupplied({ url, init }, retries);
      return send(url, init, retries);
    },
  };
}
