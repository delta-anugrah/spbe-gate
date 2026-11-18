import jsQR from "jsqr";

const CODE_LENGTH = 12;
const GROUP_LENGTH = 4;
const MAX_SIDE = 1280; // a tablet photo is 12 MP: jsqr reads a smaller copy just as well, much faster

function decode(part: string): string | null {
  try {
    return decodeURIComponent(part);
  } catch {
    return null;
  }
}

/** The activation code in `text` (typed, or the QR's text, plain or as a link with `kode=`), as XXXX-XXXX-XXXX; null unless it is exactly 12 letters and digits. bpt's code is 12 Crockford characters, and the cloud tidies O, I and L itself. */
export function rapikanKode(text: string): string | null {
  const linked = /[?&]kode=([^&#\s]+)/i.exec(text)?.[1];
  const raw = linked === undefined ? text : decode(linked);
  const code = raw?.replace(/[\s-]/g, "").toUpperCase() ?? "";
  if (!/^[0-9A-Z]+$/.test(code) || code.length !== CODE_LENGTH) return null;
  return code.match(new RegExp(`.{${GROUP_LENGTH}}`, "g"))?.join("-") ?? null;
}

/** `width` x `height` shrunk so the longer side is at most `max`, in the same shape. */
export function fitWithin(
  width: number,
  height: number,
  max: number,
): { width: number; height: number } {
  const scale = Math.min(1, max / Math.max(width, height));
  return { width: Math.round(width * scale), height: Math.round(height * scale) };
}

/** The text of the QR in a photo, or null when there is none or the file is not a picture. The photo stays in the browser. */
export async function bacaQr(file: File): Promise<string | null> {
  const bitmap = await createImageBitmap(file).catch(() => null);
  if (!bitmap) return null;
  const { width, height } = fitWithin(bitmap.width, bitmap.height, MAX_SIDE);
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext("2d", { willReadFrequently: true });
  context?.drawImage(bitmap, 0, 0, width, height);
  bitmap.close();
  if (!context) return null;
  const { data } = context.getImageData(0, 0, width, height);
  return jsQR(data, width, height)?.data ?? null;
}
