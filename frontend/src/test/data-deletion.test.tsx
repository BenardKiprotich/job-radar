import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { ConfirmProvider } from "@/components/confirm-dialog";
import { DeleteJobsCard, WipeDataCard } from "@/components/data-deletion";
import { saveSettings } from "@/lib/api";

const json = (body: unknown) =>
  new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });

function setup(ui: React.ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ConfirmProvider>{ui}</ConfirmProvider>
    </QueryClientProvider>,
  );
}

let calls: URL[] = [];

beforeAll(() => {
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
  Element.prototype.scrollIntoView ??= () => {};
});

beforeEach(() => {
  calls = [];
  saveSettings({ baseUrl: "http://api.test", apiKey: "" });
  // The app no longer uses window.confirm: fail loudly if anything calls it.
  vi.stubGlobal("confirm", () => {
    throw new Error("window.confirm must not be used");
  });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: URL, init?: RequestInit) => {
      if (init?.method === "DELETE") {
        calls.push(url);
        const dry = url.searchParams.get("dry_run") === "true";
        return url.pathname.endsWith("/admin/data")
          ? json({
              dry_run: dry,
              scope: "history",
              jobs: 9,
              sightings: 20,
              ingestion_runs: 3,
              ingestion_run_employers: 7,
              decisions: 0,
              employers: 0,
            })
          : json({
              dry_run: dry,
              jobs_matched: 12,
              jobs_deleted: dry ? 0 : 12,
              sightings_deleted: 30,
              decisions_deleted: 0,
            });
      }
      return json({ items: [], total: 0, limit: 100, offset: 0 }); // employers list
    }),
  );
});
afterEach(() => vi.unstubAllGlobals());

describe("DeleteJobsCard", () => {
  it("cannot preview without a filter, and cannot delete before previewing", () => {
    setup(<DeleteJobsCard />);
    expect((screen.getByRole("button", { name: /preview/i }) as HTMLButtonElement).disabled).toBe(
      true,
    );
    expect((screen.getByRole("button", { name: /delete/i }) as HTMLButtonElement).disabled).toBe(
      true,
    );
  });

  it("previews with dry_run, then deletes with confirm=true using the same filters", async () => {
    setup(<DeleteJobsCard />);
    const dates = document.querySelectorAll('input[type="date"]');
    fireEvent.change(dates[1] as HTMLInputElement, { target: { value: "2026-09-30" } });

    fireEvent.click(screen.getByRole("button", { name: /preview/i }));
    await waitFor(() => expect(screen.getByText("jobs to delete")).toBeTruthy());
    expect(calls[0]?.searchParams.get("dry_run")).toBe("true");
    expect(calls[0]?.searchParams.get("confirm")).toBe("false");
    expect(calls[0]?.searchParams.get("to")).toBe("2026-09-30");

    const del = screen.getByRole("button", { name: /delete 12 jobs/i }) as HTMLButtonElement;
    expect(del.disabled).toBe(false);
    fireEvent.click(del);
    // a themed dialog asks first; nothing is deleted until it is confirmed
    const dialog = await screen.findByRole("alertdialog");
    expect(calls).toHaveLength(1);
    fireEvent.click(within(dialog).getByRole("button", { name: /delete 12 jobs/i }));
    await waitFor(() => expect(calls).toHaveLength(2));
    expect(calls[1]?.searchParams.get("dry_run")).toBe("false");
    expect(calls[1]?.searchParams.get("confirm")).toBe("true");
    expect(calls[1]?.searchParams.get("to")).toBe("2026-09-30");
  });

  it("changing a filter discards the preview, so you only delete what you previewed", async () => {
    setup(<DeleteJobsCard />);
    const dates = document.querySelectorAll('input[type="date"]');
    fireEvent.change(dates[0] as HTMLInputElement, { target: { value: "2026-09-01" } });
    fireEvent.click(screen.getByRole("button", { name: /preview/i }));
    await waitFor(() => expect(screen.getByText("jobs to delete")).toBeTruthy());

    fireEvent.change(dates[0] as HTMLInputElement, { target: { value: "2026-08-01" } });
    await waitFor(() => expect(screen.queryByText("jobs to delete")).toBeNull());
    expect((screen.getByRole("button", { name: /delete/i }) as HTMLButtonElement).disabled).toBe(
      true,
    );
  });
});

describe("WipeDataCard", () => {
  it("full reset needs the typed phrase even after a preview", async () => {
    setup(<WipeDataCard />);
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "all" } });
    fireEvent.click(screen.getByRole("button", { name: /preview/i }));
    await waitFor(() => expect(screen.getByText("employers")).toBeTruthy());

    const wipe = screen.getByRole("button", { name: /^wipe$/i }) as HTMLButtonElement;
    expect(wipe.disabled).toBe(true);
    fireEvent.change(screen.getByPlaceholderText("DELETE EVERYTHING"), {
      target: { value: "DELETE EVERYTHING" },
    });
    expect(wipe.disabled).toBe(false);
    fireEvent.click(wipe);
    const dialog = await screen.findByRole("alertdialog");
    fireEvent.click(within(dialog).getByRole("button", { name: /wipe data/i }));
    await waitFor(() => expect(calls).toHaveLength(2));
    expect(calls[1]?.searchParams.get("confirm_text")).toBe("DELETE EVERYTHING");
    expect(calls[1]?.searchParams.get("scope")).toBe("all");
  });
});

describe("confirmation dialog", () => {
  it("cancelling leaves the data alone", async () => {
    setup(<DeleteJobsCard />);
    const dates = document.querySelectorAll('input[type="date"]');
    fireEvent.change(dates[1] as HTMLInputElement, { target: { value: "2026-09-30" } });
    fireEvent.click(screen.getByRole("button", { name: /preview/i }));
    await waitFor(() => expect(screen.getByText("jobs to delete")).toBeTruthy());

    fireEvent.click(screen.getByRole("button", { name: /delete 12 jobs/i }));
    const dialog = await screen.findByRole("alertdialog");
    fireEvent.click(within(dialog).getByRole("button", { name: /cancel/i }));

    await waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull());
    expect(calls).toHaveLength(1); // only the preview ran
  });
});
