/** Which missions a staff has finished, and whether Belajar was offered to them. */

import { MISSION_IDS, type MissionId } from "./step";

// shortcut: kept on this tablet, not in the database; move it to the staff's row once a site has several tablets
const key = (staffId: string): string => `belajar:${staffId}`;
const SEEN = "seen";

type Store = Pick<Storage, "getItem" | "setItem">;

const words = (store: Store, staffId: string): string[] =>
  (store.getItem(key(staffId)) ?? "").split(",").filter(Boolean);

function add(store: Store, staffId: string, word: string): void {
  const now = words(store, staffId);
  if (!now.includes(word)) store.setItem(key(staffId), [...now, word].join(","));
}

export const finished = (store: Store, staffId: string): MissionId[] => {
  const now = words(store, staffId);
  return MISSION_IDS.filter((id) => now.includes(id));
};

export const finish = (store: Store, staffId: string, mission: MissionId): void =>
  add(store, staffId, mission);

/** Belajar is offered once, at a staff's first sign-in on this tablet. */
export const offered = (store: Store, staffId: string): boolean => words(store, staffId).length > 0;
export const offer = (store: Store, staffId: string): void => add(store, staffId, SEEN);
