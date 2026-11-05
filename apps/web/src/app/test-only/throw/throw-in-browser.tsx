"use client";

import { useEffect } from "react";
import { TEST_CANARY } from "@/platform/test-switches";

/** Throws after hydration, so the browser's error boundary and the error reporter get the canary. */
export function ThrowInBrowser() {
  useEffect(() => {
    throw new Error(TEST_CANARY);
  }, []);
  return null;
}
