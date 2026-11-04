import type { Metadata } from "next";
import { NextIntlClientProvider } from "next-intl";
import { getLocale, getTranslations } from "next-intl/server";
import { cookies } from "next/headers";
import { connection } from "next/server";
import type { ReactNode } from "react";
import "./globals.css";
import { ErrorReporter } from "@/components/error-reporter";
import { FOLDED, SIDEBAR_COOKIE } from "@/lib/sidebar";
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
  const folded = (await cookies()).get(SIDEBAR_COOKIE)?.value === FOLDED;
  return (
    <html lang={locale} data-sidebar={folded ? FOLDED : undefined}>
      <body className="antialiased">
        <ErrorReporter />
        <NextIntlClientProvider>{children}</NextIntlClientProvider>
      </body>
    </html>
  );
}
