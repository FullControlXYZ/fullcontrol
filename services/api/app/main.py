"""Mesh Studio API.

Endpoints:
    GET  /health              liveness
    GET  /api/generators      registered generator ids/versions
    GET  /api/printers        validated printer profiles selectable for export
    GET  /api/presets         list of available preset projects (data only)
    GET  /api/presets/{id}    a preset project document (data only, validated)
    POST /api/preview         project JSON -> toolpath preview payload
    POST /api/export/gcode    project JSON -> G-code (generic debug or printer job)

If web/dist exists (a built frontend), it is served at / as the last route,
so the API wins. Dev flow uses the Vite dev server on port 5173 instead.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app import service
from app.generators import list_generators
from app.printers import list_printers
from app.printers.bambu_p2s.configuration import SUPPORTED_CONFIG
from app.schemas.project import Project

app = FastAPI(
    title="Mesh Studio API",
    version="0.1.0",
    description="Parametric continuous-mesh toolpath generation built on FullControl.",
)

# Local development only (Vite dev server). Tighten before any deployment.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

REPO_ROOT = Path(__file__).resolve().parents[3]
PRESETS_DIR = REPO_ROOT / "presets"
WEB_DIST = REPO_ROOT / "web" / "dist"

#: Preset ids are filename stems; anything outside this shape never touches the
#: filesystem. The path-containment check below is defense in depth.
_PRESET_ID_RE = re.compile(r"^[a-z0-9_-]+$")


def _load_preset(preset_id: str) -> dict:
    """Load a preset project by id, validated through the Project model.

    Presets are data only — they are never executed. Unknown or invalid
    presets yield 404 (never a stack trace, never a partial payload).
    """
    if not _PRESET_ID_RE.fullmatch(preset_id):
        raise HTTPException(status_code=404, detail="unknown preset")

    try:
        path = (PRESETS_DIR / f"{preset_id}.json").resolve()
        path.relative_to(PRESETS_DIR.resolve())
    except ValueError:
        raise HTTPException(status_code=404, detail="unknown preset")

    if not path.is_file():
        raise HTTPException(status_code=404, detail="unknown preset")

    try:
        project = Project.model_validate(json.loads(path.read_text()))
    except Exception:
        raise HTTPException(status_code=404, detail="unknown preset")

    return project.model_dump(mode="json", by_alias=True)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/generators")
def generators() -> list[dict]:
    return list_generators()


@app.get("/api/printers")
def printers() -> list[dict]:
    """Validated printer profiles; selecting one produces a machine job."""
    return list_printers()


@app.get("/api/presets")
def presets() -> list[dict]:
    """List available presets (id, name, description, generator id)."""
    out: list[dict] = []
    if not PRESETS_DIR.is_dir():
        return out
    for path in sorted(PRESETS_DIR.glob("*.json")):
        try:
            project = Project.model_validate(json.loads(path.read_text()))
        except Exception:
            continue  # invalid preset files are skipped, never served
        out.append({
            "id": path.stem,
            "name": project.name,
            "description": project.notes,
            "generatorId": project.generator.id,
        })
    return out


@app.get("/api/presets/{preset_id}")
def preset(preset_id: str) -> dict:
    return _load_preset(preset_id)


@app.post("/api/preview")
def preview(
    project: Project,
    resolution: Literal["full", "draft"] = Query(default="full"),
) -> dict:
    """Project JSON -> toolpath preview payload.

    `resolution=draft` caps the generated points at the same budget the
    TypeScript core uses (40k) — for interaction while dragging controls.
    The default `full` is unchanged. The request contract is additive:
    the body is still the raw Project document.
    """
    return service.build_preview(project, resolution=resolution)


@app.post("/api/export/gcode")
def export_gcode(project: Project) -> Response:
    gcode, diagnostics, status = service.export_gcode(project)
    if status != 200:
        raise HTTPException(status_code=status, detail=diagnostics)
    is_printer_job = project.printer_profile_id == SUPPORTED_CONFIG["id"]
    filename = "mesh-studio-p2s.gcode" if is_printer_job else "mesh-studio-preview-generic.gcode"
    warning = "p2s-statically-checked" if is_printer_job else "generic-preview-profile"
    return Response(
        content=gcode,
        media_type="text/plain; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Validation-Warning": warning,
        },
    )


# Serve the built frontend at / when it exists. Mounted LAST so the API
# routes above win. No SPA fallback: there is no client-side router today.
if WEB_DIST.is_dir():
    app.mount("/", StaticFiles(directory=str(WEB_DIST), html=True), name="web")
