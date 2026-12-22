import type { Crew } from "@/lib/api";

/** Folds case and spaces, so "pt  maju" finds "PT Maju". */
export const fold = (text: string) => text.toLowerCase().replace(/\s+/g, " ").trim();

/** The crews of this company already named like the one typed (case and spaces folded): Daftar Baru warns before a second one is made. */
export function sameName(crews: readonly Crew[], companyCode: string, name: string): Crew[] {
  const typed = fold(name);
  if (typed === "") return [];
  return crews.filter((c) => c.company_code === companyCode && fold(c.name) === typed);
}
