import { describe, expect, it } from "vitest";

import { type CameraForm, cameraInput, dragArea, laneSource, validArea } from "./anpr-cameras";

const form: CameraForm = {
  name: "Plat IN-1",
  lane_id: "0190f000-0000-7000-8000-000000000001",
  host: " 192.168.1.64 ",
  port: "554",
  username: "admin",
  channel: 101,
  brand: "hikvision",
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

describe("dragArea", () => {
  it("takes the box between two points in any order, clamped to the picture", () => {
    expect(dragArea({ x: 0.75, y: 0.9 }, { x: 0.25, y: 0.5 })).toEqual({
      x: 0.25,
      y: 0.5,
      w: 0.5,
      h: 0.4,
    });
    expect(dragArea({ x: -0.2, y: 0.5 }, { x: 1.3, y: 1.1 })).toEqual({
      x: 0,
      y: 0.5,
      w: 1,
      h: 0.5,
    });
  });

  it("gives nothing while the box is a sliver no plate fits in", () => {
    expect(dragArea({ x: 0.5, y: 0.5 }, { x: 0.52, y: 0.9 })).toBeNull();
  });
});

describe("validArea", () => {
  it("takes the area the edge takes: inside the picture and not too thin", () => {
    expect(validArea({ x: 0, y: 0, w: 1, h: 1 })).toBe(true);
    expect(validArea({ x: 0.3, y: 0.7, w: 0.7, h: 0.3 })).toBe(true);
    expect(validArea({ x: 0.6, y: 0, w: 0.5, h: 1 })).toBe(false);
    expect(validArea({ x: 0, y: 0, w: 0.01, h: 1 })).toBe(false);
    expect(validArea({ x: Number.NaN, y: 0, w: 0.5, h: 0.5 })).toBe(false);
  });
});
