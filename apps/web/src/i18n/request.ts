import { getRequestConfig } from "next-intl/server";
import { DEFAULT_LOCALE } from "./default-locale";
import { MESSAGES } from "./messages";

// next-intl calls this once per request; a language switcher would pick the locale here.
export default getRequestConfig(() => ({
  locale: DEFAULT_LOCALE,
  messages: MESSAGES[DEFAULT_LOCALE],
}));
