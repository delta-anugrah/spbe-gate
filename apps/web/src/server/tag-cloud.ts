import "server-only";

import { agenDaftarTag } from "./agen";
import { db } from "./db";
import { label, signedIn } from "./sop";
import type { RegisterTag } from "./vehicles";

const BY_MAX = 140; // the agent's limit on `oleh`

/** The cloud's tag registration, naming the signed-in staff as who registered it. */
export async function cloudAs(staffId: string): Promise<RegisterTag> {
  const oleh = label(await signedIn(db(), staffId)).slice(0, BY_MAX);
  return (tag) => agenDaftarTag({ ...tag, oleh });
}
