"use client";

import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";

import { ButtonIcon } from "./button-icon";

export interface ErrorNoticeProps {
  digest: string | undefined;
  onRetry: () => void;
}

/** The generic error text every error page shows; never the error message itself (spec 6.1). */
export function ErrorNotice({ digest, onRetry }: ErrorNoticeProps) {
  const t = useTranslations("errorNotice");
  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col items-center justify-center gap-4 p-6 text-center">
      <h1 className="text-2xl font-semibold">{t("title")}</h1>
      <p className="text-muted-foreground">{t("hint")}</p>
      {digest ? (
        <p className="text-sm text-muted-foreground">
          {t("reference")} <code>{digest}</code>
        </p>
      ) : null}
      <Button onClick={onRetry}>
        <ButtonIcon name="refresh" />
        {t("retry")}
      </Button>
    </main>
  );
}
