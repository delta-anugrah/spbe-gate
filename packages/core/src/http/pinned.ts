// managed by project-template: change it upstream
import type { LookupFunction } from "node:net";
import { isIPv4 } from "node:net";
import { Agent, type Dispatcher } from "undici";
import { defaultResolve, isBlockedAddress, reject, type Resolve } from "./ssrf.js";

const IPV4 = 4;
const IPV6 = 6;

type Vetted = { address: string; family: number };

async function vetted(host: string, resolve: Resolve): Promise<Vetted[]> {
  const addresses = await resolve(host);
  if (addresses.length === 0 || addresses.some(isBlockedAddress)) reject();
  return addresses.map((address) => ({ address, family: isIPv4(address) ? IPV4 : IPV6 }));
}

/** A socket lookup that connects only to addresses that pass the SSRF block list (SEC-7). */
export function createPinnedLookup(resolve: Resolve = defaultResolve): LookupFunction {
  return (host, options, callback) => {
    vetted(host, resolve).then(
      (addresses) => {
        if (options.all) return callback(null, addresses);
        const [first] = addresses as [Vetted];
        callback(null, first.address, first.family);
      },
      (error: Error) => callback(error, ""),
    );
  };
}

/** An undici dispatcher whose connections are pinned to vetted addresses, so DNS rebinding fails. */
export function createPinnedDispatcher(resolve?: Resolve): Dispatcher {
  return new Agent({ connect: { lookup: createPinnedLookup(resolve) } });
}
