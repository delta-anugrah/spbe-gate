import { fixedClock } from "@spbe-gate/core";
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";

import { sessionCookie, sign, verify } from "./session";

const SID = "0190f000-0000-7000-8000-000000000001";
const SIGNED_AT = fixedClock("2026-11-05T01:00:00Z");

beforeAll(() => vi.stubEnv("APP_ENV", "test")); // the signing key comes from the config
afterAll(() => vi.unstubAllEnvs());

describe("staff session", () => {
  it("holds the staff and the role for 8 hours", () => {
    const value = sign(SID, "GATE_KEEPER", SIGNED_AT);

    expect(verify(value, fixedClock("2026-11-05T08:59:59Z"))).toMatchObject({
      sid: SID,
      role: "GATE_KEEPER",
    });
    expect(verify(value, fixedClock("2026-11-05T09:00:00Z"))).toBeNull();
  });

  it("refuses a value it did not sign", () => {
    const [, signature] = sign(SID, "GATE_KEEPER", SIGNED_AT).split(".");
    const raised = { sid: SID, role: "SITE_SUPERVISOR", exp: Number.MAX_SAFE_INTEGER };
    const payload = Buffer.from(JSON.stringify(raised)).toString("base64url");

    expect(verify(`${payload}.${signature}`, SIGNED_AT)).toBeNull();
    expect(verify(undefined, SIGNED_AT)).toBeNull();
    expect(verify("not-a-session", SIGNED_AT)).toBeNull();
  });

  it("marks the cookie secure over HTTPS, also behind the PC SPBE's TLS proxy", () => {
    const behind = new Request("http://127.0.0.1:8010/api/auth/login", {
      headers: { "x-forwarded-proto": "https" },
    });

    expect(sessionCookie(new Request("http://10.0.0.5:8010/")).secure).toBe(false);
    expect(sessionCookie(new Request("https://10.0.0.5:8443/")).secure).toBe(true);
    expect(sessionCookie(behind).secure).toBe(true);
  });
});
