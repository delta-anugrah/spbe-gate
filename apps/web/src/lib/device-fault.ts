/** A device's failure code from the edge (edge/spbe_edge/devices/fault.py) as the key of its plain text under `faults`; the exception itself stays in the edge's log. */

export const FAULTS = ["DISCONNECTED", "UNREACHABLE", "TIMEOUT", "FAILED"] as const;
export type Fault = (typeof FAULTS)[number];
export type Device = "rfid" | "barrier";

// an edge reason whose `fault` param says how its device failed
export const FAULT_DEVICE: Readonly<Record<string, Device>> = { RELAY_FAILED: "barrier" };

/** A code this build does not know (a newer edge, a raw text from an older one) reads as FAILED, never as itself. */
export const faultKey = (code: unknown): Fault => FAULTS.find((f) => f === code) ?? "FAILED";
