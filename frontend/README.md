# Job Radar: web app

The browser front end for Job Radar (React, TanStack Start, Tailwind). It talks to the Job Radar
REST API in `../backend`. For installing and using the whole application see the
[top-level README](../README.md) and the [page-by-page guide](../docs/GUIDE.md).

## Run it

```sh
npm install        # or: bun install
npm run dev        # http://localhost:3000
```

The API must be running (default `http://localhost:8000`). The page uses the same computer's port
8000 unless you say otherwise, which is also what makes it work from a phone on your network.

## Configuration

* `VITE_API_BASE_URL`: the API address, no trailing slash. Copy `.env.example` to
  `.env.development` and set it, or leave it unset. It can also be changed per browser under
  **Settings → Connection**.
* The API must list this site's address in `JOBRADAR_CORS_ORIGINS` (ports 3000, 5173 and 8080 on
  localhost are allowed by default).
* An API key entered in Settings is stored in this browser only. Do not treat it as a secret on a
  shared computer.

## Checks

```sh
npm run lint
npx tsc --noEmit
npm test           # Vitest
npm run build
```

## Layout

```
src/routes/       one file per page (Overview, My hunt, Tracker, Assistant, Jobs, ...)
src/components/   shared UI (app shell, cards, tables, dialogs)
src/lib/          API client and types, formatting helpers
src/test/         component tests
```

The project was started with [Lovable](https://lovable.dev) and is now maintained as ordinary
code in this repository.
