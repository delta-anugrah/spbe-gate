// managed by project-template: change it upstream

/** The message of every test-only throw; a page that shows it leaks an error message (spec 6.1). */
export const TEST_CANARY = "e2e-canary-must-not-reach-the-page";
/** A request with this header makes the root layout throw, so e2e reaches global-error; only when APP_ENV=test. */
export const LAYOUT_THROW_HEADER = "x-test-throw-layout";
