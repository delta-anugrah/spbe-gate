import { afterAll, describe, expect, it } from "vitest";

import {
  companyDetail,
  createCompany,
  deleteCompany,
  listCompanies,
  renameCompany,
} from "./companies";
import { db } from "./db";
import { refusal, testPlates, unique } from "./testing";
import { createVehicle } from "./vehicles";

const NOBODY = "0190f000-0000-7000-8000-000000000000";
const numberOf = (code: string): number => Number(code.split("-")[1]);
const named = (prefix: string) => `${prefix} ${unique()}`;

afterAll(() => db().end());

describe("companies", () => {
  it("gives a new company the next code of its kind, listed with nothing in use", async () => {
    const first = await createCompany(db(), { name: named("PT Uji"), kind: "TRANSPORTER" });
    const second = await createCompany(db(), { name: named("PT Uji"), kind: "TRANSPORTER" });
    const agent = await createCompany(db(), { name: named("CV Uji"), kind: "AGENT" });

    expect(first).toMatchObject({ kind: "TRANSPORTER", vehicles: 0, crews: 0, documents: 0 });
    expect(first.code).toMatch(/^TRP-\d{3,}$/);
    expect(numberOf(second.code)).toBe(numberOf(first.code) + 1);
    expect(agent.code).toMatch(/^AGT-\d{3,}$/);
    expect(await listCompanies(db())).toContainEqual(first);
  });

  it("renames a company, and refuses a name another company in use has", async () => {
    const company = await createCompany(db(), { name: named("PT Uji"), kind: "AGENT" });
    const renamed = await renameCompany(db(), company.id, { name: `${company.name} Baru` });
    const other = await createCompany(db(), { name: named("PT Lain"), kind: "TRANSPORTER" });
    const sameName = { name: renamed.name.toLowerCase() };

    expect(renamed).toMatchObject({
      id: company.id,
      code: company.code,
      name: `${company.name} Baru`,
    });
    expect(await refusal(renameCompany(db(), other.id, sameName))).toEqual([
      409,
      "COMPANY_NAME_TAKEN",
    ]);
    expect(await refusal(createCompany(db(), { ...sameName, kind: "AGENT" }))).toEqual([
      409,
      "COMPANY_NAME_TAKEN",
    ]);
  });

  it("deletes a company nothing uses, never gives its code again, and refuses one in use", async () => {
    const owner = await createCompany(db(), { name: named("PT Uji"), kind: "TRANSPORTER" });
    const vehicle = {
      plate: `T ${unique()}`,
      type: "SKID_TANK" as const,
      company_code: owner.code,
    };
    await createVehicle(db(), vehicle, testPlates);
    const unused = await createCompany(db(), { name: named("PT Uji"), kind: "TRANSPORTER" });
    await deleteCompany(db(), unused.id);
    const next = await createCompany(db(), { name: named("PT Uji"), kind: "TRANSPORTER" });

    expect((await listCompanies(db())).map((c) => c.id)).not.toContain(unused.id);
    expect(numberOf(next.code)).toBe(numberOf(unused.code) + 1);
    expect(await refusal(deleteCompany(db(), owner.id))).toEqual([409, "COMPANY_IN_USE"]);
    await expect(deleteCompany(db(), owner.id)).rejects.toMatchObject({
      extra: { vehicles: 1, crews: 0, documents: 0 }, // the page names what still uses it
    });
    expect(await refusal(deleteCompany(db(), unused.id))).toEqual([404, "COMPANY_NOT_FOUND"]);
    expect(await refusal(renameCompany(db(), NOBODY, { name: named("PT Siapa") }))).toEqual([
      404,
      "COMPANY_NOT_FOUND",
    ]);
  });

  it("gives one company's detail with its vehicles, and 404 for one not in use", async () => {
    const owner = await createCompany(db(), { name: named("PT Detail"), kind: "TRANSPORTER" });
    const plate = `T ${unique()}`;
    await createVehicle(db(), { plate, type: "SKID_TANK", company_code: owner.code }, testPlates);

    const detail = await companyDetail(db(), owner.id);
    expect(detail).toMatchObject({ id: owner.id, vehicles: 1, crews: 0, crew_list: [] });
    expect(detail.vehicle_list).toEqual([
      expect.objectContaining({ type: "SKID_TANK", status: "ACTIVE" }),
    ]);
    expect(await refusal(companyDetail(db(), NOBODY))).toEqual([404, "COMPANY_NOT_FOUND"]);
  });
});
