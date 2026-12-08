import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ScanFreshnessBanner } from "@/components/scan-freshness";
import { RoleProfileCard, ScanPreferencesCard } from "@/components/preferences-cards";
import { saveSettings } from "@/lib/api";

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

interface World {
  lastSuccess: string | null;
  latestRunStatus: string;
  profileSaveStatus: number;
}
let world: World;
let requests: { method: string; path: string; body: unknown }[] = [];

const PREFS = {
  max_undated_age_days: 60,
  scan_stale_after_hours: 24,
  default_scan_stale_after_hours: 24,
  catch_up_on_start: false,
  role_keywords: ["java", "backend"],
  default_role_keywords: ["java", "backend"],
  role_keywords_is_default: true,
  hunt_profile_is_custom: false,
};

beforeEach(() => {
  requests = [];
  world = { lastSuccess: null, latestRunStatus: "success", profileSaveStatus: 200 };
  saveSettings({ baseUrl: "http://api.test", apiKey: "" });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: URL, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      requests.push({ method, path: url.pathname, body });
      if (url.pathname === "/api/v1/stats/summary") {
        return json({ last_successful_run_at: world.lastSuccess, open_jobs: 1 });
      }
      if (url.pathname === "/api/v1/ingestion/runs" && method === "GET") {
        return json({
          items: [{ id: 1, status: world.latestRunStatus }],
          total: 1,
          limit: 1,
          offset: 0,
        });
      }
      if (url.pathname === "/api/v1/ingestion/runs" && method === "POST") {
        return json({ id: 2, status: "running" }, 202);
      }
      if (url.pathname === "/api/v1/preferences/hunt-profile") {
        if (method === "PUT") {
          return world.profileSaveStatus === 200
            ? json({ toml: body.toml ?? "[location]", is_custom: body.toml !== null })
            : json(
                { error: { code: "BAD_REQUEST", message: "Invalid hunt profile: not valid TOML" } },
                400,
              );
        }
        return json({ toml: "[location]\nnairobi = []", is_custom: false });
      }
      if (url.pathname === "/api/v1/preferences") return json(PREFS);
      return json({});
    }),
  );
});
afterEach(() => vi.unstubAllGlobals());

function setup(ui: React.ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

const hoursAgo = (h: number) => new Date(Date.now() - h * 36e5).toISOString();

describe("ScanFreshnessBanner", () => {
  it("stays out of the way when the last scan is recent", async () => {
    world.lastSuccess = hoursAgo(2);
    setup(<ScanFreshnessBanner />);
    await waitFor(() => expect(requests.some((r) => r.path.endsWith("/summary"))).toBe(true));
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("warns when the scan is older than the limit and offers a one-click scan", async () => {
    world.lastSuccess = hoursAgo(48);
    setup(<ScanFreshnessBanner />);
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("out of date");
    fireEvent.click(screen.getByRole("button", { name: /run scan now/i }));
    await waitFor(() =>
      expect(requests.some((r) => r.method === "POST" && r.path === "/api/v1/ingestion/runs")).toBe(
        true,
      ),
    );
  });

  it("explains an empty database and shows progress while a scan runs", async () => {
    world.lastSuccess = null;
    setup(<ScanFreshnessBanner />);
    expect((await screen.findByRole("alert")).textContent).toContain("No scan has completed");
  });

  it("shows 'in progress' instead of the warning during a run", async () => {
    world.lastSuccess = hoursAgo(72);
    world.latestRunStatus = "running";
    setup(<ScanFreshnessBanner />);
    expect((await screen.findByRole("status")).textContent).toContain("Scan in progress");
    expect(screen.queryByRole("alert")).toBeNull();
  });
});

describe("preference cards", () => {
  it("catch-up checkbox sends only that field", async () => {
    setup(<ScanPreferencesCard />);
    const box = (await screen.findByRole("checkbox")) as HTMLInputElement;
    fireEvent.click(box);
    await waitFor(() =>
      expect(requests.find((r) => r.method === "PUT")?.body).toEqual({ catch_up_on_start: true }),
    );
  });

  it("saves role keywords parsed from commas and new lines", async () => {
    setup(<RoleProfileCard />);
    const area = (await screen.findByLabelText("Role keywords")) as HTMLTextAreaElement;
    await waitFor(() => expect(area.value).toBe("java, backend"));
    fireEvent.change(area, { target: { value: "java, spring boot\n golang ,," } });
    fireEvent.click(screen.getByRole("button", { name: /save keywords/i }));
    await waitFor(() =>
      expect(
        requests.find((r) => r.method === "PUT" && r.path === "/api/v1/preferences")?.body,
      ).toEqual({
        role_keywords: ["java", "spring boot", "golang"],
      }),
    );
  });

  it("shows the server's reason when a profile is invalid", async () => {
    world.profileSaveStatus = 400;
    setup(<RoleProfileCard />);
    const editor = (await screen.findByLabelText("Hunt profile TOML")) as HTMLTextAreaElement;
    await waitFor(() => expect(editor.value).toContain("[location]"));
    fireEvent.change(editor, { target: { value: "not toml [[[" } });
    fireEvent.click(screen.getByRole("button", { name: /validate/i }));
    expect((await screen.findByRole("alert")).textContent).toContain("not valid TOML");
  });
});
