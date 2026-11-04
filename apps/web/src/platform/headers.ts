// managed by project-template: change it upstream
import "server-only";

const HSTS_MAX_AGE_SECONDS = 63_072_000;

export interface SecurityHeaderOptions {
  /** Next dev needs eval for React stack traces and injects inline styles. */
  development?: boolean;
  /** The api's public URL; its origin is added to connect-src so the browser may call it. */
  apiUrl?: string;
}

function apiOrigin(apiUrl: string): string {
  const url = new URL(apiUrl);
  if (url.protocol !== "http:" && url.protocol !== "https:") {
    throw new Error("the api URL must start with http:// or https://");
  }
  return url.origin;
}

function contentSecurityPolicy(nonce: string, options: SecurityHeaderOptions): string {
  const { development = false, apiUrl } = options;
  const scripts = ["'self'", `'nonce-${nonce}'`, "'strict-dynamic'"];
  if (development) scripts.push("'unsafe-eval'");
  const connect = ["'self'"];
  if (apiUrl) connect.push(apiOrigin(apiUrl));
  const styles = development ? "'self' 'unsafe-inline'" : `'self' 'nonce-${nonce}'`;
  return [
    "default-src 'self'",
    `script-src ${scripts.join(" ")}`,
    `style-src ${styles}`,
    "img-src 'self' blob: data:",
    "font-src 'self'",
    `connect-src ${connect.join(" ")}`,
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join("; ");
}

/** The CSP (nonce-based, no unsafe-inline scripts) and the standard security headers for one response. */
export function securityHeaders(
  nonce: string,
  options: SecurityHeaderOptions = {},
): Record<string, string> {
  return {
    "Content-Security-Policy": contentSecurityPolicy(nonce, options),
    "Strict-Transport-Security": `max-age=${HSTS_MAX_AGE_SECONDS}; includeSubDomains`,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Opener-Policy": "same-origin",
  };
}
