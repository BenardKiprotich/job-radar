import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { StalePostingsCard } from "@/components/stale-postings";
import { saveSettings } from "@/lib/api";

const json = (body: unknown) =>
  new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });

let puts: unknown[] = [];

beforeEach(() => {
  puts = [];
  saveSettings({ baseUrl: "http://api.test", apiKey: "" });
  let current = 60;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (_url: URL, init?: RequestInit) => {
      if (init?.method === "PUT") {
        const body = JSON.parse(String(init.body)) as { max_undated_age_days: number | null };
        puts.push(body.max_undated_age_days);
        current = body.max_undated_age_days ?? 60;
      }
      return json({
        max_undated_age_days: current,
        default_max_undated_age_days: 60,
        is_default: current === 60,
        hidden_jobs: current === 0 ? 0 : 52,
      });
    }),
  );
});
afterEach(() => vi.unstubAllGlobals());

function setup() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <StalePostingsCard />
    </QueryClientProvider>,
  );
}

describe("StalePostingsCard", () => {
  it("shows the current limit and how many postings it hides", async () => {
    setup();
    await waitFor(() => expect(screen.getByText(/52 open postings are hidden/)).toBeTruthy());
    expect(screen.getByRole("button", { name: "2 months" }).getAttribute("aria-pressed")).toBe(
      "true",
    );
  });

  it("a preset saves immediately", async () => {
    setup();
    await waitFor(() => screen.getByRole("button", { name: "3 months" }));
    fireEvent.click(screen.getByRole("button", { name: "3 months" }));
    await waitFor(() => expect(puts).toEqual([90]));
  });

  it("a custom value is validated and saved; Off turns the limit off", async () => {
    setup();
    const input = (await screen.findByRole("spinbutton")) as HTMLInputElement;
    const save = screen.getByRole("button", { name: "Save" }) as HTMLButtonElement;
    expect(save.disabled).toBe(true); // unchanged

    fireEvent.change(input, { target: { value: "-5" } });
    expect(save.disabled).toBe(true);
    fireEvent.change(input, { target: { value: "45" } });
    expect(save.disabled).toBe(false);
    fireEvent.click(save);
    await waitFor(() => expect(puts).toEqual([45]));

    fireEvent.click(screen.getByRole("button", { name: "Off" }));
    await waitFor(() => expect(puts).toEqual([45, 0]));
    await waitFor(() => expect(screen.getByText(/Limit is off/)).toBeTruthy());
  });

  it("offers a reset to the default once overridden", async () => {
    setup();
    fireEvent.click(await screen.findByRole("button", { name: "30 days" }));
    const reset = await screen.findByRole("button", { name: /Reset to default \(60 days\)/ });
    fireEvent.click(reset);
    await waitFor(() => expect(puts).toEqual([30, null]));
  });
});
