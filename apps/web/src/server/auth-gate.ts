import "server-only";

import { type NextRequest, NextResponse } from "next/server";

import { allowed, firstPage, heldGrants, isPublic, START, startPage } from "./access";
import { db } from "./db";
import { decodedPath, unversioned } from "./edge-path";
import { HTTP } from "./http";
import { disabledFeatures } from "./page-settings";
import { actionsOf, grantsOf } from "./permissions";
import { type Session, SESSION_COOKIE, verify } from "./session";
import { findStaff } from "./staff";

const refuse = (status: number, reason: string) =>
  NextResponse.json({ detail: { reason } }, { status });

/** The session's role; the API asks the DB as well, so a staff switched off or given another role counts at once. */
async function roleOf(session: Session | null, api: boolean): Promise<string | null> {
  if (session === null) return null;
  if (!api) return session.role;
  return (await findStaff(db(), session.sid))?.role ?? null;
}

/** The sign-in, then back to the page asked for; the home page and START are none, so the sign-in lands on the gate. */
function toLogin(path: string, request: NextRequest): NextResponse {
  const next = path === "/" || path === START ? "" : `?next=${encodeURIComponent(path)}`;
  return NextResponse.redirect(new URL(`/login${next}`, request.url));
}

/** The path decoded as the forwarder sends it, without a trailing slash; null when a segment would move it (x%2f..%2f..). */
function judgedPath(request: NextRequest): string | null {
  const decoded = decodedPath(unversioned(request.nextUrl.pathname));
  return decoded === null ? null : decoded.replace(/(.)\/$/, "$1");
}

const sessionOf = (request: NextRequest): Session | null =>
  verify(request.cookies.get(SESSION_COOKIE)?.value);

/** Who makes the request, after the role check (SEC-2): the staff id, null on a public path, or the answer that stops it. */
export async function authorize(request: NextRequest): Promise<string | null | NextResponse> {
  const path = judgedPath(request);
  if (path === null) return refuse(HTTP.NOT_FOUND, "NOT_FOUND");
  if (isPublic(path)) return null;
  const api = path.startsWith("/api/");
  const session = sessionOf(request);
  const role = await roleOf(session, api);
  if (session === null || role === null) {
    if (api) return refuse(HTTP.UNAUTHORIZED, "NOT_SIGNED_IN");
    return toLogin(path, request);
  }
  const grants = heldGrants(await grantsOf(db(), role), await disabledFeatures(db()));
  if (path === START) return NextResponse.redirect(new URL(startPage(role, grants), request.url));
  const actions = api ? await actionsOf(db(), role) : {}; // pages need no action
  if (allowed({ role, actions }, grants, request.method, path)) return session.sid;
  if (api) return refuse(HTTP.FORBIDDEN, "NOT_ALLOWED");
  return NextResponse.redirect(new URL(firstPage(role, grants), request.url));
}
