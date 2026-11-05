// managed by project-template: change it upstream
import type { LookupAddress } from "node:dns";
import { describe, expect, it } from "vitest";
import type { Clock } from "../clock.js";
import { isAppError } from "../errors/app-error.js";
import { createHttpClient } from "./client.js";
import { createPinnedLookup } from "./pinned.js";
import { assertPublicUrl } from "./ssrf.js";

function manualClock(start = 0): Clock {
  return { now: () => new Date(start) };
}

async function rejection(promise: Promise<unknown>): Promise<unknown> {
  try {
    await promise;
  } catch (error) {
    return error;
  }
  throw new Error("expected a rejection");
}

describe("pinned connections", () => {
  function lookup(addresses: string[], all: boolean) {
    const pinned = createPinnedLookup(() => Promise.resolve(addresses));
    return new Promise<unknown>((resolve, reject) => {
      pinned("example.com", { all }, (error, address: string | LookupAddress[]) =>
        error ? reject(error) : resolve(address),
      );
    });
  }

  it("refuses to connect to a blocked address", async () => {
    const error = await rejection(lookup(["10.0.0.1"], false));
    expect(isAppError(error) && error.code).toBe("VALIDATION");
    await expect(lookup(["93.184.216.34", "127.0.0.1"], true)).rejects.toThrow();
  });

  it("refuses every IPv6 range that embeds an IPv4", async () => {
    for (const address of [
      "::a9fe:a9fe",
      "::ffff:0:a9fe:a9fe",
      "64:ff9b::a9fe:a9fe",
      "64:ff9b:1::a00:1",
      "2001:0:4136:e378:8000:63bf:3fff:fdd2",
      "2002:a9fe:a9fe::1",
    ]) {
      const error = await rejection(lookup([address], false));
      expect(isAppError(error) && error.code, address).toBe("VALIDATION");
    }
  });

  it("connects only to the vetted address", async () => {
    expect(await lookup(["93.184.216.34"], false)).toBe("93.184.216.34");
    expect(await lookup(["93.184.216.34", "2606:2800::1"], true)).toEqual([
      { address: "93.184.216.34", family: 4 },
      { address: "2606:2800::1", family: 6 },
    ]);
  });

  it("a host that rebinds to loopback after the check is refused at connect", async () => {
    const answers = [["93.184.216.34"], ["127.0.0.1"]];
    const resolve = () => Promise.resolve(answers.shift() ?? ["127.0.0.1"]);
    const http = createHttpClient({ timeoutMs: 1000, retries: 0, clock: manualClock(), resolve });
    const error = await rejection(http.request("http://rebind.example/", { userSupplied: true }));
    expect(isAppError(error) && error.code).toBe("VALIDATION");
  });
});

describe("assertPublicUrl", () => {
  const publicDns = () => Promise.resolve(["93.184.216.34"]);

  it("blocks 169.254.169.254 and 10.0.0.1 and file urls", async () => {
    for (const url of [
      "http://169.254.169.254/latest/meta-data",
      "http://10.0.0.1/",
      "file:///etc/passwd",
    ]) {
      const error = await rejection(assertPublicUrl(url, publicDns));
      expect(isAppError(error) && error.code).toBe("VALIDATION");
    }
  });

  it("blocks loopback, private and link-local addresses in every spelling", async () => {
    const localhost = await rejection(
      assertPublicUrl("http://localhost/", () => Promise.resolve(["127.0.0.1"])),
    );
    expect(isAppError(localhost) && localhost.code).toBe("VALIDATION");
    for (const url of [
      "http://127.0.0.1/",
      "http://0x7f.1/",
      "http://192.168.1.1/",
      "http://192.0.2.1/",
      "http://198.51.100.1/",
      "http://203.0.113.1/",
      "http://172.16.0.1/",
      "http://[::1]/",
      "http://[fe80::1]/",
      "http://[fd00:ec2::254]/",
      "http://[::ffff:10.0.0.1]/",
      "http://[::ffff:a9fe:a9fe]/",
      "http://[64:ff9b:1::a00:1]/",
      "http://[100::1]/",
      "http://[2002:a9fe:a9fe::1]/",
      "http://[::a9fe:a9fe]/",
      "http://[::ffff:0:a9fe:a9fe]/",
      "http://[64:ff9b::a9fe:a9fe]/",
      "http://[2001:0:4136:e378:8000:63bf:3fff:fdd2]/",
      "ftp://example.com/",
      "not a url",
    ]) {
      const error = await rejection(assertPublicUrl(url, publicDns));
      expect(isAppError(error) && error.code, url).toBe("VALIDATION");
    }
  });

  it("blocks a hostname that resolves to a private address", async () => {
    const resolve = () => Promise.resolve(["93.184.216.34", "10.1.2.3"]);
    await expect(assertPublicUrl("https://internal.example.com/", resolve)).rejects.toThrow();
  });

  it("allows a public address", async () => {
    await expect(assertPublicUrl("https://example.com/x", publicDns)).resolves.toBeUndefined();
    await expect(assertPublicUrl("https://93.184.216.34/", publicDns)).resolves.toBeUndefined();
    await expect(
      assertPublicUrl("https://[2606:2800:220:1::]/", publicDns),
    ).resolves.toBeUndefined();
  });
});
