import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { HowToApply, PreviousApplicationNote } from "@/components/how-to-apply";
import { saveSettings } from "@/lib/api";

let notifyTo: string | null = null;

beforeAll(() => saveSettings({ baseUrl: "http://api.test", apiKey: "" }));
beforeEach(() => {
  notifyTo = null;
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => Response.json({ notify_email_to: notifyTo })),
  );
});
afterEach(() => vi.unstubAllGlobals());

const wrap = (ui: ReactNode) => (
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    {ui}
  </QueryClientProvider>
);

describe("HowToApply", () => {
  it("shows the address and subject and builds the compose links from them", () => {
    render(
      wrap(<HowToApply email="jobs@bank.example" subject="AI-IE/IID/2026" title="AI Engineer" />),
    );

    expect(screen.getByText("jobs@bank.example")).toBeInTheDocument();
    expect(screen.getByText("AI-IE/IID/2026")).toBeInTheDocument();
    const gmail = screen.getByRole("link", { name: /open in gmail/i });
    expect(gmail.getAttribute("href")).toContain("to=jobs%40bank.example");
    expect(gmail.getAttribute("href")).toContain("su=AI-IE%2FIID%2F2026");
    expect(screen.getByRole("button", { name: /copy subject/i })).toBeInTheDocument();
  });

  it("falls back to a plain subject when the posting names none", () => {
    render(wrap(<HowToApply email="hr@x.example" subject={null} title="Data Engineer" />));

    expect(screen.queryByRole("button", { name: /copy subject/i })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /open in gmail/i }).getAttribute("href")).toContain(
      "su=Application%3A%20Data%20Engineer",
    );
  });

  it("opens the draft in your own Gmail account when your alert address is a Gmail one", async () => {
    notifyTo = "me@gmail.com";
    render(wrap(<HowToApply email="hr@x.example" subject="Ref 1" title="Engineer" />));

    await waitFor(() =>
      expect(screen.getByRole("link", { name: /open in gmail/i }).getAttribute("href")).toContain(
        "authuser=me%40gmail.com",
      ),
    );
    expect(screen.getByText(/Opens Gmail as me@gmail.com/)).toBeInTheDocument();
  });
});

describe("PreviousApplicationNote", () => {
  it("says what happened to the earlier application", () => {
    render(
      <PreviousApplicationNote
        prior={{
          title: "Principal Software Engineer",
          stage: "rejected",
          applied_on: "2026-10-01",
          updated_on: "2026-10-10",
        }}
      />,
    );

    const note = screen.getByRole("note");
    expect(note).toHaveTextContent("Principal Software Engineer");
    expect(note).toHaveTextContent("on Oct 1");
    expect(note).toHaveTextContent("were rejected on Oct 10");
  });
});
