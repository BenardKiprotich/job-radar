import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { api, ApiError, saveSettings } from "@/lib/api";
import { daysUntil, duration, fmtDay, isoDaysAgo, num } from "@/lib/format";

function mockFetch(response: Response | Error) {
  const fn = vi.fn(async () => {
    if (response instanceof Error) throw response;
    return response;
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("api client", () => {
  beforeEach(() => {
    saveSettings({ baseUrl: "http://api.test/", apiKey: "" });
  });
  afterEach(() => vi.unstubAllGlobals());

  it("builds the URL, drops empty query values and sends no key when unset", async () => {
    const fetchMock = mockFetch(json({ items: [], total: 0, limit: 20, offset: 0 }));
    await api("/api/v1/jobs", {
      query: { q: "java", remote: "", status: undefined, limit: 20, flag: false },
    });

    const [url, init] = fetchMock.mock.calls[0] as unknown as [URL, RequestInit];
    expect(url.toString()).toBe("http://api.test/api/v1/jobs?q=java&limit=20&flag=false");
    expect((init.headers as Record<string, string>)["X-API-Key"]).toBeUndefined();
  });

  it("sends X-API-Key and a JSON body when configured", async () => {
    saveSettings({ baseUrl: "http://api.test", apiKey: " secret " });
    const fetchMock = mockFetch(json({ id: 1 }, 201));
    await api("/api/v1/employers", { method: "POST", body: { name: "Acme" } });

    const [, init] = fetchMock.mock.calls[0] as unknown as [URL, RequestInit];
    const headers = init.headers as Record<string, string>;
    expect(headers["X-API-Key"]).toBe("secret");
    expect(headers["Content-Type"]).toBe("application/json");
    expect(init.method).toBe("POST");
    expect(init.body).toBe('{"name":"Acme"}');
  });

  it("maps the backend error envelope to ApiError", async () => {
    mockFetch(
      json(
        {
          error: {
            code: "VALIDATION_ERROR",
            message: "Request validation failed.",
            request_id: "abc",
            details: [{ loc: "body.slug", message: "bad", type: "x" }],
          },
        },
        422,
      ),
    );
    const err = await api("/api/v1/employers").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 422, code: "VALIDATION_ERROR", requestId: "abc" });
    expect((err as ApiError).details?.[0]?.loc).toBe("body.slug");
  });

  it("returns undefined for 204 responses", async () => {
    mockFetch(new Response(null, { status: 204 }));
    await expect(api("/api/v1/employers/1", { method: "DELETE" })).resolves.toBeUndefined();
  });

  it("explains network/CORS failures", async () => {
    mockFetch(new TypeError("Failed to fetch"));
    const err = await api("/health").catch((e: unknown) => e);
    expect(err).toMatchObject({ status: 0, code: "NETWORK" });
    expect((err as ApiError).message).toContain("JOBRADAR_CORS_ORIGINS");
  });
});

describe("format helpers", () => {
  it("formats numbers and durations", () => {
    expect(num(null)).toBe("—");
    expect(num(1234)).toBe((1234).toLocaleString());
    expect(duration("2026-10-12T06:00:00Z", null)).toBe("running");
    expect(duration("2026-10-12T06:00:00Z", "2026-10-12T06:00:45Z")).toBe("45s");
    expect(duration("2026-10-12T06:00:00Z", "2026-10-12T06:02:05Z")).toBe("2m 5s");
  });

  it("produces UTC ISO timestamps without milliseconds", () => {
    expect(isoDaysAgo(1)).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/);
  });
});

describe("deadline helpers", () => {
  it("shows the calendar day of a UTC-midnight date without timezone drift", () => {
    expect(fmtDay("2026-08-17T00:00:00Z")).toBe("Aug 17, 2026");
    expect(fmtDay(null)).toBe("—");
  });

  it("counts whole days until a deadline", () => {
    const iso = (offset: number) => {
      const d = new Date();
      d.setDate(d.getDate() + offset);
      const pad = (n: number) => String(n).padStart(2, "0");
      return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T00:00:00Z`;
    };
    expect(daysUntil(iso(0))).toBe(0);
    expect(daysUntil(iso(3))).toBe(3);
    expect(daysUntil(iso(-2))).toBe(-2);
    expect(daysUntil(null)).toBeNull();
  });
});

describe("default API address", () => {
  it("follows the host that served the page, so a phone reaches the laptop", async () => {
    vi.resetModules();
    localStorage.clear();
    vi.stubGlobal("location", { protocol: "http:", hostname: "10.206.136.66" });
    const mod = await import("@/lib/api");
    expect(mod.getSettings().baseUrl).toBe("http://10.206.136.66:8000");
    vi.unstubAllGlobals();
  });

  it("a saved address wins", async () => {
    vi.resetModules();
    localStorage.setItem(
      "jobradar:settings",
      JSON.stringify({ baseUrl: "http://example.test:9000" }),
    );
    const mod = await import("@/lib/api");
    expect(mod.getSettings().baseUrl).toBe("http://example.test:9000");
    localStorage.clear();
  });
});
