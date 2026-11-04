import type { Lane } from "@/lib/api";

/** Send an action to the lane; the lane it answers with is shown, a refusal goes to the notice. */
export type Run = (action: () => Promise<Lane>) => Promise<boolean>;
