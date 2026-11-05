// managed by project-template: change it upstream
export type Minor = number & { readonly __brand: "Minor" };

export function toMinor(value: number): Minor {
  if (!Number.isSafeInteger(value)) {
    throw new RangeError("money must be a safe integer in minor units");
  }
  return value as Minor;
}
