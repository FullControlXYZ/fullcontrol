"""Pydantic schemas for the versioned Mesh Studio project document (schema v2).

The JSON representation uses camelCase field names (via alias generator) and
rejects unknown fields (`extra="forbid"`) so typos in saved projects surface
as validation errors instead of being silently ignored.

Schema v2 adds the `morphShape` block for the morph-mesh generator. v1
documents remain valid (schemaVersion 1) and validate unchanged — the new
block is optional and only consumed by the morph-mesh generator.

Project files are data only. Nothing in here is ever executed.
"""

from __future__ import annotations

from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
    )


class GeneratorRef(CamelModel):
    """Identifies which server-side generator produced the toolpath."""

    id: str
    version: int = Field(default=1, ge=1)


class ProfilePoint(CamelModel):
    """One silhouette control point: radius at a fractional height."""

    height_fraction: float = Field(ge=0.0, le=1.0)
    radius_mm: float = Field(gt=0.0, le=500.0)


class Shape(CamelModel):
    height_mm: float = Field(gt=0.0, le=1000.0)
    profile: list[ProfilePoint] = Field(min_length=1)


class Pattern(CamelModel):
    """Ripple pattern applied on top of the silhouette.

    ripples_per_turn = 0 or amplitude_mm = 0 degenerates to a smooth spiral
    (which also produces a warning from diagnostics).
    """

    ripples_per_turn: int = Field(default=0, ge=0, le=2000)
    amplitude_mm: float = Field(default=0.0, ge=0.0, le=100.0)
    phase_offset_deg: float = Field(default=0.0)
    phase_shift_per_turn_deg: float = Field(default=0.0)


class PathParams(CamelModel):
    """Spiral progression and sampling.

    rise_per_turn_mm is deliberately independent of extrusion height: for a
    simple vase-style spiral they are often equal, but mesh designs must be
    free to separate them.
    """

    rise_per_turn_mm: float = Field(gt=0.0, le=50.0)
    start_angle_deg: float = Field(default=0.0)
    segments_per_turn: int = Field(default=96, ge=8, le=20000)
    segments_per_ripple: int = Field(default=6, ge=3, le=200)


class ExtrusionParams(CamelModel):
    width_mm: float = Field(gt=0.0, le=5.0)
    height_mm: float = Field(gt=0.0, le=5.0)
    filament_diameter_mm: float = Field(default=1.75, gt=0.0, le=10.0)
    print_speed_mm_s: float = Field(default=40.0, gt=0.0, le=500.0)
    travel_speed_mm_s: float = Field(default=120.0, gt=0.0, le=1000.0)


# --- Morph-mesh block (schema v2) -------------------------------------------


class SuperformulaShape(CamelModel):
    """Gielis superformula: m lobes, a/b x/y radii, n1/n2/n3 exponents.

    m=4, a=b=1, n1=n2=n3=2 -> circle. m=5, a=b=1, n1=n2=n3=1 -> five-lobed star.
    """

    kind: Literal["superformula"]
    m: float = Field(default=5.0, gt=0.0, le=64.0)
    a: float = Field(default=1.0, gt=0.0, le=500.0)
    b: float = Field(default=1.0, gt=0.0, le=500.0)
    n1: float = Field(default=2.0, gt=0.0, le=100.0)
    n2: float = Field(default=2.0, gt=0.0, le=100.0)
    n3: float = Field(default=2.0, gt=0.0, le=100.0)


class FourierHarmonic(CamelModel):
    """One harmonic of a fourier shape: A_k * sin(k*theta + phi_k)."""

    k: int = Field(ge=1, le=200)
    amplitude_mm: float = Field(ge=-100.0, le=100.0)
    phase_deg: float = Field(default=0.0, ge=-360.0, le=360.0)


class FourierShape(CamelModel):
    """r(theta) = base_radius_mm + sum_k amplitude_mm_k * sin(k*theta + phase_k)."""

    kind: Literal["fourier"]
    base_radius_mm: float = Field(gt=0.0, le=500.0)
    harmonics: list[FourierHarmonic] = Field(default_factory=list, max_length=64)


class PolygonShape(CamelModel):
    """Regular n-gon with circular-arc corner rounding.

    Normalized so the mean radius over a full turn is 1.0; cornerRadiusMm is
    the corner arc radius in those same shape units (mm at unit scale).
    """

    kind: Literal["polygon"]
    sides: int = Field(ge=3, le=64)
    corner_radius_mm: float = Field(default=0.0, ge=0.0, le=50.0)


class ExpressionShape(CamelModel):
    """Star-shaped section defined by a safe expression of the section angle.

    The expression is a radial function r(theta) — see
    services/api/app/geometry/expr.py for the grammar, variables and limits.
    It is evaluated at u=0, t=0, z=0 (the shape is static; u/t/z exist in the
    grammar for the height-modulation and theta-warp layers). Never eval.
    """

    kind: Literal["expression"]
    expression: str = Field(min_length=1, max_length=512)

    @field_validator("expression")
    @classmethod
    def validate_expression_parses(cls, value):
        from app.geometry.expr import Expr
        from app.geometry.shapes import GeometryError
        try:
            Expr(value)
        except GeometryError as exc:
            raise ValueError(f"invalid expression: {exc}") from exc
        return value


ShapeBlock = Annotated[
    Union[SuperformulaShape, FourierShape, PolygonShape, ExpressionShape],
    Field(discriminator="kind"),
]

EasingName = Literal["linear", "smoothstep", "ease_in", "ease_out", "hold"]


class MorphKeyframe(CamelModel):
    """One keyframe of the morph track. The easing stored here governs the
    segment from this keyframe to the next.

    scaleX/scaleY (default 1.0, range [0.1, 3.0]) are applied after the morph:
    the section is stretched along x and y — circles become ellipses.
    """

    height_fraction: float = Field(ge=0.0, le=1.0)
    rotation_deg: float = Field(default=0.0, ge=-3600.0, le=3600.0)
    easing: EasingName = Field(default="smoothstep")
    shape: ShapeBlock
    scale_x: float = Field(default=1.0, ge=0.1, le=3.0)
    scale_y: float = Field(default=1.0, ge=0.1, le=3.0)


class TwistParams(CamelModel):
    per_turn_deg: float = Field(default=0.0, ge=-720.0, le=720.0)


class WobbleParams(CamelModel):
    """Sinusoidal or noise-source wobble, same formula for radial and z wobble:

        sine (default): delta = amplitudeMm * envelope(u) * sin(lobes * theta + perTurnPhaseDeg * turns + phaseDeg)
        noise: delta = amplitudeMm * envelope(u) * (2*fbm(theta, turns, u) - 1)

    where fbm is a fractional-octave seeded value noise over a 3D field. The
    noise path is deterministic given (scale, octaves, seed), so preview and
    export agree. The envelope scales the amplitude with height so oscillations
    fade in/out instead of running uniformly top to bottom
    (constant | taperIn | taperOut | bell | sine).
    """

    amplitude_mm: float = Field(ge=0.0, le=100.0)
    lobes: float = Field(ge=0.0, le=500.0)
    phase_deg: float = Field(default=0.0, ge=-360.0, le=360.0)
    per_turn_phase_deg: float = Field(default=0.0, ge=-360.0, le=360.0)
    envelope: Literal["constant", "taperIn", "taperOut", "bell", "sine"] = "constant"
    source: Literal["sine", "noise"] = "sine"
    scale: float = Field(default=1.0, ge=0.1, le=10.0)
    octaves: int = Field(default=1, ge=1, le=6)
    seed: int = Field(default=0, ge=0)


class HeightModulation(CamelModel):
    """Expression-based z displacement, ADDED to the base z.

    Evaluated per point as dz_mm = f(theta, u, t, z) with theta the world path
    angle (radians), u the height fraction (0..1), t the turn number and z the
    base height in mm. Parsed once per generation; never eval'd. The simple
    zWobble layer stays the fast knob — heightModulation is the power layer.
    """

    expression: str = Field(min_length=1, max_length=512)

    @field_validator("expression")
    @classmethod
    def validate_expression_parses(cls, value):
        from app.geometry.expr import Expr
        from app.geometry.shapes import GeometryError
        try:
            Expr(value)
        except GeometryError as exc:
            raise ValueError(f"invalid heightModulation expression: {exc}") from exc
        return value


class ThetaWarp(CamelModel):
    """Expression-based angle warp, ADDED to the world path angle.

    Evaluated per point as warp_rad = f(theta, u, t, z) with theta the world
    path angle (radians), u the height fraction (0..1), t the turn number and z
    the base height in mm. The nozzle is then placed at theta + warp_rad, which
    shears the toolpath around the section (swirl/shear effects impossible
    with radial wobble alone). Parsed once per generation; never eval'd.
    """

    expression: str = Field(min_length=1, max_length=512)

    @field_validator("expression")
    @classmethod
    def validate_expression_parses(cls, value):
        from app.geometry.expr import Expr
        from app.geometry.shapes import GeometryError
        try:
            Expr(value)
        except GeometryError as exc:
            raise ValueError(f"invalid thetaWarp expression: {exc}") from exc
        return value


class TwistOscillation(CamelModel):
    """Twist oscillation: rotation oscillates along the height.

    oscillation_deg(u) = amplitudeDeg * sin(2*pi*cycles*u + phaseDeg)
    ADDED to the interpolated keyframe rotation and the continuous twist, so
    the section twists/untwists along the height — an organic, non-rigid feel.
    """

    amplitude_deg: float = Field(ge=0.0, le=360.0)
    cycles: float = Field(ge=0.0, le=20.0)
    phase_deg: float = Field(default=0.0, ge=-360.0, le=360.0)


class MorphShape(CamelModel):
    """Morph-mesh definition: keyframes, twist, radial/z wobble."""

    keyframes: list[MorphKeyframe] = Field(min_length=2, max_length=32)
    twist: TwistParams = Field(default_factory=TwistParams)
    radial_wobble: WobbleParams | None = None
    z_wobble: WobbleParams | None = None
    height_modulation: HeightModulation | None = None
    theta_warp: ThetaWarp | None = None
    twist_oscillation: TwistOscillation | None = None
    blend_mode: Literal["radius", "cartesian", "superellipse"] = "radius"
    blend_exponent: float = Field(default=1.0, ge=1.0, le=8.0)

    @model_validator(mode="after")
    def validate_keyframe_track(self):
        fracs = [kf.height_fraction for kf in self.keyframes]
        if fracs[0] != 0.0 or fracs[-1] != 1.0:
            raise ValueError("keyframes must start at heightFraction 0.0 and end at 1.0")
        for i in range(1, len(fracs)):
            if fracs[i] <= fracs[i - 1]:
                raise ValueError("keyframe heightFraction values must be strictly increasing")
        return self


class Project(CamelModel):
    """The editable project document. This is the primary format."""

    schema_version: int = Field(default=2, ge=1, le=2)
    name: str = Field(default="Untitled", max_length=200)
    generator: GeneratorRef
    shape: Shape
    pattern: Pattern = Field(default_factory=Pattern)
    path: PathParams
    extrusion: ExtrusionParams
    printer_profile_id: str | None = None
    notes: str | None = Field(default=None, max_length=5000)
    morph_shape: MorphShape | None = None
