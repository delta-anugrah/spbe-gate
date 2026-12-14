// "AB 1234 CDE": the longest plate, two letters, four digits, three letters and the two spaces
export const PLATE_MAX = 11;
// TNKB without its spaces: region 1-2 letters, number 1-9999 (no leading 0), series 0-3 letters
const PLATE = /^[A-Z]{1,2}[1-9]\d{0,3}[A-Z]{0,3}$/;

const oneSpace = (text: string): string => text.replace(/\s+/g, " ");

/** A plate as it is typed: upper case even without caps lock, one space at a time, none in front. */
export const typedPlate = (raw: string): string => oneSpace(raw.toUpperCase()).trimStart();

/** Whether a typed plate is an Indonesian plate (spaced freely, e.g. b9123kxa) within PLATE_MAX. */
export function plateOk(text: string): boolean {
  const plate = oneSpace(text.trim().toUpperCase());
  return plate.length <= PLATE_MAX && PLATE.test(plate.replaceAll(" ", ""));
}
