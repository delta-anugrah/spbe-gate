// Palang Darurat on the gate page: its second look before a lowering (design 2026-12-22).

import type { LoopView } from "./barrier";

/** A lane of the portal has no loop detector wired (or the edge lists none): the edge cannot see a vehicle there, so a Turun asks twice and is sent with confirm_no_loop, as the edge's io.blind() asks. */
export const withoutLoop = (lanes: string[], loops: LoopView[]): boolean =>
  lanes.some((lane) => loops.find((l) => l.lane === lane)?.sensor !== true);
