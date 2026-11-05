// managed by project-template: change it upstream
import { EventEmitter } from "node:events";
import { describe, expect, it } from "vitest";
import { installShutdownSteps, type ShutdownStep } from "./shutdown.js";

function setup(steps: ShutdownStep[]) {
  const events: string[] = [];
  const proc = new EventEmitter();
  installShutdownSteps(proc, {
    steps,
    logger: {
      info: (msg) => void events.push(msg),
      error: (_obj, msg) => void events.push(`error: ${msg}`),
    },
    exit: (code) => void events.push(`exit ${code}`),
  });
  return { events, proc };
}

const step = (
  name: string,
  run: () => Promise<unknown> = () => Promise.resolve(),
): ShutdownStep => ({
  run: () => run().then(() => void 0),
  failure: `${name} failed`,
});

describe("installShutdownSteps", () => {
  it("runs the steps in order on either signal, then exits 0", async () => {
    for (const name of ["SIGTERM", "SIGINT"]) {
      const order: string[] = [];
      const { events, proc } = setup([
        step("a", () => Promise.resolve(void order.push("a"))),
        step("b", () => Promise.resolve(void order.push("b"))),
      ]);
      proc.emit(name);
      await expect.poll(() => events.includes("exit 0")).toBe(true);
      expect(order).toEqual(["a", "b"]);
      expect(events).toEqual(["shutting down", "exit 0"]);
    }
  });

  it("a failing step is logged, the next step still runs, and the exit code is 1", async () => {
    const ran: string[] = [];
    const { events, proc } = setup([
      step("a", () => Promise.reject(new Error("stuck"))),
      step("b", () => Promise.resolve(void ran.push("b"))),
    ]);
    proc.emit("SIGTERM");
    await expect.poll(() => events.includes("exit 1")).toBe(true);
    expect(ran).toEqual(["b"]);
    expect(events).toEqual(["shutting down", "error: a failed", "exit 1"]);
  });

  it("a second signal does not start a second shutdown", async () => {
    const { events, proc } = setup([step("a")]);
    proc.emit("SIGTERM");
    proc.emit("SIGINT");
    await expect.poll(() => events.includes("exit 0")).toBe(true);
    expect(events.filter((event) => event === "shutting down")).toHaveLength(1);
  });
});
