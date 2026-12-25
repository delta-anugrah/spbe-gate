import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { oneAtATime } from "./one-at-a-time";

beforeEach(() => void vi.useFakeTimers());
afterEach(() => void vi.useRealTimers());

it("asks nothing while the last question is unanswered, and again once it is", async () => {
  const reply = Promise.withResolvers<string>();
  const load = vi.fn(() => reply.promise);
  const ask = oneAtATime(load);
  const first = ask();
  vi.advanceTimersByTime(2000);
  expect(ask()).toBeNull();
  expect(load).toHaveBeenCalledTimes(1);

  reply.resolve("ok");
  expect(await first).toBe("ok");
  expect(ask()).not.toBeNull();
});

it("asks again after a failure", async () => {
  const ask = oneAtATime(() => Promise.reject(new Error("offline")));
  await expect(ask()).rejects.toThrow("offline");
  await expect(ask()).rejects.toThrow("offline");
});

it("gives up on a question stuck for 10 s, whose late answer does not free the next one", async () => {
  const stuck = Promise.withResolvers<string>();
  const load = vi.fn(() => new Promise<string>(() => undefined));
  load.mockReturnValueOnce(stuck.promise);
  const ask = oneAtATime(load);
  const first = ask();
  vi.advanceTimersByTime(10_000);
  expect(ask()).not.toBeNull();

  stuck.resolve("late");
  await first;
  expect(ask()).toBeNull();
  expect(load).toHaveBeenCalledTimes(2);
});
