import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, describe, expect, it } from "vitest";

import { TimeInput } from "./TimeInput";

const PROBLEM = "Type it as 2030-01-10 12:00.";

function Form({ start }: { start: string | null }) {
  const [value, setValue] = useState(start);
  return (
    <form>
      <TimeInput
        label="Discharge commenced"
        value={value}
        hint="YYYY-MM-DD HH:MM"
        onChange={setValue}
      />
      <output>{value ?? "none"}</output>
      <button
        type="button"
        onClick={() => {
          setValue("2030-01-10T00:00");
        }}
      >
        Reset
      </button>
    </form>
  );
}

const box = () => screen.getByLabelText<HTMLInputElement>("Discharge commenced");

async function retype(text: string) {
  await userEvent.clear(box());
  await userEvent.type(box(), text);
  await userEvent.tab();
}

afterEach(cleanup);

describe("TimeInput", () => {
  it("reports a complete time and clears an empty one", async () => {
    render(<Form start="2030-01-12T00:00" />);

    await retype("2030-01-12 05:30");
    expect(screen.getByRole("status")).toHaveTextContent("2030-01-12T05:30");

    await userEvent.clear(box());
    await userEvent.tab();
    expect(screen.getByRole("status")).toHaveTextContent("none");
  });

  it.each(["12/01/2030 5pm", "2030-02-30 00:00", "soon"])(
    "keeps a form from being sent while it shows %s",
    async (text) => {
      render(<Form start="2030-01-12T00:00" />);

      await retype(text);

      expect(screen.getByText(PROBLEM)).toBeInTheDocument();
      expect(box()).toBeInvalid();
      expect(box().form?.checkValidity()).toBe(false);
      expect(screen.getByRole("status")).toHaveTextContent("2030-01-12T00:00");
    },
  );

  it("forgets a mistyped time when the value changes elsewhere", async () => {
    render(<Form start="2030-01-12T00:00" />);
    await retype("soon");

    await userEvent.click(screen.getByRole("button", { name: "Reset" }));

    expect(box()).toHaveValue("2030-01-10 00:00");
    expect(box().form?.checkValidity()).toBe(true);
    expect(screen.getByText("YYYY-MM-DD HH:MM")).toBeInTheDocument();
  });
});
