// managed by project-template: change it upstream
export interface Clock {
  now(): Date;
}

const UTC_TIMESTAMP = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{3})?Z$/;

export const systemClock: Clock = { now: () => new Date() };

export function fixedClock(isoUtc: string): Clock {
  if (!UTC_TIMESTAMP.test(isoUtc)) {
    throw new Error("fixedClock needs a UTC timestamp ending in Z");
  }
  const instant = Date.parse(isoUtc);
  return { now: () => new Date(instant) };
}
