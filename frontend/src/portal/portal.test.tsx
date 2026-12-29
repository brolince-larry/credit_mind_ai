import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createPortalApi, type Me, type MyLoan } from "./api";
import Portal from "./Portal";
import { forgetLoaded } from "../useLoad";

afterEach(forgetLoaded);

const me: Me = {
  name: "Amina Otieno", phone: "2547*****678", verified: false, mpesa: { enabled: true, simulated: true },
  assistant: "off",
  loans: [{ id: "l1", product_name: "Phone", total: 1_989_000, paid: 0, balance: 1_989_000, arrears: 0, next_due: { due: "2026-02-01", amount: 331_400 }, status: "active" }],
  offers: [{ id: "o1", expires_on: "2026-02-01", accepted: false, product_name: "Solar", principal: 500_000, deposit: 0, instalment: 90_000, frequency: "monthly", months: 6, total_repayable: 540_000, interest: 40_000, fee: 0 }],
  products: { example: true, products: [] },
};
const loan: MyLoan = { product_name: "Phone", total_repayable: 1_989_000, paid: 0, balance: 1_989_000, arrears: 0, status: "active", next_due: { due: "2026-02-01", amount: 331_400 }, payments: [], instalments: [], request: null };

describe("customer app", () => {
  it("signs in with a code sent to the phone", async () => {
    const api = createPortalApi();
    api.me = vi.fn().mockRejectedValueOnce(new Error("Sign in.")).mockResolvedValue(me);
    api.sendCode = vi.fn().mockResolvedValue(undefined);
    api.signIn = vi.fn().mockResolvedValue(undefined);
    render(<Portal api={api} />);
    await userEvent.type(await screen.findByLabelText("Your phone number"), "0712345678");
    await userEvent.click(screen.getByRole("button", { name: "Send me a code" }));
    expect(screen.getByText(/If this number is registered/)).toBeTruthy();
    await userEvent.type(screen.getByLabelText("Code"), "123456");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(api.signIn).toHaveBeenCalledWith("0712345678", "123456");
    expect(await screen.findByText("Hello, Amina")).toBeTruthy();
    expect(screen.getByText(/ID has not been checked/)).toBeTruthy();
  });

  it("pays the next instalment and accepts an offer", async () => {
    const api = createPortalApi();
    api.me = vi.fn().mockResolvedValue(me);
    api.loan = vi.fn().mockResolvedValue(loan);
    api.pay = vi.fn().mockResolvedValue(undefined);
    api.accept = vi.fn().mockResolvedValue(undefined);
    render(<Portal api={api} />);
    await userEvent.click(await screen.findByRole("button", { name: "View and pay" }));
    await userEvent.click(await screen.findByRole("button", { name: "Pay KSh 3,314.00" }));
    expect(api.pay).toHaveBeenCalledWith("l1", 331_400);
    await userEvent.click(screen.getByRole("button", { name: "← My loans" }));
    await userEvent.click(await screen.findByRole("button", { name: "Offers (1)" }));
    await userEvent.click(screen.getByRole("button", { name: "Accept offer" }));
    expect(api.accept).not.toHaveBeenCalled(); // it asks first
    await userEvent.click(screen.getByRole("button", { name: "Yes, accept" }));
    expect(api.accept).toHaveBeenCalledWith("o1");
    expect(screen.queryByRole("button", { name: "Help" })).toBeNull(); // the assistant is off
  });

  it("answers a question on the help tab", async () => {
    const api = createPortalApi();
    api.me = vi.fn().mockResolvedValue({ ...me, assistant: "gemini" });
    api.ask = vi.fn().mockResolvedValue({ answer: "On 1 February." });
    render(<Portal api={api} />);
    await userEvent.click(await screen.findByRole("button", { name: "Help" }));
    expect(screen.getByText(/Google's AI/)).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "When is my next payment?" }));
    expect(api.ask).toHaveBeenCalledWith("When is my next payment?");
    expect(await screen.findByText("On 1 February.")).toBeTruthy();
  });
});
