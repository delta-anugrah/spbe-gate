import { describe, expect, it } from "vitest";

import { cloudLight as cloud, type Health } from "./health";

const health = (h: Partial<Health>): Health => ({ db: true, cameras: {}, ...h });
const empty = { pending: 0, oldest_age_s: null };

describe("the Cloud light", () => {
  it("is red when agen-lokasi has not reached the cloud lately, even with nothing waiting", () => {
    expect(cloud(health({ outbox: empty, cloud_online: false }))).toMatchObject({ ok: false });
  });

  it("is green with the cloud reached and nothing late", () => {
    expect(cloud(health({ outbox: empty, cloud_online: true })).ok).toBe(true);
    const fresh = { pending: 3, oldest_age_s: 10 };
    expect(cloud(health({ outbox: fresh, cloud_online: true }))).toMatchObject({
      ok: true,
      unsent: 3,
    });
  });

  it("is red with an event waiting past 5 minutes, and counts the unsent ones", () => {
    const late = { pending: 12, oldest_age_s: 301 };
    expect(cloud(health({ outbox: late, cloud_online: true }))).toMatchObject({
      ok: false,
      unsent: 12,
    });
  });

  it("keeps the edge-only answer working: no cloud_online is judged by the outbox", () => {
    expect(cloud(health({ outbox: empty })).ok).toBe(true);
  });

  it("is red and 'not activated' before activation", () => {
    expect(cloud(health({ outbox: null, cloud_online: false }))).toMatchObject({
      ok: false,
      inactive: true,
    });
  });
});
