import { describe, expect, it } from "vitest";

import { type CameraForm, cameraInput, laneSource } from "./anpr-cameras";

const form: CameraForm = {
  name: "Plat IN-1",
  lane_id: "0190f000-0000-7000-8000-000000000001",
  host: " 192.168.1.64 ",
  port: "554",
  username: "admin",
  channel: 101,
  enabled: true,
  password: "",
};

describe("cameraInput", () => {
  it("saves the camera trimmed; an empty password keeps the edge's", () => {
    expect(cameraInput(form)).toEqual({
      camera: { ...form, host: "192.168.1.64", port: 554, password: undefined },
      password: null,
    });
    expect(cameraInput({ ...form, password: "p@ss" })?.password).toBe("p@ss");
  });

  it("holds the save while something would be refused", () => {
    for (const bad of [
      { port: "" },
      { port: "70000" },
      { name: "ab" },
      { host: " " },
      { lane_id: "" },
      { username: "ad min" },
      { username: "a@b" },
      { password: "x".repeat(129) },
    ])
      expect(cameraInput({ ...form, ...bad })).toBeNull();
  });

  it("names a lane's live view as the edge does", () => {
    expect(laneSource("IN-1")).toBe("lane:IN-1");
  });
});
