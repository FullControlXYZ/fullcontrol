"""Pure geometry core for Mesh Studio morph-mesh designs.

This package is deliberately dependency-free: no FullControl, no numpy, no
framework, no I/O. It operates on plain dict designs (see pipeline.generate_points)
and produces plain point lists. It is the single definition of the geometry
math; the TypeScript mirror in web/src/lib/geometry implements the exact same
algorithm and is proven equivalent by the shared golden vectors in
tests/fixtures/golden.
"""

from .shapes import GeometryError, expression, fourier, polygon, superformula, validate_expression_shape
from .section import align_start_angle, resample_arc_length, sample
from .morph import easing_fn, evaluate_track, morph
from .twist import apply_rotation, continuous_twist_deg
from .wobble import radial_wobble_dr, seeded_value_noise_2d, seeded_value_noise_3d, z_wobble_dz
from .pipeline import generate_points, section_points

__all__ = [
    "GeometryError",
    "expression",
    "validate_expression_shape",
    "fourier",
    "polygon",
    "superformula",
    "align_start_angle",
    "resample_arc_length",
    "sample",
    "easing_fn",
    "evaluate_track",
    "morph",
    "apply_rotation",
    "continuous_twist_deg",
    "radial_wobble_dr",
    "z_wobble_dz",
    "seeded_value_noise_2d",
    "seeded_value_noise_3d",
    "generate_points",
    "section_points",
]
