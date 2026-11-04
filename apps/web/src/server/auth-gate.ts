import "server-only";

import { type NextRequest, NextResponse } from "next/server";

import type { StaffRole } from "../lib/api";
import { GATE_KEEPER_HOME } from "../lib/pages";
import { allowed, isPublic } from "./access";
import { db } from "./db";
import { HTTP } from "./http";
import { type Session, SESSION_COOKIE, verify } from "./session";
import { findStaff } from "./staff";

const refuse = (status: number, reason: string) =>
  NextResponse.json({ detail: { reason } }, { status });

/** The session's role; the API asks the DB as well, so a staff switched off or given another role counts at once. */
async function roleOf(session: Session | null, api: boolean): Promise<StaffRole | null> {
  if (session === null) return null;
  if (!api) return session.role;
  return (await findStaff(db(), session.sid))?.role ?? null;
}

/** Who makes the request, after the role check (SEC-2): the staff id, null on a public path, or the answer that stops it. */
export async function authorize(request: NextRequest): Promise<string | null | NextResponse> {
  const path = request.nextUrl.pathname.replace(/(.)\/$/, "$1");
  if (isPublic(path)) return null;
  const api = path.startsWith("/api/");
  const session = verify(request.cookies.get(SESSION_COOKIE)?.value);
  const role = await roleOf(session, api);
  if (session === null || role === null) {
    if (api) return refuse(HTTP.UNAUTHORIZED, "NOT_SIGNED_IN");
    return NextResponse.redirect(new URL(`/login?next=${encodeURIComponent(path)}`, request.url));
  }
  if (allowed(role, request.method, path)) return session.sid;
  if (api) return refuse(HTTP.FORBIDDEN, "NOT_ALLOWED");
  return NextResponse.redirect(new URL(GATE_KEEPER_HOME, request.url));
}
