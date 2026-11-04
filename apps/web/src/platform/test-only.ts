// managed by project-template: change it upstream
import "server-only";
import { loadProcessLoggerConfigOrDefaults } from "@spbe-gate/core";
import { headers } from "next/headers";
import { LAYOUT_THROW_HEADER, TEST_CANARY } from "./test-switches";

/** Test-only routes and switches work only when APP_ENV is test; anywhere else they answer 404 or do nothing. */
export function testRoutesEnabled(): boolean {
  return loadProcessLoggerConfigOrDefaults().config.APP_ENV === "test";
}

/** Throws in the root layout when a test sends the switch header, so e2e can check global-error. */
export async function failLayoutOnTestSwitch(): Promise<void> {
  if (!testRoutesEnabled()) return;
  if ((await headers()).has(LAYOUT_THROW_HEADER)) throw new Error(TEST_CANARY);
}
