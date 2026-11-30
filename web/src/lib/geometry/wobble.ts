/**
 * Wobble helpers (TypeScript mirror of services/api/app/geometry/wobble.py).
 *
 * Radial wobble and z wobble use the same sinusoidal formula (deterministic,
 * seeded by nothing — the formula is fully determined by the project document):
 *
 *   dr / dz = amplitudeMm * sin(lobes * theta + perTurnPhaseDeg * turns + phaseDeg)
 *
 * where theta is the world path angle (radians) and turns is the continuous
 * turn coordinate. A seeded value-noise utility is provided for future
 * non-sinusoidal generators; it is deterministic across runs and platforms
 * (pure 32-bit integer math) and takes the seed explicitly from its caller.
 * No `Math.random()` anywhere in this package.
 */

function wobbleDelta(
  amplitudeMm: number,
  lobes: number,
  perTurnPhaseDeg: number,
  phaseDeg: number,
  theta: number,
  turns: number,
): number {
  return amplitudeMm * Math.sin(lobes * theta + (perTurnPhaseDeg * Math.PI) / 180.0 * turns + (phaseDeg * Math.PI) / 180.0);
}

/** Radial wobble in mm (world-space). */
export function radialWobbleDr(
  amplitudeMm: number,
  lobes: number,
  perTurnPhaseDeg: number,
  phaseDeg: number,
  theta: number,
  turns: number,
): number {
  return wobbleDelta(amplitudeMm, lobes, perTurnPhaseDeg, phaseDeg, theta, turns);
}

/** Z wobble in mm (world-space). */
export function zWobbleDz(
  amplitudeMm: number,
  lobes: number,
  perTurnPhaseDeg: number,
  phaseDeg: number,
  theta: number,
  turns: number,
): number {
  return wobbleDelta(amplitudeMm, lobes, perTurnPhaseDeg, phaseDeg, theta, turns);
}

/** Deterministic 32-bit hash of a 2D integer lattice coordinate. */
function hash2d(ix: number, iy: number, seed: number): number {
  let h = (ix * 374761393 + iy * 668265263 + seed * 1442695041) % 2 ** 32;
  if (h < 0) h += 2 ** 32;
  h = (h ^ (h >>> 13)) >>> 0;
  h = Math.imul(h, 1274126177) >>> 0;
  h = (h ^ (h >>> 16)) >>> 0;
  return h;
}

/** Deterministic 32-bit hash of a 3D integer lattice coordinate. */
function hash3d(ix: number, iy: number, iz: number, seed: number): number {
  let h = (ix * 374761393 + iy * 668265263 + iz * 2246822519 + seed * 1442695041) % 2 ** 32;
  if (h < 0) h += 2 ** 32;
  h = (h ^ (h >>> 13)) >>> 0;
  h = Math.imul(h, 1274126177) >>> 0;
  h = (h ^ (h >>> 16)) >>> 0;
  return h;
}

function smoothstep(t: number): number {
  return t * t * (3.0 - 2.0 * t);
}

/** Deterministic 2D value noise in [0, 1] (bilinear with smoothstep). */
export function seededValueNoise2d(x: number, y: number, seed: number): number {
  if (!Number.isFinite(x) || !Number.isFinite(y)) {
    throw new Error("seeded_value_noise_2d: coordinates must be finite");
  }
  const seed32 = seed >>> 0;
  const ix = Math.floor(x);
  const iy = Math.floor(y);
  const fx = x - ix;
  const fy = y - iy;
  const u = smoothstep(fx);
  const v = smoothstep(fy);

  const corner = (dx: number, dy: number): number => hash2d(ix + dx, iy + dy, seed32) / 4294967296.0;

  return (
    (corner(0, 0) + (corner(1, 0) - corner(0, 0)) * u) * (1.0 - v)
    + (corner(0, 1) + (corner(1, 1) - corner(0, 1)) * u) * v
  );
}

/** Deterministic 3D value noise in [0, 1] (trilinear with smoothstep). */
export function seededValueNoise3d(x: number, y: number, z: number, seed: number): number {
  if (!(Number.isFinite(x) && Number.isFinite(y) && Number.isFinite(z))) {
    throw new Error("seeded_value_noise_3d: coordinates must be finite");
  }
  const seed32 = seed >>> 0;
  const ix = Math.floor(x);
  const iy = Math.floor(y);
  const iz = Math.floor(z);
  const fx = x - ix;
  const fy = y - iy;
  const fz = z - iz;
  const u = smoothstep(fx);
  const v = smoothstep(fy);
  const w = smoothstep(fz);

  const corner = (dx: number, dy: number, dz: number): number => hash3d(ix + dx, iy + dy, iz + dz, seed32) / 4294967296.0;

  return (
    (corner(0, 0, 0) + (corner(1, 0, 0) - corner(0, 0, 0)) * u) * (1.0 - v) * (1.0 - w)
    + (corner(0, 1, 0) + (corner(1, 1, 0) - corner(0, 1, 0)) * u) * v * (1.0 - w)
    + (corner(0, 0, 1) + (corner(1, 0, 1) - corner(0, 0, 1)) * u) * (1.0 - v) * w
    + (corner(0, 1, 1) + (corner(1, 1, 1) - corner(0, 1, 1)) * u) * v * w
  );
}
