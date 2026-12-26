import type { Choice, Factor, Role, Status } from "./api";

export const ROLE_TEXT: Record<Role, string> = {
  officer: "Loan officer", finance: "Finance officer", collections: "Collections officer",
  auditor: "Auditor, read only", admin: "Administrator",
};

export const DECISION_TEXT: Record<Choice, string> = { approve: "Approved", decline: "Declined", refer: "Referred" };

export const STATUS_TEXT: Record<Status, string> = {
  needs_review: "Needs review",
  no_policy_issues: "No policy issues found",
};

export const percent = (value: number) => `${(value * 100).toFixed(1)}%`;

export const when = (iso: string) => new Date(iso).toLocaleString();

export function factorValue({ feature, value }: Factor): string {
  if (value === null) return "not provided";
  if (typeof value === "string") return value;
  const number = feature.startsWith("DAYS_") ? Math.abs(value) : value;
  return number.toLocaleString(undefined, { maximumFractionDigits: 2 });
}

// money is whole cents everywhere; people read and type shillings
export const money = (cents: number) =>
  `KSh ${(cents / 100).toLocaleString("en-KE", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export const toCents = (shillings: string) => Math.round(Number(shillings) * 100);
