"""Pure mathematical shape definitions.

Every shape is a star-shaped radial function ``r(theta)`` in "shape units" —
the silhouette profile (design `profile`) scales it into millimetres. A shape
that returns a non-finite or non-positive radius raises GeometryError, which
surfaces as a validation error (never a crash, never a NaN leaking into the
toolpath).

The three supported kinds (the schema tag `kind`):
  - `superformula`: Gielis superformula. Parameters: m (lobes), a (x radius),
    b (y radius), n1, n2, n3 (exponents). m=4, a=b=1, n1=n2=n3=2 -> circle;
    m=5, n1=n2=n3=1, a=b=1 -> five-lobed star.
  - `fourier`: r = R + sum_k A_k * sin(k*theta + phi_k). Parameters:
    baseRadiusMm (R) and harmonics: [{k, amplitudeMm, phaseDeg}]. Signed
    amplitudes are allowed (a negative A_k is a phase flip).
  - `polygon`: regular n-gon with circular-arc corner rounding. Parameters:
    sides (int >= 3) and cornerRadiusMm (>= 0, in shape units). The sharp
    polygon is normalized so its mean radius over a full turn is 1.0; the
    corner radius is then a fraction of that unit (mm at unit scale).

No FullControl, no numpy, no I/O.
"""

from __future__ import annotations

import math
from typing import Callable, Iterable, Mapping


class GeometryError(ValueError):
    """Raised for invalid shape parameters or a non-finite/non-positive radius."""


Shape = Callable[[float], float]


def _check_finite_number(value: object, name: str, context: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise GeometryError(f"{context}: {name} must be a number, got {type(value).__name__}")
    v = float(value)
    if not math.isfinite(v):
        raise GeometryError(f"{context}: {name} must be finite, got {v!r}")
    return v


def superformula(m: float, a: float, b: float, n1: float, n2: float, n3: float) -> Shape:
    """Gielis superformula: r(theta) = (|cos(m*theta/4)/a|^n2 + |sin(m*theta/4)/b|^n3)^(-1/n1)."""
    m = _check_finite_number(m, "m", "superformula")
    a = _check_finite_number(a, "a", "superformula")
    b = _check_finite_number(b, "b", "superformula")
    n1 = _check_finite_number(n1, "n1", "superformula")
    n2 = _check_finite_number(n2, "n2", "superformula")
    n3 = _check_finite_number(n3, "n3", "superformula")
    if m <= 0:
        raise GeometryError(f"superformula: m must be > 0, got {m}")
    if a <= 0:
        raise GeometryError(f"superformula: a must be > 0, got {a}")
    if b <= 0:
        raise GeometryError(f"superformula: b must be > 0, got {b}")
    if n1 <= 0:
        raise GeometryError(f"superformula: n1 must be > 0, got {n1}")
    if n2 <= 0:
        raise GeometryError(f"superformula: n2 must be > 0, got {n2}")
    if n3 <= 0:
        raise GeometryError(f"superformula: n3 must be > 0, got {n3}")

    def radial(theta: float) -> float:
        c = abs(math.cos(m * theta / 4.0) / a) ** n2
        s = abs(math.sin(m * theta / 4.0) / b) ** n3
        val = (c + s) ** (-1.0 / n1)
        if not math.isfinite(val) or val <= 0.0:
            raise GeometryError(f"superformula: non-finite/non-positive radius at theta={theta}")
        return val

    return radial


def fourier(base_radius_mm: float, harmonics: Iterable[Mapping]) -> Shape:
    """r(theta) = base_radius_mm + sum_k amplitudeMm_k * sin(k*theta + phaseDeg_k in rad)."""
    base = _check_finite_number(base_radius_mm, "baseRadiusMm", "fourier")
    if base <= 0:
        raise GeometryError(f"fourier: baseRadiusMm must be > 0, got {base}")

    parsed = []
    for i, h in enumerate(harmonics or []):
        if not isinstance(h, Mapping):
            raise GeometryError(f"fourier: harmonic {i} must be a mapping")
        k = h.get("k")
        if isinstance(k, bool) or not isinstance(k, int) or k < 1:
            raise GeometryError(f"fourier: harmonic {i} k must be an int >= 1, got {k!r}")
        amp = _check_finite_number(h.get("amplitudeMm"), "amplitudeMm", f"fourier harmonic {i}")
        phase = _check_finite_number(h.get("phaseDeg", 0.0), "phaseDeg", f"fourier harmonic {i}")
        parsed.append((float(k), amp, math.radians(phase)))

    def radial(theta: float) -> float:
        r = base
        for k, amp, phase in parsed:
            r += amp * math.sin(k * theta + phase)
        if not math.isfinite(r) or r <= 0.0:
            raise GeometryError(f"fourier: non-finite/non-positive radius at theta={theta}")
        return r

    return radial


def polygon(sides: int, corner_radius_mm: float) -> Shape:
    """Regular n-gon (normalized to mean radius 1.0) with circular-arc corners.

    corner_radius_mm is the corner arc radius in shape units (mm at unit scale).
    Sharp corners (corner_radius_mm = 0) use the plain sharp outline.
    """
    if isinstance(sides, bool) or not isinstance(sides, int) or sides < 3 or sides > 64:
        raise GeometryError(f"polygon: sides must be an int in [3, 64], got {sides!r}")
    rho = _check_finite_number(corner_radius_mm, "cornerRadiusMm", "polygon")
    if rho < 0:
        raise GeometryError(f"polygon: cornerRadiusMm must be >= 0, got {rho}")

    # Sharp regular polygon normalized so mean radius over a full turn is 1.0.
    # Mean over one sector: mean = (sides/2pi) * apothem * int_{-h}^{h} sec(delta) ddelta
    #   where h = pi/sides and int_{-h}^{h} sec(delta) ddelta = 2 * ln(sec(h) + tan(h)).
    half = math.pi / sides
    sec_half = 1.0 / math.cos(half)
    tan_half = math.tan(half)
    mean_sector_integral = 2.0 * math.log(sec_half + tan_half)
    apothem = 2.0 * math.pi / (sides * mean_sector_integral)
    if rho >= apothem:
        raise GeometryError(
            f"polygon: cornerRadiusMm ({rho}) must be smaller than the apothem ({apothem:.4f})"
        )

    # Vertices of the sharp polygon (circumradius = apothem / cos(half)).
    circ_radius = apothem / math.cos(half)
    vertices = [(circ_radius * math.cos(2.0 * math.pi * i / sides), circ_radius * math.sin(2.0 * math.pi * i / sides)) for i in range(sides)]

    pieces = _polygon_outline(vertices, rho, sides)

    def radial(theta: float) -> float:
        dx, dy = math.cos(theta), math.sin(theta)
        best = math.inf
        for piece in pieces:
            s = _ray_piece_intersection(piece, dx, dy)
            if s is not None and s > 0.0 and s < best:
                best = s
        if best is math.inf or not math.isfinite(best) or best <= 0.0:
            raise GeometryError(f"polygon: non-finite/non-positive radius at theta={theta}")
        return best

    return radial


def expression(source: str) -> Shape:
    """Expression shape: compile the expression once, evaluate N times.

    The expression is a star-shaped radial function of the section angle
    (u=0, t=0, z=0 — the shape is static by design; u/t/z exist in the
    grammar for the height-modulation and theta-warp layers, which evaluate
    with the live context). Parsing happens once at construction; evaluation
    raises GeometryError on non-finite or non-positive results (never a NaN
    leaking into the toolpath).
    """
    from .expr import Expr

    compiled = Expr(source)  # raises GeometryError on parse/limit errors

    def radial(theta: float) -> float:
        val = compiled.eval({"theta": theta})
        if not math.isfinite(val) or val <= 0.0:
            raise GeometryError(f"expression: non-finite/non-positive radius at theta={theta}")
        return val

    return radial


def validate_expression_shape(shape: Mapping) -> None:
    """Blocking validation for an expression shape.

    Must parse; must contain no unknown identifiers; must evaluate finite
    and positive at 256 theta samples (u=0). Raises GeometryError naming
    the offending angle — never an uncaught exception.
    """
    from .expr import Expr

    source = shape.get("expression") if isinstance(shape, Mapping) else None
    if not isinstance(source, str) or not source.strip():
        raise GeometryError("expression: expression must be a non-empty string")
    compiled = Expr(source)
    for i in range(256):
        theta = 2.0 * math.pi * i / 256
        try:
            val = compiled.eval({"theta": theta})
        except GeometryError as exc:
            raise GeometryError(f"expression '{source}': evaluation failed at theta={theta:.4f}: {exc}") from exc
        if not math.isfinite(val):
            raise GeometryError(f"expression '{source}': non-finite radius at theta={theta:.4f}")
        if val <= 0.0:
            raise GeometryError(f"expression '{source}': radius must be > 0 at theta={theta:.4f}, got {val!r}")


def _polygon_outline(vertices, rho, sides):
    """Build the closed outline of the (possibly rounded) regular polygon.

    Returns a list of pieces:
      ("seg", (x1, y1), (x2, y2))  — a straight sharp edge
      ("arc", (cx, cy), radius, angle_start, sweep) — a circular corner arc,
        where sweep is the signed angular range (radians, in (-pi, pi]) from
        angle_start.
    """
    n = len(vertices)
    if rho <= 0.0:
        return [("seg", vertices[i], vertices[(i + 1) % n]) for i in range(n)]

    interior_angle = (n - 2) * math.pi / n
    half_angle = interior_angle / 2.0
    tangent_distance = rho / math.tan(half_angle)
    arc_center_distance = rho / math.sin(half_angle)

    # Tangent points and arc centers per vertex (indexed by vertex).
    tangent_in = []
    tangent_out = []
    arc_center = []
    arc_start = []
    arc_sweep = []
    for i in range(n):
        v = vertices[i]
        prev_v = vertices[(i - 1) % n]
        next_v = vertices[(i + 1) % n]

        in_edge = (v[0] - prev_v[0], v[1] - prev_v[1])
        in_len = math.hypot(*in_edge)
        in_dir = (in_edge[0] / in_len, in_edge[1] / in_len)
        out_edge = (next_v[0] - v[0], next_v[1] - v[1])
        out_len = math.hypot(*out_edge)
        out_dir = (out_edge[0] / out_len, out_edge[1] / out_len)

        tangent_in.append((v[0] - in_dir[0] * tangent_distance, v[1] - in_dir[1] * tangent_distance))
        tangent_out.append((v[0] + out_dir[0] * tangent_distance, v[1] + out_dir[1] * tangent_distance))

        # The interior bisector points toward the origin (the polygon is
        # centered at the origin).
        bv = math.hypot(*v)
        bisector = (-v[0] / bv, -v[1] / bv)
        c = (v[0] + bisector[0] * arc_center_distance, v[1] + bisector[1] * arc_center_distance)
        arc_center.append(c)
        a_start = math.atan2(tangent_in[i][1] - c[1], tangent_in[i][0] - c[0])
        a_end = math.atan2(tangent_out[i][1] - c[1], tangent_out[i][0] - c[0])
        sweep = (a_end - a_start) % (2.0 * math.pi)
        if sweep > math.pi:
            sweep -= 2.0 * math.pi
        arc_start.append(a_start)
        arc_sweep.append(sweep)

    pieces = []
    for i in range(n):
        pieces.append(("arc", arc_center[i], rho, arc_start[i], arc_sweep[i]))
        next_i = (i + 1) % n
        pieces.append(("seg", tangent_out[i], tangent_in[next_i]))
    return pieces


def _ray_piece_intersection(piece, dx, dy):
    kind = piece[0]
    if kind == "seg":
        _, (x1, y1), (x2, y2) = piece
        ex, ey = x2 - x1, y2 - y1
        det = dy * ex - dx * ey
        if abs(det) < 1e-15:
            return None
        s = (ex * y1 - ey * x1) / det
        u = (dx * y1 - dy * x1) / det
        if s > 0.0 and -1e-9 <= u <= 1.0 + 1e-9:
            return s
        return None
    # arc
    _, (cx, cy), rho, a_start, sweep = piece
    # Solve |s*d - c|^2 = rho^2 for s.
    b_dot = dx * cx + dy * cy
    cc = cx * cx + cy * cy
    disc = b_dot * b_dot - (cc - rho * rho)
    if disc < 0.0:
        return None
    sqrt_disc = math.sqrt(disc)
    best = None
    for s in (b_dot - sqrt_disc, b_dot + sqrt_disc):
        if s <= 0.0:
            continue
        px, py = s * dx, s * dy
        ang = math.atan2(py - cy, px - cx)
        diff = (ang - a_start) % (2.0 * math.pi)
        # diff in [0, 2pi); sweep may be negative (arc going the other way).
        if sweep >= 0.0:
            if diff <= sweep + 1e-9:
                if best is None or s < best:
                    best = s
        else:
            if diff >= 2.0 * math.pi + sweep - 1e-9:
                if best is None or s < best:
                    best = s
    return best
