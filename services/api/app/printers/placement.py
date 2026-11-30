"""Machine-space placement of generated toolpaths on the build plate.

Generators produce designs around the XY origin with Z measured as the strand
top (material spans ``[z - h, z]``). Printer G-code uses machine coordinates:
the plate's front-left corner is ``(0, 0)``, so a design is centred by
translating its XY bounding-box centre onto the plate centre and lifting Z by
the extrusion height so the first strand rests on the plate.

Bambu Studio (and the P2S start template) work in these machine coordinates
(plate centre ``(128, 128)`` for a 256 mm bed), so centring here is what puts
an imported G-code file in the middle of the plate instead of at the origin.
"""

from __future__ import annotations

#: Bambu Lab P1/X1/A1 series build plate. The P2S profile uses the same 256 mm
#: bed; a printer with a different plate (e.g. A1 mini, 180 mm) must pass its
#: own size to :func:`place_on_bed`.
DEFAULT_BED_MM = (256.0, 256.0)


def place_on_bed(steps: list, bed_mm: tuple[float, float] = DEFAULT_BED_MM,
                 z_lift: float = 0.0) -> None:
    """Translate the design's points in place onto the bed centre.

    ``steps`` is mutated (FullControl Point objects). Only Point steps are
    moved; state/auxiliary steps carry no coordinates.
    """
    pts = [s for s in steps if type(s).__name__ == "Point" and s.x is not None]
    if not pts:
        return
    cx = (min(s.x for s in pts) + max(s.x for s in pts)) / 2.0
    cy = (min(s.y for s in pts) + max(s.y for s in pts)) / 2.0
    dx, dy = bed_mm[0] / 2.0 - cx, bed_mm[1] / 2.0 - cy
    for s in pts:
        s.x += dx
        s.y += dy
        s.z += z_lift
