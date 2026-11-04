import { readFileSync } from "node:fs";
import type en from "../apps/web/messages/en.json";
import { DEFAULT_LOCALE } from "../apps/web/src/i18n/default-locale.ts";

// Every locale has the same keys (messages.test.ts), so the English file gives the shape.
type Messages = typeof en;

/** The default locale's texts, read from the app's own message file, so the specs expect what users see. */
export const TEXT = JSON.parse(
  readFileSync(new URL(`../apps/web/messages/${DEFAULT_LOCALE}.json`, import.meta.url), "utf8"),
) as Messages;

export { DEFAULT_LOCALE };
