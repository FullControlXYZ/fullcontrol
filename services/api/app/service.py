"""Request orchestration: the single pipeline shared by preview and export.

    project JSON -> generator -> FullControl steps -> preview / gcode

Preview and export always derive from the same generated steps; there is no
separate JavaScript-side geometry implementation.
"""

from __future__ import annotations

from app.fullcontrol_adapter import steps_to_gcode, steps_to_preview
from app.generators import Generator, get_generator
from app.generators.common import GenerationError
from app.printers.bambu_p2s.configuration import SUPPORTED_CONFIG
from app.printers.bambu_p2s.job_builder import build_p2s_job
from app.printers.placement import DEFAULT_BED_MM, place_on_bed
from app.schemas.project import Project
from app.validation.diagnostics import compute_stats, post_checks, validate_project

#: The only profile with an assembled printer job; `None` keeps the generic
#: debug export. Real printer profiles arrive in Phase 5 and must pass the
#: documented validation sequence before being listed here.
_P2S_PROFILE_ID = SUPPORTED_CONFIG["id"]


def build_preview(project: Project, resolution: str = "full") -> dict:
    """Generate the preview payload, or an error-only payload if validation fails."""
    errors, warnings = validate_project(project)
    generator = _resolve_generator(project, errors)
    if errors or generator is None:
        return _empty_preview(errors, warnings)

    try:
        steps = generator.generate(project, resolution=resolution)
    except GenerationError as exc:
        return _empty_preview(errors + exc.errors, warnings)

    payload = steps_to_preview(steps)
    stats = compute_stats(payload["paths"], project)
    payload["generator"] = {"id": generator.id, "version": generator.version}
    payload["stats"] = stats
    payload["diagnostics"] = post_checks(project, payload["paths"], stats)
    return payload


def export_gcode(project: Project) -> tuple[str | None, dict, int]:
    """Returns (gcode_or_None, diagnostics, http_status). Export is blocked on
    any hard error, unknown generator, or unvalidated printer profile.

    A validated printer profile returns the assembled machine job (official
    start/end templates around the generated body); `None` keeps the
    printer-independent debug export, which has no heating or homing and is
    not directly printable.
    """
    if project.printer_profile_id == _P2S_PROFILE_ID:
        job, diagnostics = build_p2s_job(project)
        return job, diagnostics, 200 if job is not None else 409

    errors, warnings = validate_project(project)
    generator = _resolve_generator(project, errors)

    if project.printer_profile_id is not None:
        errors.append(
            f"unknown printer profile '{project.printer_profile_id}'; export requires a "
            "profile that has passed the documented printer-validation sequence"
        )

    if errors or generator is None:
        return None, {"errors": errors, "warnings": warnings}, 409

    try:
        steps = generator.generate(project)
        # Place the design on the bed in machine coordinates: imported G-code
        # is shown by the slicer exactly where the coordinates put it, so an
        # uncentred design appears at (0, 0) instead of the plate centre.
        place_on_bed(steps, DEFAULT_BED_MM, project.extrusion.height_mm)
        gcode = steps_to_gcode(steps, project.name)
    except GenerationError as exc:
        return None, {"errors": errors + exc.errors, "warnings": warnings}, 409

    diagnostics = {
        "errors": [],
        "warnings": warnings + [
            "generic preview profile only: printer-specific G-code requires a validated "
            "profile (Phase 5); inspect this file before attempting any print"
        ],
    }
    return gcode, diagnostics, 200


def _resolve_generator(project: Project, errors: list[str]) -> Generator | None:
    generator = get_generator(project.generator.id)
    if generator is None:
        errors.append(f"unknown generator id '{project.generator.id}'")
        return None
    if generator.version != project.generator.version:
        errors.append(
            f"generator '{project.generator.id}' supports version {generator.version}, "
            f"project requests version {project.generator.version}"
        )
        return None
    gen_errors = generator.validate(project)
    if gen_errors:
        errors.extend(gen_errors)
        return None
    return generator


def _empty_preview(errors: list[str], warnings: list[str]) -> dict:
    return {
        "schemaVersion": 1,
        "generator": None,
        "paths": [],
        "boundingBox": None,
        "stats": None,
        "diagnostics": {"errors": errors, "warnings": warnings, "heuristics": []},
    }
