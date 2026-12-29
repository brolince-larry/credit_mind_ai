import { act, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { forgetLoaded, useLoad } from "./useLoad";

afterEach(forgetLoaded);

function Page({ load }: { load: () => Promise<string> }) {
  const { data } = useLoad(load, "thing");
  return <p>{data ?? "Loading…"}</p>;
}

const answer = (value: string) => vi.fn().mockResolvedValue(value);
const never = () => new Promise<string>(() => {});

describe("pages seen before", () => {
  it("show at once on return, then refresh", async () => {
    const first = render(<Page load={answer("old")} />);
    expect(await screen.findByText("old")).toBeTruthy();
    first.unmount();

    render(<Page load={answer("new")} />);
    expect(screen.getByText("old")).toBeTruthy(); // no waiting
    expect(await screen.findByText("new")).toBeTruthy();
  });

  it("are forgotten at sign-out", async () => {
    const first = render(<Page load={answer("private")} />);
    await screen.findByText("private");
    first.unmount();
    act(forgetLoaded);

    render(<Page load={never} />);
    expect(screen.queryByText("private")).toBeNull();
  });
});
