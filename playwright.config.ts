import { defineConfig, devices } from "@playwright/test";
import { AGEN_TOKEN_FILE, AGEN_URL } from "./e2e/fake-agent-config.ts";
import type { E2EOptions } from "./e2e/fixtures.ts";

const OUTPUT_DIR = "e2e/.output";
const WEB_LOG = `${OUTPUT_DIR}/web.log`;
const SERVER_START_MS = 120_000;
// eslint-disable-next-line no-restricted-properties -- make e2e passes the ports; the app's own config never reads them
const { E2E_WEB_PORT, E2E_DB } = process.env;
// The specs that sign in need the e2e Postgres, which make e2e prepares (E2E_DB=1) only where the edge is installed.
const DB_SPECS = [
  "**/hak-akses.spec.ts",
  "**/aktivasi-pc.spec.ts",
  "**/setelan-gate.spec.ts",
  "**/logbook.spec.ts",
  "**/tablet.spec.ts",
  "**/status-alat.spec.ts",
  "**/kendaraan.spec.ts",
  "**/dokumen-gate.spec.ts",
  "**/palang-darurat.spec.ts",
  "**/gate-mode.spec.ts",
  "**/pilih-truk.spec.ts",
  "**/belajar.spec.ts",
  "**/daftar-wajah.spec.ts",
  "**/koneksi.spec.ts",
  "**/wajah-gagal.spec.ts",
  "**/pemakaian.spec.ts",
];
// Desktop only: the fake agent holds one PC state and one barrier hold; the tablet and gate mode specs set their own viewports; the gate's manual document is one flow.
const ONE_PROJECT_SPECS = [
  "**/aktivasi-pc.spec.ts",
  "**/tablet.spec.ts",
  "**/dokumen-gate.spec.ts",
  "**/palang-darurat.spec.ts",
  "**/gate-mode.spec.ts",
  "**/pilih-truk.spec.ts",
  "**/belajar.spec.ts",
  "**/daftar-wajah.spec.ts",
  "**/koneksi.spec.ts",
  "**/wajah-gagal.spec.ts",
  "**/pemakaian.spec.ts",
];
const NO_DB_IGNORED = E2E_DB === "1" ? [] : DB_SPECS;
if (!E2E_WEB_PORT) {
  throw new Error("run the e2e tests with make e2e: it builds the app and sets the ports");
}
const webPort = Number(E2E_WEB_PORT);
// The same build again, one port up, without APP_ENV=test.
const outsideTestPort = webPort + 1;
const baseURL = `http://127.0.0.1:${webPort}`;
const outsideTestURL = `http://127.0.0.1:${outsideTestPort}`;

/** One production web server (next start) on loopback; its output goes to a log file the specs can read. */
function webServer(port: number, appEnv: string, log: string) {
  return {
    command: `mkdir -p ${OUTPUT_DIR} && pnpm --dir apps/web run start --hostname 127.0.0.1 > ${log} 2>&1`,
    url: `http://127.0.0.1:${port}`,
    env: {
      PORT: String(port),
      APP_ENV: appEnv,
      AGEN_URL,
      AGEN_TOKEN_FILE,
      EDGE_PROCESS_URL: AGEN_URL, // the fake edge: a vehicle's plate rules; never the dev edge on :8011
    },
    reuseExistingServer: false,
    timeout: SERVER_START_MS,
  };
}

export default defineConfig<E2EOptions>({
  testDir: "e2e",
  testIgnore: NO_DB_IGNORED,
  outputDir: `${OUTPUT_DIR}/results`,
  forbidOnly: true,
  retries: 0,
  reporter: [["list"], ["html", { outputFolder: `${OUTPUT_DIR}/report`, open: "never" }]],
  use: {
    baseURL,
    outsideTestURL,
    webLog: WEB_LOG,
    trace: "retain-on-failure",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    // a project's own testIgnore replaces the top-level one, so it repeats it
    {
      name: "mobile",
      use: { ...devices["Pixel 7"] },
      testIgnore: [...NO_DB_IGNORED, ...ONE_PROJECT_SPECS],
    },
  ],
  webServer: [
    webServer(webPort, "test", WEB_LOG),
    webServer(outsideTestPort, "local", `${OUTPUT_DIR}/web-outside-test.log`),
    {
      command: "node e2e/fake-agent.ts",
      url: `${AGEN_URL}/ready`,
      reuseExistingServer: false,
      timeout: SERVER_START_MS,
    },
  ],
});
