/** Typed calls to the edge API. Same origin: the edge serves this app. */

export type Role = "AMT" | "DRIVER";

export type Crew = {
  id: string;
  code: string;
  name: string;
  role: Role;
  company_code: string;
  company_name: string;
  consent: boolean;
  templates: number;
};

export type Company = { code: string; name: string; kind: "TRANSPORTER" | "AGENT" };

export type VerifyResult = {
  reason: string;
  crew: Crew | null;
  score: number;
  live_score: number;
  frames_used: number;
};

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly reason: string,
  ) {
    super(reason);
  }
}

function reasonOf(body: unknown, status: number): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (detail && typeof detail === "object" && "reason" in detail) return String(detail.reason);
  return status === 422 ? "INVALID_INPUT" : `HTTP_${status}`;
}

async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`/api${path}`, init);
  if (!res.ok) throw new ApiError(res.status, reasonOf(await res.json().catch(() => null), res.status));
  return (res.status === 204 ? undefined : await res.json()) as T;
}

function send(method: string, body: unknown): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

export const edge = {
  crews: () => call<Crew[]>("/crews"),
  companies: () => call<Company[]>("/companies"),
  faceCameras: () => call<{ lane: string }[]>("/face/cameras"),
  createCrew: (body: { name: string; role: Role; company_code: string; consent: boolean }) =>
    call<Crew>("/crews", send("POST", body)),
  setConsent: (id: string, consent: boolean) => call<Crew>(`/crews/${id}/consent`, send("PUT", { consent })),
  enroll: (id: string, lane: string) =>
    call<{ templates: number }>(`/crews/${id}/enroll?lane=${encodeURIComponent(lane)}`, { method: "POST" }),
  deleteFace: (id: string) => call<void>(`/crews/${id}/face`, { method: "DELETE" }),
  verify: (lane: string) => call<VerifyResult>("/face/verify", send("POST", { lane })),
};
