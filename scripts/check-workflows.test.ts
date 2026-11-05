import { expect, it } from "vitest";
import { checkWorkflow } from "./check-workflows.mjs";

const SHA = "3d3c42e5aac5ba805825da76410c181273ba90b1";
const CHECKOUT = `      - uses: actions/checkout@${SHA} # v7.0.1\n        with:\n          persist-credentials: false\n`;

const workflow = ({
  permissions = "permissions: {}\n",
  on = "on: push\n",
  steps = CHECKOUT,
  job = "    timeout-minutes: 5\n",
} = {}) =>
  `name: t\n${on}${permissions}jobs:\n  build:\n    runs-on: ubuntu-24.04\n${job}    steps:\n${steps}`;

const check = (text: string) => checkWorkflow(text, "t.yml").join("\n");

it("accepts a minimal compliant workflow", () => {
  expect(checkWorkflow(workflow(), "t.yml")).toEqual([]);
});
it("requires top-level permissions", () => {
  expect(check(workflow({ permissions: "" }))).toContain("top-level permissions");
});
it("requires timeout-minutes on a job", () => {
  expect(check(workflow({ job: "" }))).toContain("timeout-minutes");
});
it("exempts reusable workflow call jobs from timeout-minutes", () => {
  const text =
    "name: t\non: push\npermissions: {}\njobs:\n  verify:\n    uses: ./.github/workflows/_verify.yml\n";
  expect(checkWorkflow(text, "t.yml")).toEqual([]);
});
it("requires a full commit SHA", () => {
  const steps =
    "      - uses: actions/checkout@v4\n        with:\n          persist-credentials: false\n";
  expect(check(workflow({ steps }))).toContain("pin to a full commit SHA");
});
it("requires a version comment", () => {
  const steps = CHECKOUT.replace(" # v7.0.1", "");
  expect(check(workflow({ steps }))).toContain("version comment");
});
it("requires persist-credentials false on checkout", () => {
  const steps = `      - uses: actions/checkout@${SHA} # v7.0.1\n`;
  expect(check(workflow({ steps }))).toContain("persist-credentials");
});
it("rejects pull_request_target", () => {
  expect(check(workflow({ on: "on: pull_request_target\n" }))).toContain("pull_request_target");
});
it("requires top-level permissions to be exactly an empty map", () => {
  expect(check(workflow({ permissions: "permissions: write-all\n" }))).toContain(
    "top-level permissions",
  );
  expect(check(workflow({ permissions: "permissions:\n  contents: read\n" }))).toContain(
    "top-level permissions",
  );
});
it("requires cancel-in-progress concurrency on pull_request workflows", () => {
  expect(check(workflow({ on: "on:\n  pull_request:\n" }))).toContain("cancel-in-progress");
  const concurrency = "concurrency:\n  group: g\n  cancel-in-progress: true\n";
  expect(
    check(
      workflow({ on: "on:\n  pull_request:\n", permissions: `permissions: {}\n${concurrency}` }),
    ),
  ).toEqual("");
  const expression =
    "concurrency:\n  group: g\n  cancel-in-progress: ${{ github.event_name == 'pull_request' }}\n";
  expect(
    check(workflow({ on: "on: [pull_request]\n", permissions: `permissions: {}\n${expression}` })),
  ).toEqual("");
});
it("does not require concurrency on workflows without pull_request", () => {
  expect(check(workflow({ on: "on:\n  push:\n" }))).toBe("");
});
