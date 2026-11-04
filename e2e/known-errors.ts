import { TEST_CANARY } from "../apps/web/src/platform/test-switches.ts";

/** What the browser logs on an error page: the page's status, React's server error (#441) or the caught canary. */
export const ERROR_PAGE_LOGS = new RegExp(`status of (404|500)|React error #441|${TEST_CANARY}`);
