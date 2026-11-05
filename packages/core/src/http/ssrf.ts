// managed by project-template: change it upstream
import { lookup } from "node:dns/promises";
import { BlockList, isIP, isIPv4 } from "node:net";
import { AppError } from "../errors/app-error.js";

export type Resolve = (host: string) => Promise<string[]>;

const ALLOWED_PROTOCOLS = new Set(["http:", "https:"]);

const BLOCKED_IPV4 = [
  "0.0.0.0/8",
  "10.0.0.0/8",
  "100.64.0.0/10",
  "127.0.0.0/8",
  "169.254.0.0/16",
  "172.16.0.0/12",
  "192.0.0.0/24",
  "192.0.2.0/24",
  "192.168.0.0/16",
  "198.18.0.0/15",
  "198.51.100.0/24",
  "203.0.113.0/24",
  "224.0.0.0/3",
];

// IPv4-mapped IPv6 is checked against the IPv4 subnets; other IPv4-embedding prefixes are blocked wholesale.
const BLOCKED_IPV6 = [
  "::/96",
  "::ffff:0:0:0/96",
  "64:ff9b::/96",
  "64:ff9b:1::/48",
  "100::/64",
  "2001::/32",
  "2002::/16",
  "fc00::/7",
  "fe80::/10",
  "ff00::/8",
];

function buildBlockList(): BlockList {
  const list = new BlockList();
  const add = (cidr: string, family: "ipv4" | "ipv6") => {
    const [network = "", prefix = ""] = cidr.split("/");
    list.addSubnet(network, Number(prefix), family);
  };
  BLOCKED_IPV4.forEach((cidr) => add(cidr, "ipv4"));
  BLOCKED_IPV6.forEach((cidr) => add(cidr, "ipv6"));
  return list;
}

const BLOCKED = buildBlockList();

export const defaultResolve: Resolve = async (host) =>
  (await lookup(host, { all: true, verbatim: true })).map((entry) => entry.address);

export function reject(): never {
  throw new AppError("VALIDATION", "the url must point to a public http or https address");
}

export function isBlockedAddress(address: string): boolean {
  if (isIP(address) === 0) return true;
  return BLOCKED.check(address, isIPv4(address) ? "ipv4" : "ipv6");
}

async function addressesOf(host: string, resolve: Resolve): Promise<string[]> {
  if (isIP(host) !== 0) return [host];
  try {
    return await resolve(host);
  } catch {
    return reject();
  }
}

function parse(url: string): URL {
  try {
    return new URL(url);
  } catch {
    return reject();
  }
}

/** Rejects non-http(s) urls and urls whose host is or resolves to a non-public address (SEC-7). */
export async function assertPublicUrl(url: string, resolve: Resolve = defaultResolve) {
  const parsed = parse(url);
  if (!ALLOWED_PROTOCOLS.has(parsed.protocol)) reject();
  const host = parsed.hostname.replace(/^\[(.*)\]$/, "$1");
  const addresses = await addressesOf(host, resolve);
  if (addresses.length === 0 || addresses.some(isBlockedAddress)) reject();
}
