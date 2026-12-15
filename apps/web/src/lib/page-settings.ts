import { call, send } from "./call";

/** The pages a Developer switched off (Setelan Gate, Halaman): feature codes, refused to every other role. */
export type PagesOff = { disabled: string[] };

export const pageSettings = {
  get: () => call<PagesOff>("/page-settings"),
  save: (pages: PagesOff) => call<PagesOff>("/page-settings", send("PUT", pages)),
};
