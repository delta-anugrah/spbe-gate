"use client";

import { ErrorNotice } from "@/components/error-notice";
import { ReportedError } from "@/components/error-reporter";
import { errorDigest } from "@/platform/error-digest";

export default function ErrorPage({ error, retry }: { error: unknown; retry: () => void }) {
  return (
    <>
      <ReportedError error={error} />
      <ErrorNotice digest={errorDigest(error)} onRetry={retry} />
    </>
  );
}
