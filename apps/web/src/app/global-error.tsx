"use client";

import { NextIntlClientProvider } from "next-intl";
import "./globals.css";
import { ErrorNotice } from "@/components/error-notice";
import { ErrorReporter, ReportedError } from "@/components/error-reporter";
import { DEFAULT_LOCALE } from "@/i18n/default-locale";
import { MESSAGES } from "@/i18n/messages";
import { errorDigest } from "@/platform/error-digest";

export default function GlobalError({ error, retry }: { error: unknown; retry: () => void }) {
  // This page replaces the root layout, so it brings its own provider and the default locale's messages.
  return (
    <html lang={DEFAULT_LOCALE}>
      <body>
        <NextIntlClientProvider locale={DEFAULT_LOCALE} messages={MESSAGES[DEFAULT_LOCALE]}>
          <ErrorReporter />
          <ReportedError error={error} />
          <ErrorNotice digest={errorDigest(error)} onRetry={retry} />
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
