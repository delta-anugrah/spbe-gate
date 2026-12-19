import { loadProcessLoggerConfigOrDefaults } from "@spbe-gate/core";
import type { Metadata } from "next";
import { NextIntlClientProvider } from "next-intl";
import { getLocale, getTranslations } from "next-intl/server";
import { cookies } from "next/headers";
import { connection } from "next/server";
import type { ReactNode } from "react";
import "./globals.css";
import { ErrorReporter } from "@/components/error-reporter";
import { Splash } from "@/components/splash";
import { SwipeNav } from "@/components/swipe-nav";
import { FOLDED, SIDEBAR_COOKIE } from "@/lib/sidebar";
import { THEME_COOKIE, themeOf } from "@/lib/theme";
import { failLayoutOnTestSwitch } from "@/platform/test-only";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("meta");
  return { title: t("title"), description: t("description") };
}

export default async function RootLayout({ children }: { children: ReactNode }) {
  // Every page renders per request, so Next can put the proxy's CSP nonce on its scripts.
  await connection();
  await failLayoutOnTestSwitch();
  const locale = await getLocale();
  const t = await getTranslations("meta");
  const jar = await cookies();
  const folded = jar.get(SIDEBAR_COOKIE)?.value === FOLDED;
  const theme = themeOf(jar.get(THEME_COOKIE)?.value);
  const version = loadProcessLoggerConfigOrDefaults().config.release.split("+")[0];
  const shell = await getTranslations("shell");
  return (
    <html
      lang={locale}
      data-sidebar={folded ? FOLDED : undefined}
      data-theme={theme === "system" ? undefined : theme}
      // APP_VERSION at run time: the PC's installer sets it after `next build` (deploy/pc-spbe/install.sh)
      data-version={version}
    >
      <body className="antialiased">
        <Splash title={t("title")} version={version ? shell("version", { version }) : ""} />
        <ErrorReporter />
        <SwipeNav />
        <NextIntlClientProvider>{children}</NextIntlClientProvider>
      </body>
    </html>
  );
}
