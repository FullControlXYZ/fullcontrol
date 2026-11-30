/**
 * Wobble helpers (TypeScript mirror of services/api/app/geometry/wobble.py).
 *
 * Radial wobble and z wobble use the same sinusoidal formula (deterministic,
 * seeded by nothing — the formula is fully determined by the project document):
 *
 *   delta = amplitudeMm * envelope(u) * sin(lobes * theta + perTurnPhaseDeg * turns + phaseDeg)
 *
 * where theta is the world path angle (radians), turns is the continuous
 * turn coordinate and u is the height fraction (0 at the bottom, 1 at the top).
 * The envelope (constant | taperIn | taperOut | bell | sine) scales the
 * amplitude with height so oscillations fade in/out instead of running
 * uniformly top to bottom.
 *
 * A seeded value-noise utility is provided for future non-sinusoidal generators;
 * it is deterministic across runs and platforms (pure 32-bit integer math) and
 * takes the seed explicitly from its caller.
 * No `Math.random()` anywhere in this package.
 */

const ENVELOPES = ["constant", "taperIn", "taperOut", "bell", "sine"] as const;

/**
 * Envelope factor in [0, 1] applied to the wobble amplitude at height u.
 * constant: 1.0 (uniform) | taperIn: smoothstep(u) | taperOut: smoothstep(1-u)
 * bell: sin(pi*u) — peaks mid-height | sine: (1 + sin(2*pi*u)) / 2 — peaks at u=0.25
 */
export function envelopeAt(kind: string, u: number): number {
  const clamped = Math.max(0.0, Math.min(1.0, u));
  switch (kind) {
    case "constant": return 1.0;
    case "taperIn": return smoothstep(clamped);
    case "taperOut": return smoothstep(1.0 - clamped);
    case "bell": return Math.sin(Math.PI * clamped);
    case "sine": return (1.0 + Math.sin(2.0 * Math.PI * clamped)) / 2.0;
    default:
      throw new Error(`unknown envelope kind '${kind}' (expected one of ${ENVELOPES.join(", ")})`);
  }
}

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

function deltaWithEnvelope(
  amplitudeMm: number,
  lobes: number,
  perTurnPhaseDeg: number,
  phaseDeg: number,
  theta: number,
  turns: number,
  u: number | undefined,
  envelope: string,
): number {
  if (envelope === "constant") {
    return wobbleDelta(amplitudeMm, lobes, perTurnPhaseDeg, phaseDeg, theta, turns);
  }
  if (u === undefined) {
    throw new Error(`envelope '${envelope}' requires u (height fraction)`);
  }
  return wobbleDelta(amplitudeMm * envelopeAt(envelope, u), lobes, perTurnPhaseDeg, phaseDeg, theta, turns);
}

/** Radial wobble in mm (world-space). */
export function radialWobbleDr(
  amplitudeMm: number,
  lobes: number,
  perTurnPhaseDeg: number,
  phaseDeg: number,
  theta: number,
  turns: number,
  u?: number,
  envelope: string = "constant",
  source: string = "sine",
  scale: number = 1.0,
  octaves: number = 1,
  seed: number = 0,
): number {
  if (source === "noise") return noiseWobbleDelta(amplitudeMm, scale, octaves, seed, theta, turns, u, envelope);
  if (source !== "sine") throw new Error(`unknown wobble source '${source}' (expected sine | noise)`);
  return deltaWithEnvelope(amplitudeMm, lobes, perTurnPhaseDeg, phaseDeg, theta, turns, u, envelope);
}

/** Z wobble in mm (world-space). */
export function zWobbleDz(
  amplitudeMm: number,
  lobes: number,
  perTurnPhaseDeg: number,
  phaseDeg: number,
  theta: number,
  turns: number,
  u?: number,
  envelope: string = "constant",
  source: string = "sine",
  scale: number = 1.0,
  octaves: number = 1,
  seed: number = 0,
): number {
  if (source === "noise") return noiseWobbleDelta(amplitudeMm, scale, octaves, seed, theta, turns, u, envelope);
  if (source !== "sine") throw new Error(`unknown wobble source '${source}' (expected sine | noise)`);
  return deltaWithEnvelope(amplitudeMm, lobes, perTurnPhaseDeg, phaseDeg, theta, turns, u, envelope);
}

function noiseWobbleDelta(
  amplitudeMm: number,
  scale: number,
  octaves: number,
  seed: number,
  theta: number,
  turns: number,
  u: number | undefined,
  envelope: string,
): number {
  let eff: number;
  if (envelope === "constant") {
    eff = amplitudeMm;
  } else {
    if (u === undefined) throw new Error(`envelope '${envelope}' requires u (height fraction)`);
    eff = amplitudeMm * envelopeAt(envelope, u);
  }
  const n = fbmNoise(scale, octaves, seed, theta, turns, u ?? 0.0);
  return eff * (2.0 * n - 1.0);
}

function fbmNoise(scale: number, octaves: number, seed: number, theta: number, turns: number, u: number): number {
  let n = 0.0;
  let amp = 1.0;
  let total = 0.0;
  let freq = 1.0;
  for (let i = 0; i < octaves; i++) {
    n += amp * seededValueNoise3d(theta * scale * freq, turns * scale * freq, u * scale, seed);
    total += amp;
    amp *= 0.5;
    freq *= 2.0;
  }
  return n / total;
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
