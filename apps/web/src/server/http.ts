import "server-only";

import { z } from "zod";

export const HTTP = {
  OK: 200,
  CREATED: 201,
  NO_CONTENT: 204,
  BAD_REQUEST: 400,
  UNAUTHORIZED: 401,
  FORBIDDEN: 403,
  NOT_FOUND: 404,
  CONFLICT: 409,
  UNPROCESSABLE: 422,
  TOO_MANY: 429,
  BAD_GATEWAY: 502,
  UNAVAILABLE: 503,
} as const;

/** A refusal the pages turn into text by its reason code, in the processing service's shape ({detail: {reason}}). */
export class Problem extends Error {
  constructor(
    readonly status: number,
    readonly reason: string,
    readonly extra: Record<string, unknown> = {},
  ) {
    super(reason);
  }
}

/** The work's result as JSON (none: 204), or its Problem; any other error goes on to Next, which logs it with its digest. */
export async function respond(
  work: () => Promise<unknown>,
  status: number = HTTP.OK,
): Promise<Response> {
  try {
    const out = await work();
    return out === undefined
      ? new Response(null, { status: HTTP.NO_CONTENT })
      : Response.json(out, { status });
  } catch (error) {
    if (!(error instanceof Problem)) throw error;
    const detail = { reason: error.reason, ...error.extra };
    return Response.json({ detail }, { status: error.status });
  }
}

/** `value` as `schema` says, or 422 INVALID_INPUT, or UNSAFE_TEXT when a free text field holds HTML characters (SEC-1: every input is checked at the edge of the app). */
export function parse<T>(schema: z.ZodType<T>, value: unknown): T {
  const result = schema.safeParse(value);
  if (!result.success) {
    const unsafe = result.error.issues.some((issue) => issue.message === "UNSAFE_TEXT");
    throw new Problem(HTTP.UNPROCESSABLE, unsafe ? "UNSAFE_TEXT" : "INVALID_INPUT");
  }
  return result.data;
}

/** The request's JSON body as `schema` says. */
export async function body<T>(req: Request, schema: z.ZodType<T>): Promise<T> {
  return parse(schema, await req.json().catch(() => undefined));
}

/** The request's query string as `schema` says. */
export function query<T>(req: Request, schema: z.ZodType<T>): T {
  return parse(schema, Object.fromEntries(new URL(req.url).searchParams));
}

export type IdContext = { params: Promise<{ id: string }> };

/** The route's [id], a UUID. */
export async function idOf(ctx: IdContext): Promise<string> {
  return parse(z.uuid(), (await ctx.params).id);
}
