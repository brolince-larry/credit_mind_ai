import { describe, expect, it } from "vitest";
import { buildApplication, FIELDS, shown } from "./form";

const loaded = { SK_ID_CURR: 1, AMT_INCOME_TOTAL: 100000, AMT_CREDIT: 200000, DAYS_BIRTH: -9461, OTHER: "kept" };
const age = FIELDS.find((f) => f.name === "DAYS_BIRTH")!;
const job = FIELDS.find((f) => f.name === "DAYS_EMPLOYED")!;

describe("application form", () => {
  it("sends untouched values exactly as loaded", () => {
    expect(buildApplication(loaded, {})).toEqual(loaded);
    expect(shown(age, loaded, {})).toBe("25.9");
  });

  it("converts edited years to negative days", () => {
    expect(buildApplication(loaded, { DAYS_BIRTH: "40" }).DAYS_BIRTH).toBe(-14610);
  });

  it("leaves a cleared field out", () => {
    expect(buildApplication({ ...loaded, AMT_ANNUITY: 5 }, { AMT_ANNUITY: "" })).not.toHaveProperty("AMT_ANNUITY");
  });

  it("does not show the unemployed placeholder as a job length", () => {
    expect(shown(job, { DAYS_EMPLOYED: 365243 }, {})).toBe("");
  });

  it("rejects text and missing required fields", () => {
    expect(() => buildApplication(loaded, { AMT_CREDIT: "lots" })).toThrow("must be a number");
    expect(() => buildApplication({}, {})).toThrow("Please fill in");
  });
});
