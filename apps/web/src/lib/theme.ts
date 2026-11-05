// The colour scheme picked on a device: a cookie, so the server renders a page in it already (no flash).
export const THEME_COOKIE = "theme";
export const THEMES = ["system", "light", "dark"] as const;
export type Theme = (typeof THEMES)[number];

/** A cookie's or the page's value as a scheme; anything else follows the system. */
export const themeOf = (value: string | undefined): Theme =>
  THEMES.find((t) => t === value) ?? "system";
