/** What of the menu and its pages the signed-in staff may use, as the server counts it (server/access.ts). */

import type { Me } from "@/lib/api";

import { FEATURES, REPLACED, SWITCHED } from "../lib/features";

type Who = Pick<Me, "role" | "grants" | "disabled">;

/** Whether the staff's role holds this feature, as access.ts's allowed() counts it: a Developer holds all but one off by its gate switch (a page switched off too), others never a developerOnly or switched-off one. */
function holds(me: Who, code: string): boolean {
  const off = me.disabled.includes(code);
  if (me.role === "DEVELOPER") return !off || SWITCHED[code] === undefined;
  if (off) return false;
  const developerOnly = FEATURES.find((feature) => feature.code === code)?.developerOnly;
  return !developerOnly && me.grants[code] !== undefined;
}

/** Whether the staff may open the page: it holds any of the page's features (a merged page shows a tab per feature held). */
export function mayOpen(me: Who, view: { feature: string; also?: readonly string[] }): boolean {
  return [view.feature, ...(view.also ?? [])].some((code) => holds(me, code));
}

/** Whether the menu lists the page: it may be opened, and no switch has put another page in its place (the demo gate, once the real one is on). */
export function inMenu(
  me: Who & Pick<Me, "switches">,
  view: { feature: string; also?: readonly string[] },
): boolean {
  const by = REPLACED[view.feature];
  return mayOpen(me, view) && !(by !== undefined && me.switches[by]);
}

/** A page is off (the sidebar's Nonaktif) when every feature it holds is switched off. */
export function viewOff(
  me: Pick<Me, "disabled">,
  view: { feature: string; also?: readonly string[] },
): boolean {
  return [view.feature, ...(view.also ?? [])].every((code) => me.disabled.includes(code));
}

/** Whether the staff may do one of a feature's actions (role_actions), as access.ts counts it: the feature held and the action on. */
export function mayDo(
  me: Pick<Me, "role" | "grants" | "disabled" | "actions">,
  feature: string,
  action: string,
): boolean {
  if (!mayOpen(me, { feature })) return false;
  return me.role === "DEVELOPER" || (me.actions[feature] ?? []).includes(action); // a Developer holds every action
}
