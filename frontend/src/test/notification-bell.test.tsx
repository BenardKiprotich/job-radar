import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { ConfirmProvider } from "@/components/confirm-dialog";
import { NotificationBell } from "@/components/notification-bell";
import { saveSettings } from "@/lib/api";

vi.mock("@tanstack/react-router", () => ({ useNavigate: () => vi.fn() }));

const note = (id: number, read: boolean) => ({
  id,
  kind: "matches",
  title: `2 new matches (${id})`,
  body: "82 · Java Developer — KCB",
  link: "/hunt",
  created_at: new Date().toISOString(),
  read,
});

let marked: unknown[] = [];

beforeAll(() => saveSettings({ baseUrl: "http://api.test", apiKey: "" }));
beforeEach(() => {
  marked = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: URL, init?: RequestInit) => {
      const path = new URL(url).pathname;
      if (path === "/api/v1/notifications/read") {
        marked.push(JSON.parse(String(init?.body)));
        return Response.json({ unread: 0, items: [note(2, true), note(1, true)] });
      }
      return Response.json({ unread: 2, items: [note(2, false), note(1, false)] });
    }),
  );
});
afterEach(() => vi.unstubAllGlobals());

function setup() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ConfirmProvider>
        <NotificationBell />
      </ConfirmProvider>
    </QueryClientProvider>,
  );
}

describe("NotificationBell", () => {
  it("shows the unread count and lists the notifications", async () => {
    setup();
    const bell = await screen.findByRole("button", { name: /2 unread/i });
    fireEvent.click(bell);
    expect(await screen.findByText("2 new matches (2)")).toBeTruthy();
    expect(screen.getByText("2 new matches (1)")).toBeTruthy();
  });

  it("marks everything read in one call", async () => {
    setup();
    fireEvent.click(await screen.findByRole("button", { name: /2 unread/i }));
    fireEvent.click(await screen.findByRole("button", { name: /mark all read/i }));
    await waitFor(() => expect(marked).toEqual([{}]));
    await waitFor(() =>
      expect(screen.getByRole("button", { name: /^notifications$/i })).toBeTruthy(),
    );
  });

  it("asks before clearing the list", async () => {
    setup();
    fireEvent.click(await screen.findByRole("button", { name: /2 unread/i }));
    fireEvent.click(await screen.findByRole("button", { name: /clear all notifications/i }));
    expect(await screen.findByRole("alertdialog")).toBeTruthy();
  });
});
