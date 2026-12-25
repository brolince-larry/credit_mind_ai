import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { createApi, type AssessmentRecord } from "./api";
import AssessmentView from "./components/AssessmentView";

const record: AssessmentRecord = {
  id: "abc", created_at: "2026-01-02T10:00:00Z", created_by: "alice", application_id: 7,
  model_version: "m@1", policy_version: "p-1", decisions: [],
  result: {
    status: "needs_review",
    model: { probability_of_default: 0.406, calibrated: true },
    warnings: ["Model score is unreliable: too few external credit scores."],
    checks: [{ check: "model_risk", status: "review", message: "Model probability of default: 40.6%", limit: 0.2 }],
    explanation: {
      increases_risk: [{ feature: "EXT_SOURCE_3", label: "External credit score 3", value: null, contribution: 0.8 }],
      reduces_risk: [{ feature: "AGE_YEARS", label: "Age in years", value: 25.9, contribution: -0.3 }],
    },
  },
};

const reply = (status: number, body: unknown) =>
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: status < 300, status, json: async () => body }));

afterEach(() => vi.unstubAllGlobals());

describe("assessment view", () => {
  it("shows the score, warnings, checks and factors", () => {
    render(<AssessmentView record={record} onDecide={vi.fn()} />);
    expect(screen.getByText("40.6%")).toBeTruthy();
    expect(screen.getByText("Needs review")).toBeTruthy();
    expect(screen.getByText(/unreliable/)).toBeTruthy();
    expect(screen.getByText("! Review")).toBeTruthy();
    expect(screen.getByText("not provided")).toBeTruthy();
  });

  it("will not record a decision without a reason", async () => {
    const onDecide = vi.fn().mockResolvedValue(undefined);
    render(<AssessmentView record={record} onDecide={onDecide} />);
    await userEvent.click(screen.getByLabelText("Refer"));
    await userEvent.click(screen.getByRole("button", { name: "Record decision" }));
    expect(onDecide).not.toHaveBeenCalled();

    await userEvent.type(screen.getByLabelText("Reason"), "  Check payslips ");
    await userEvent.click(screen.getByRole("button", { name: "Record decision" }));
    expect(onDecide).toHaveBeenCalledWith("refer", "Check payslips");
  });
});

describe("server errors", () => {
  it("names the rejected field", async () => {
    reply(422, { detail: [{ field: "AMT_CREDIT", problem: "too small" }] });
    await expect(createApi().assess({})).rejects.toThrow("AMT_CREDIT: too small");
  });

  it("keeps a user with a wrong password on the sign-in screen", async () => {
    reply(401, { detail: "Wrong name or password." });
    render(<App />);
    await userEvent.type(screen.getByLabelText("Name"), "alice");
    await userEvent.type(screen.getByLabelText("Password"), "wrong");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Wrong name or password.")).toBeTruthy();
    expect(screen.queryByText("Sign out")).toBeNull();
  });
});

describe("sessions and roles", () => {
  // answers each request by "METHOD path"
  const serve = (routes: Record<string, [number, unknown]>) =>
    vi.stubGlobal("fetch", vi.fn(async (path: string, init: RequestInit) => {
      const [status, body] = routes[`${init.method} ${path}`];
      return { ok: status < 300, status, json: async () => body };
    }));
  const auditor: [number, unknown] = [200, { username: "audrey", role: "auditor" }];

  it("restores a session, and offers an auditor no way to assess", async () => {
    serve({ "GET /v1/session": auditor });
    render(<App />);
    expect(await screen.findByText("audrey (auditor)")).toBeTruthy();
    expect(screen.queryByText("New assessment")).toBeNull();
    expect(screen.getByText(/read-only/)).toBeTruthy();
  });

  it("offers no decision form without permission", () => {
    render(<AssessmentView record={record} />);
    expect(screen.queryByRole("button", { name: "Record decision" })).toBeNull();
  });

  it("returns to sign-in when the session has ended", async () => {
    serve({ "GET /v1/session": auditor, "GET /v1/assessments?limit=50": [401, { detail: "Sign in." }] });
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "Recent" }));
    expect(await screen.findByRole("button", { name: "Sign in" })).toBeTruthy();
    expect(screen.queryByText("audrey (auditor)")).toBeNull();
  });
});
