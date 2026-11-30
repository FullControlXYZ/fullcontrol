# Mesh Studio Web UI

A browser app for building and exploring Mesh Studio parametric continuous-mesh
designs: a project editor on the left, a 3D toolpath viewport on the right, and
stats + diagnostics below.

- **Single source of truth for geometry**: the frontend never generates
  geometry itself. The editor edits a versioned project document (schema v1,
  camelCase JSON), the API generates the toolpath (via FullControl), and the
  viewport renders the API's preview payload.
- **Data only**: project files are never executed in the browser; generators
  live server-side.

## Development

Terminal 1 (API, port 8100):

```bash
uv venv .venv
uv pip install --python .venv/bin/python -e services/api
cd services/api && ../../.venv/bin/uvicorn app.main:app --port 8100
```

Terminal 2 (frontend, port 5173):

```bash
cd web
npm install
npm run dev
```

Open http://localhost:5173 — Vite proxies `/api` and `/health` to the API on
8100, so no CORS configuration is needed.

## Production (single process)

```bash
cd web && npm install && npm run build
cd services/api && ../../.venv/bin/uvicorn app.main:app --port 8100
```

Open http://127.0.0.1:8100/ — FastAPI serves the built frontend from `web/dist`
and the API from the same process.

## Commands

| Command | What it does |
| --- | --- |
| `npm run dev` | Vite dev server (port 5173, proxies `/api` to 8100) |
| `npm run build` | Type-check (`tsc --noEmit`) + production build to `web/dist` |
| `npm test` | Unit tests for the pure viewport helpers (decimation, color ramp) |
| `npm run preview` | Serve the production build locally |

## UI

- **Presets** (sidebar, above the editor): one-click load of the sample
  projects from `presets/` — spiral-ribbed vase, corrugated vase, fluted
  vase, and the lampshade specimen. Load one, then edit it in the editor.
- **Editor** (sidebar): design name, generator, silhouette height + control
  points, ripple pattern, path (rise per turn, sampling), extrusion (width,
  height, speed). Live-previewing: edits trigger a debounced preview.
- **Viewport**: orbit / zoom / pan with the mouse. Toggles: travel moves,
  color-by-height ramp, grid, bounding box. Reset view. Large designs
  (>60,000 points) are stride-decimated client-side; the payload is always
  full-resolution.
- **Stats**: turns, point count, extruding/travel length, approximate volume
  and print time, extrusion interruptions.
- **Diagnostics**: hard errors (red, blocking) and warnings (amber) from the
  API, plus the heuristic disclaimer — gap/contact checks are not printability
  verdicts.
- **Export**: `Download G-code` calls the generic debug export (profile
  `null`); non-null/unknown profiles surface the API's 409 detail. Project
  JSON export/import round-trips the schema v1 document.

## Notes

- There is no client-side router; the production mount is a static `html=True`
  mount. If a router is added later, revisit the mount in
  `services/api/app/main.py` (or use FastAPI's `app.frontend()`).
- The frontend is Phase 1 of the Mesh Studio roadmap (see
  `docs/architecture.md`). Server-side down-sampling, P2S export UI, spline
  silhouettes, and `.3mf` packaging are deferred.
