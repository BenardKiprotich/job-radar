import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApplicationsExport } from "@/components/applications-export";
import { saveSettings } from "@/lib/api";

const pdf = () =>
  new Response(new Blob(["%PDF-1.4 test"], { type: "application/pdf" }), {
    status: 200,
    headers: {
      "Content-Type": "application/pdf",
      "Content-Disposition": 'attachment; filename="job-applications-2026-11-10.pdf"',
    },
  });
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

let requests: { url: URL; init: RequestInit | undefined }[] = [];
let respond: (url: URL, init?: RequestInit) => Response;
let saved: string[] = [];

function setup() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ApplicationsExport />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  requests = [];
  saved = [];
  saveSettings({ baseUrl: "http://api.test", apiKey: "" });
  respond = (url) => (url.pathname.endsWith(".pdf") ? pdf() : json({}));
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: URL, init?: RequestInit) => {
      requests.push({ url, init });
      return respond(url, init);
    }),
  );
  URL.createObjectURL = vi.fn(() => "blob:test");
  URL.revokeObjectURL = vi.fn();
  // jsdom cannot navigate: record the file name a download would use instead.
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
    this: HTMLAnchorElement,
  ) {
    saved.push(this.download);
  });
});
afterEach(() => vi.restoreAllMocks());

describe("ApplicationsExport", () => {
  it("downloads the PDF for the chosen stage, named by the server", async () => {
    setup();
    fireEvent.change(screen.getByLabelText("Which applications to export"), {
      target: { value: "interview" },
    });
    fireEvent.click(screen.getByRole("button", { name: /export pdf/i }));
    await waitFor(() => expect(saved).toEqual(["job-applications-2026-11-10.pdf"]));
    const get = requests.find((r) => r.url.pathname === "/api/v1/hunt/applications.pdf");
    expect(get?.url.searchParams.get("stage")).toBe("interview");
    expect(get?.init?.method).toBe("GET");
  });

  it("exports every application when no stage is chosen", async () => {
    setup();
    fireEvent.click(screen.getByRole("button", { name: /export pdf/i }));
    await waitFor(() => expect(saved).toHaveLength(1));
    expect(requests[0]?.url.searchParams.has("stage")).toBe(false);
  });

  it("emails the PDF to the typed address and closes the dialog", async () => {
    respond = () => json({ sent_to: "me@example.com", attachment: "a.pdf", applications: 4 });
    setup();
    fireEvent.click(screen.getByRole("button", { name: /email pdf/i }));
    const dialog = await screen.findByRole("dialog", { name: /email your applications/i });
    fireEvent.change(screen.getByPlaceholderText(/notification address/i), {
      target: { value: "me@example.com" },
    });
    fireEvent.change(screen.getByPlaceholderText(/words to put above/i), {
      target: { value: "My list so far" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^send$/i }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(dialog).not.toBeNull();
    const post = requests.find((r) => r.url.pathname === "/api/v1/hunt/applications/email");
    expect(post?.init?.method).toBe("POST");
    expect(JSON.parse(String(post?.init?.body))).toEqual({
      to: "me@example.com",
      message: "My list so far",
      stage: null,
    });
  });

  it("leaves the address empty to use the notification address, and sends the chosen stage", async () => {
    respond = () => json({ sent_to: "alerts@example.com", attachment: "a.pdf", applications: 1 });
    setup();
    fireEvent.change(screen.getByLabelText("Which applications to export"), {
      target: { value: "offer" },
    });
    fireEvent.click(screen.getByRole("button", { name: /email pdf/i }));
    await screen.findByRole("dialog");
    fireEvent.click(screen.getByRole("button", { name: /^send$/i }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    const post = requests.find((r) => r.url.pathname.endsWith("/applications/email"));
    expect(JSON.parse(String(post?.init?.body))).toEqual({
      to: null,
      message: null,
      stage: "offer",
    });
  });

  it("keeps the dialog open when the server refuses, so nothing is lost", async () => {
    respond = () =>
      json(
        { error: { code: "BAD_REQUEST", message: "E-mail is not set up", request_id: "r" } },
        400,
      );
    setup();
    fireEvent.click(screen.getByRole("button", { name: /email pdf/i }));
    await screen.findByRole("dialog");
    fireEvent.change(screen.getByPlaceholderText(/notification address/i), {
      target: { value: "me@example.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^send$/i }));
    await waitFor(() =>
      expect(requests.some((r) => r.url.pathname.endsWith("/applications/email"))).toBe(true),
    );
    await waitFor(() => expect(screen.getByRole("button", { name: /^send$/i })).not.toBeDisabled());
    expect(screen.getByRole("dialog")).toBeTruthy();
  });
});
