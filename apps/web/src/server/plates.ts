import "server-only";

import { z } from "zod";

import { plateOk } from "../lib/plate";
import { processUrl } from "./config";
import { HTTP, Problem } from "./http";

const PLATE = z.object({ display: z.string(), key: z.string() });
export type Plate = z.infer<typeof PLATE>;
/** A typed plate in the form the ANPR reads it, or null when it is no plate. */
export type NormalizePlate = (text: string) => Promise<Plate | null>;

/** The edge's plate rules (plate_rules.normalize), so a vehicle is stored the way the gate reads it. */
export const normalizePlate: NormalizePlate = async (text) => {
  const url = `${processUrl("/anpr/plate")}?${new URLSearchParams({ text }).toString()}`;
  const res = await fetch(url).catch(() => null);
  if (res?.status === HTTP.UNPROCESSABLE) return null;
  if (!res?.ok) throw new Problem(HTTP.BAD_GATEWAY, "PROCESS_DOWN");
  return PLATE.parse(await res.json());
};

/** A plate typed into a form: the Indonesian pattern within PLATE_MAX first (the edge also corrects OCR misreads), then the edge's rules. */
export const normalizeTypedPlate: NormalizePlate = (text) =>
  plateOk(text) ? normalizePlate(text) : Promise.resolve(null);
