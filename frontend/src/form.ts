import type { Application } from "./api";

const DAYS_PER_YEAR = 365.25;
const UNEMPLOYED = 365243; // placeholder used by the source data

export interface FormField {
  name: string;
  label: string;
  required?: boolean;
  years?: boolean; // entered in years, sent as negative days
  group: "Applicant" | "Loan" | "External credit scores";
}

export const GROUPS: FormField["group"][] = ["Applicant", "Loan", "External credit scores"];

export const FIELDS: FormField[] = [
  { group: "Applicant", name: "SK_ID_CURR", label: "Application ID", required: true },
  { group: "Applicant", name: "DAYS_BIRTH", label: "Age (years)", required: true, years: true },
  { group: "Applicant", name: "AMT_INCOME_TOTAL", label: "Income", required: true },
  { group: "Applicant", name: "DAYS_EMPLOYED", label: "Years in current job", years: true },
  { group: "Applicant", name: "CNT_FAM_MEMBERS", label: "Family members" },
  { group: "Loan", name: "AMT_CREDIT", label: "Loan amount", required: true },
  { group: "Loan", name: "AMT_ANNUITY", label: "Loan instalment" },
  { group: "Loan", name: "AMT_GOODS_PRICE", label: "Price of goods" },
  { group: "External credit scores", name: "EXT_SOURCE_1", label: "External credit score 1 (0 to 1)" },
  { group: "External credit scores", name: "EXT_SOURCE_2", label: "External credit score 2 (0 to 1)" },
  { group: "External credit scores", name: "EXT_SOURCE_3", label: "External credit score 3 (0 to 1)" },
];

/** What a field shows: the officer's edit, otherwise the loaded value. */
export function shown(field: FormField, loaded: Application, edits: Record<string, string>): string {
  if (field.name in edits) return edits[field.name];
  const value = loaded[field.name];
  if (value === null || value === undefined) return "";
  if (!field.years) return String(value);
  return value === UNEMPLOYED ? "" : (-Number(value) / DAYS_PER_YEAR).toFixed(1);
}

/** Only edited fields are converted, so loaded values are sent exactly as they were. */
export function buildApplication(loaded: Application, edits: Record<string, string>): Application {
  const application: Application = { ...loaded };
  for (const field of FIELDS) {
    if (!(field.name in edits)) continue;
    const text = edits[field.name].trim();
    if (text === "") {
      delete application[field.name];
      continue;
    }
    const number = Number(text);
    if (!Number.isFinite(number)) throw new Error(`${field.label} must be a number.`);
    application[field.name] = field.years ? -Math.round(number * DAYS_PER_YEAR) : number;
  }
  const missing = FIELDS.filter((f) => f.required && application[f.name] == null);
  if (missing.length) throw new Error(`Please fill in: ${missing.map((f) => f.label).join(", ")}.`);
  return application;
}
