// managed by project-template: change it upstream

/** Next's digest of a server error, the only detail an error page may show (spec 6.1). */
export function errorDigest(error: unknown): string | undefined {
  if (typeof error !== "object" || error === null || !("digest" in error)) return undefined;
  return typeof error.digest === "string" ? error.digest : undefined;
}
