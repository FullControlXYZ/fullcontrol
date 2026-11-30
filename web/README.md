# Mesh Studio Web UI

A browser app for building and exploring Mesh Studio parametric continuous-mesh
designs: a project editor on the left, a 3D toolpath viewport on the right, and
stats + diagnostics below.

- **Dual geometry core (morph-mesh only)**: the frontend never *replaces*
  the server's FullControl-generated toolpath — it shows a local draft while
  you drag (TypeScript mirror of the Python geometry core, same 40 000-point
  draft cap), then the debounced server preview replaces it. The editor edits
  a versioned project document (schema v2, camelCase JSON; v1 documents remain
  valid), the API generates the full-resolution toolpath (via FullControl),
  and the viewport renders the draft or the server payload — with a red banner
  if the two disagree.
- **Data only**: project files are never executed in the browser; generators
  live server-side. The geometry core is pure math (no FullControl, no
  numpy, no I/O) in both languages.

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
| `npm test` | Unit tests for the pure viewport helpers (decimation, color ramp) + the TS geometry core golden-vector tests |
| `npm run preview` | Serve the production build locally |

## UI

- **Presets** (sidebar, above the editor): one-click load of the sample
  projects from `presets/` — spiral-ribbed vase, corrugated vase, fluted
  vase, lampshade specimen, and the three morph-mesh presets (circle-to-star,
  polygon-to-blob-twist, wobble vase). Load one, then edit it in the editor.
- **Editor** (sidebar): design name, generator, morph shape (keyframe
  timeline + shape editors + twist/wobble), silhouette height + control
  points, ripple pattern (ripple-mesh only), path (rise per turn, sampling),
  extrusion (width, height, speed). Edits trigger a synchronous local draft
  (immediate) and a debounced server preview (~300 ms).
- **Morph shape** (sidebar, morph-mesh only): SVG timeline with draggable
  keyframe markers (first/last anchored at 0%/100%), per-keyframe shape
  editors (superformula / fourier / polygon), easing, rotation, twist and
  radial/z wobble controls, and a live top-down section preview at height u
  (the same height as the viewer scrubber).
- **Viewport**: orbit / zoom / pan with the mouse. Toggles: travel moves,
  color-by-height ramp, grid, bounding box. Reset view. Large designs
  (>60,000 points) are stride-decimated client-side; the payload is always
  full-resolution. Ghost rings show the section at each keyframe height;
  the scrubber (bottom) shows the current section at height u.
- **Stats**: turns, point count, extruding/travel length, approximate volume
  and print time, extrusion interruptions.
- **Diagnostics**: hard errors (red, blocking) and warnings (amber) from the
  API, plus the heuristic disclaimer — gap/contact checks are not printability
  verdicts.
- **Export**: `Download G-code` calls the generic debug export (profile
  `null`); non-null/unknown profiles surface the API's 409 detail. Project
  JSON export/import round-trips the schema v2 document (v1 projects import
  unchanged).

## Notes

- There is no client-side router; the production mount is a static `html=True`
  mount. If a router is added later, revisit the mount in
  `services/api/app/main.py` (or use FastAPI's `app.frontend()`).
- The frontend is Phase 1 of the Mesh Studio roadmap (see
  `docs/architecture.md`). Server-side down-sampling, P2S export UI, spline
  silhouettes, and `.3mf` packaging are deferred.
