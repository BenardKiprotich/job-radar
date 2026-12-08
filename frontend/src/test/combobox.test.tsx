import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeAll, describe, expect, it, vi } from "vitest";

import { Combobox } from "@/components/combobox";

const OPTIONS = [
  { value: "1", label: "Absa Bank Kenya" },
  { value: "2", label: "Co-operative Bank of Kenya" },
  { value: "3", label: "Safaricom" },
];

beforeAll(() => {
  // cmdk and Radix popovers use browser APIs jsdom does not implement.
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
  Element.prototype.scrollIntoView ??= () => {};
});

function setup(value = "") {
  const onChange = vi.fn();
  render(<Combobox value={value} onChange={onChange} options={OPTIONS} allLabel="All employers" />);
  return onChange;
}

describe("Combobox", () => {
  it("shows the selected label, or the 'all' label when nothing is selected", () => {
    setup("3");
    expect(screen.getByRole("combobox").textContent).toContain("Safaricom");
  });

  it("opens, lists everything including the 'all' option, and selects on click", () => {
    const onChange = setup();
    expect(screen.getByRole("combobox").textContent).toContain("All employers");
    fireEvent.click(screen.getByRole("combobox"));
    const list = screen.getByRole("listbox");
    expect(within(list).getAllByRole("option")).toHaveLength(4);
    fireEvent.click(within(list).getByText("Safaricom"));
    expect(onChange).toHaveBeenCalledWith("3");
  });

  it("narrows by 'contains' (not fuzzy) while typing", () => {
    setup();
    fireEvent.click(screen.getByRole("combobox"));
    fireEvent.change(screen.getByPlaceholderText("Search…"), { target: { value: "ab" } });
    const labels = within(screen.getByRole("listbox"))
      .getAllByRole("option")
      .map((o) => o.textContent);
    expect(labels).toEqual(["Absa Bank Kenya"]);
  });

  it("choosing the 'all' option clears the selection", () => {
    const onChange = setup("1");
    fireEvent.click(screen.getByRole("combobox"));
    fireEvent.click(within(screen.getByRole("listbox")).getByText("All employers"));
    expect(onChange).toHaveBeenCalledWith("");
  });
});
