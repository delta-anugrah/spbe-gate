import type { Pulled } from "./api";

/** Which shell.pulled.<key> message tells what "Tarik data" brought: still running, or the documents and the masters' outcome. */
export function pulledKey(p: Pulled): "slow" | "docs" | "ok" | "unsupported" | "failed" {
  if (!p.done) return "slow";
  return p.master ?? "docs"; // an older agent says nothing of the masters
}
