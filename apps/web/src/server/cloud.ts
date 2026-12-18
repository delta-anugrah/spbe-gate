import "server-only";

import { type Clock, systemClock } from "@spbe-gate/core";

import { agenStatus, type CekDokumen, cekDokumen } from "./agen";

// agen-lokasi reports to the cloud every 60-65 s: two missed reports mean the cloud is out of reach
export const CLOUD_STALE_MS = 150_000;
const STATUS_QUICK_MS = 1_000; // the agent's status is local: the lights and the form never wait on it
export const CEK_REST_MS = 60_000; // after a check that found no cloud, the next ones skip it for this long

/** Whether agen-lokasi's last heartbeat reached the cloud lately; never reported or unreadable: false. */
export function cloudFresh(lastReportAt: string | null, now: Date): boolean {
  if (!lastReportAt) return false;
  const at = Date.parse(lastReportAt);
  return Number.isFinite(at) && now.getTime() - at < CLOUD_STALE_MS;
}

/** When the agent last reached the cloud for each job (UTC ISO-8601, null: never); null when the agent is down. */
export type CloudSync = {
  report_at: string | null;
  documents_pull_at: string | null;
  master_pull_at: string | null;
};

/** The cloud reachable, by the agent's heartbeat (an agent down or silent counts as offline), and its last syncs. */
export async function cloudHealth(
  clock: Clock = systemClock,
): Promise<{ cloud_online: boolean; cloud_sync: CloudSync | null }> {
  try {
    const s = await agenStatus(STATUS_QUICK_MS);
    return {
      cloud_online: cloudFresh(s.lastReportAt, clock.now()),
      cloud_sync: {
        report_at: s.lastReportAt,
        documents_pull_at: s.lastDocumentsPullAt,
        master_pull_at: s.lastMasterPullAt,
      },
    };
  } catch {
    return { cloud_online: false, cloud_sync: null };
  }
}

/** An activated agent whose heartbeat is old; a down or new agent is not: its own check fails at once. */
async function knownStale(clock: Clock): Promise<boolean> {
  try {
    const s = await agenStatus(STATUS_QUICK_MS);
    return s.activated && !cloudFresh(s.lastReportAt, clock.now());
  } catch {
    return false;
  }
}

/** cekDokumen that answers offline at once: an old heartbeat, or a minute after a check that found no cloud. */
export function quickCek(clock: Clock = systemClock, ask: typeof cekDokumen = cekDokumen) {
  let restUntil = 0;
  return async (type: string, number: string): Promise<CekDokumen> => {
    if (clock.now().getTime() < restUntil || (await knownStale(clock))) return { online: false };
    const answer = await ask(type, number);
    if (!answer.online) restUntil = clock.now().getTime() + CEK_REST_MS;
    return answer;
  };
}
