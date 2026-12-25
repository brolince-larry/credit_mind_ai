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

export interface User {
  username: string;
  role: "officer" | "auditor";
}

export type Application = Record<string, number | string | null>;

// The session lives in a cookie that page scripts cannot read; the browser sends it for us.
export function createApi(onSignedOut: () => void = () => {}) {
  async function request<T>(path: string, method = "GET", body?: unknown): Promise<T> {
    let response: Response;
    try {
      response = await fetch(path, {
        method,
        headers: { "X-CreditMind": "1", "Content-Type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
    } catch {
      throw new Error("Cannot reach the server.");
    }
    if (response.ok) return (response.status === 204 ? undefined : await response.json()) as T;

    // a 401 while signing in is a wrong password; anywhere else the session has ended
    if (response.status === 401 && !(path === "/v1/session" && method === "POST")) onSignedOut();
    const detail = await response.json().then((data) => data.detail, () => null);
    if (Array.isArray(detail)) {
      throw new Error(detail.map((p) => `${p.field}: ${p.problem}`).join("; "));
    }
    throw new Error(typeof detail === "string" ? detail : `The server returned an error (${response.status}).`);
  }

  const record = (id: string) => `/v1/assessments/${encodeURIComponent(id)}`;

  return {
    session: () => request<User>("/v1/session"),
    signIn: (username: string, password: string) => request<User>("/v1/session", "POST", { username, password }),
    signOut: () => request<void>("/v1/session", "DELETE"),
    assess: (application: Application) => request<{ assessment_id: string }>("/v1/assessments", "POST", application),
    read: (id: string) => request<AssessmentRecord>(record(id)),
    recent: () => request<Summary[]>("/v1/assessments?limit=50"),
    decide: (id: string, decision: Choice, reason: string) =>
      request<Decision>(`${record(id)}/decisions`, "POST", { decision, reason }),
  };
}

export type Api = ReturnType<typeof createApi>;
