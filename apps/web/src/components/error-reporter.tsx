"use client";

import { useEffect } from "react";
import { listenForErrors, reportThrown } from "@/platform/report-client";

/** Reports errors the browser raises outside React: window errors and unhandled promise rejections. */
export function ErrorReporter() {
  useEffect(() => listenForErrors(window), []);
  return null;
}

/** Reports the error an error page is showing, so the page itself never has to read it. */
export function ReportedError({ error }: { error: unknown }) {
  useEffect(() => {
    reportThrown(error);
  }, [error]);
  return null;
}
