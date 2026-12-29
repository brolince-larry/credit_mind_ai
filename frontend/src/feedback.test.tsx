import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { clearToasts, Toaster, useConfirm, withFeedback, type Question } from "./feedback";

afterEach(() => act(clearToasts));

describe("messages after an action", () => {
  const make = (pay: () => Promise<void>) => withFeedback({ pay }, { pay: "Payment recorded." });

  it("says when it worked", async () => {
    render(<Toaster />);
    await act(() => make(async () => {}).pay());
    expect(screen.getByText("Payment recorded.")).toBeTruthy();
  });

  it("says what went wrong, passes the error on, and can be closed", async () => {
    render(<Toaster />);
    const api = make(async () => { throw new Error("That reference is already used."); });
    await act(() => expect(api.pay()).rejects.toThrow("already used"));
    expect(screen.getByText("That reference is already used.")).toBeTruthy();
    expect(screen.queryByText("Payment recorded.")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Close message" }));
    expect(screen.queryByText("That reference is already used.")).toBeNull();
  });
});

function Asker({ question, onAnswer }: { question: Question; onAnswer: (answer: string | null) => void }) {
  const [ask, dialog] = useConfirm();
  return <>{dialog}<button type="button" onClick={async () => onAnswer(await ask(question))}>Start</button></>;
}

describe("asking first", () => {
  const question = { title: "Reverse this payment?", message: "It stays on record.", action: "Yes, reverse" };

  it("answers nothing when cancelled", async () => {
    const onAnswer = vi.fn();
    render(<Asker question={question} onAnswer={onAnswer} />);
    await userEvent.click(screen.getByRole("button", { name: "Start" }));
    expect(document.activeElement?.textContent).toBe("Cancel"); // Enter does no harm
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onAnswer).toHaveBeenCalledWith(null);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("will not go ahead without the reason it asks for", async () => {
    const onAnswer = vi.fn();
    render(<Asker question={{ ...question, reason: "Why?" }} onAnswer={onAnswer} />);
    await userEvent.click(screen.getByRole("button", { name: "Start" }));
    await userEvent.type(screen.getByLabelText("Why?"), "   ");
    await userEvent.click(screen.getByRole("button", { name: "Yes, reverse" }));
    expect(onAnswer).not.toHaveBeenCalled();
    await userEvent.type(screen.getByLabelText("Why?"), "Wrong loan ");
    await userEvent.click(screen.getByRole("button", { name: "Yes, reverse" }));
    expect(onAnswer).toHaveBeenCalledWith("Wrong loan");
  });
});
