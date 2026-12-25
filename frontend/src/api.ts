export type Status = "needs_review" | "no_policy_issues";
export type Choice = "approve" | "decline" | "refer";

export interface Factor {
  feature: string;
  label: string;
  value: number | string | null;
  contribution: number;
}

export interface Check {
  check: string;
  status: "pass" | "review" | "cannot_assess";
  message: string;
  limit: number;
}

export interface Result {
  model: { probability_of_default: number; calibrated: boolean } | null;
  explanation?: { increases_risk: Factor[]; reduces_risk: Factor[] } | null;
  checks: Check[];
  warnings: string[];
  status: Status;
}

export interface Decision {
  created_at: string;
  decided_by: string;
  decision: Choice;
  reason: string;
}

export interface AssessmentRecord {
  id: string;
  created_at: string;
  created_by: string;
  application_id: number;
  model_version: string;
  policy_version: string;
  result: Result;
  decisions: Decision[];
}

export interface Summary {
  id: string;
  created_at: string;
  created_by: string;
  application_id: number;
  status: Status;
  probability: number | null;
  decision: Choice | null;
}

export type Application = Record<string, number | string | null>;

export function createApi(key: string) {
  async function request<T>(path: string, body?: unknown): Promise<T> {
    let response: Response;
    try {
      response = await fetch(path, {
        method: body === undefined ? "GET" : "POST",
        headers: { "X-API-Key": key, "Content-Type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
    } catch {
      throw new Error("Cannot reach the server.");
    }
    if (response.ok) return response.json() as Promise<T>;

    if (response.status === 401) throw new Error("That API key was not accepted.");
    const detail = await response.json().then((data) => data.detail, () => null);
    if (Array.isArray(detail)) {
      throw new Error(detail.map((p) => `${p.field}: ${p.problem}`).join("; "));
    }
    throw new Error(typeof detail === "string" ? detail : `The server returned an error (${response.status}).`);
  }

  return {
    checkKey: () => request<unknown>("/v1/fields"),
    assess: (application: Application) => request<{ assessment_id: string }>("/v1/assessments", application),
    read: (id: string) => request<AssessmentRecord>(`/v1/assessments/${encodeURIComponent(id)}`),
    recent: () => request<Summary[]>("/v1/assessments?limit=50"),
    decide: (id: string, decision: Choice, reason: string) =>
      request<Decision>(`/v1/assessments/${encodeURIComponent(id)}/decisions`, { decision, reason }),
  };
}

export type Api = ReturnType<typeof createApi>;
