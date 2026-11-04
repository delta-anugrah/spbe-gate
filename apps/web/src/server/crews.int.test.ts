import { afterAll, describe, expect, it } from "vitest";

import { listLicenses, setLicense } from "./crews";
import { db } from "./db";
import { newCrew, refusal } from "./testing";

const NOBODY = "0190f000-0000-7000-8000-000000000000";
const none = { license_no: null, license_valid_until: null };

afterAll(() => db().end());

describe("crew licenses", () => {
  it("keeps a crew's SIM number and its last valid day, and clears them", async () => {
    const id = await newCrew();
    const sim = { license_no: "1234-5678-901234", license_valid_until: "2027-03-31" };
    const set = await setLicense(db(), id, sim);
    const listed = (await listLicenses(db())).find((l) => l.id === id);
    const cleared = await setLicense(db(), id, none);

    expect(set).toEqual({ id, ...sim });
    expect(listed).toEqual({ id, ...sim });
    expect(cleared).toEqual({ id, ...none });
  });

  it("refuses a crew that is not there", async () => {
    expect(await refusal(setLicense(db(), NOBODY, none))).toEqual([404, "CREW_NOT_FOUND"]);
  });
});
