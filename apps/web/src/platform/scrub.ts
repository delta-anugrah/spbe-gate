// managed by project-template: change it upstream
import "server-only";

// Fails closed (any non-space local part, any script and its combining marks in the domain) with bounded repeats, so it stays linear.
export const EMAIL_PATTERN =
  /[^\s@<>()"`,;]{1,64}@[^\s@<>()./:]{1,63}(?:\.[^\s@<>()./:]{1,63}){0,8}\.(?=[\p{L}\p{M}\d-]{0,62}\p{L})[\p{L}\p{M}\d-]{2,63}/gu;
const LONG_DIGIT_RUN = /\d{8,}/g;
const LINE_BREAK = /\r\n|\r|\n/g;
// Control characters other than the line feed; the pattern exists to match them.
// eslint-disable-next-line no-control-regex -- matching control characters is the point
const CONTROL = /[\u0000-\u0009\u000b-\u001f\u007f]/g;
// Stack frames are not emails: a version such as pkg@1.2.3-beta, or a script name followed by :line.
const VERSION_DOMAIN = /^\d+(?:\.\d+)+[-+]/;
const SCRIPT_FILE = /\.(?:[cm]?[jt]sx?|map)$/i;
const LINE_POSITION = /:\d+/y;

/** Text kept past a cut, so an email or a digit run that crosses the cut is still found whole and scrubbed. */
export const SCRUB_MARGIN = 320;

function isFrameShape(match: string, whole: string, end: number): boolean {
  const domain = match.slice(match.indexOf("@") + 1);
  if (VERSION_DOMAIN.test(domain)) return true;
  LINE_POSITION.lastIndex = end;
  return SCRIPT_FILE.test(domain) && LINE_POSITION.test(whole);
}

function scrubEmails(text: string): string {
  return text.replace(EMAIL_PATTERN, (match: string, offset: number, whole: string) =>
    isFrameShape(match, whole, offset + match.length) ? match : "[email]",
  );
}

/** Strips emails and long digit runs (phone, card and account numbers), then cuts the text to `max` characters. */
export function scrubText(text: string, max = Number.POSITIVE_INFINITY): string {
  return scrubEmails(
    text
      .slice(0, max + SCRUB_MARGIN)
      .replace(LINE_BREAK, "\n")
      .replace(CONTROL, ""),
  )
    .replace(LONG_DIGIT_RUN, "[number]")
    .slice(0, max);
}

/** Makes a value safe for a single-line field: line breaks become the two characters \n, so a report cannot forge a log line. */
export function oneLine(text: string): string {
  return text.replace(LINE_BREAK, "\\n").replace(CONTROL, "");
}

/** A single-line field: bounded first, then escaped and scrubbed. */
export function scrubLine(text: string, max: number): string {
  return scrubText(oneLine(text.slice(0, max + SCRUB_MARGIN)), max);
}
