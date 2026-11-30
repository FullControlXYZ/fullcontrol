/**
 * Point generation (TypeScript mirror of services/api/app/geometry/pipeline.py).
 *
 * Pure function of the design document. No FullControl, no numpy, no I/O.
 *
 * Model (same structure as the ripple-mesh generator):
 *   - turn coordinate t_turn in [0, total_turns], theta = 2*pi*t_turn + startAngle
 *   - height fraction u = t_turn / total_turns, z = u * heightMm
 *   - keyframe track at u gives the interpolated section (radial fn + rotationDeg)
 *   - rotation_total_deg = keyframe rotation + twistPerTurnDeg * t_turn
 *   - phi = theta - rotation_total_deg (section angle)
 *   - r = R(z) * section_r(phi)  [silhouette scale envelope, linear interp]
 *   - r += radial wobble (mm, world-space, function of theta and t_turn)
 *   - z_out = z + z wobble (mm, world-space)
 *
 * `resolution="draft"` caps the point count at DRAFT_MAX_POINTS (the same cap
 * the Python core uses); the viewer decimates further for rendering.
 */

import { Expr } from "./expr.ts";
import { KeyframeTrack, type KeyframeRecord } from "./morph.ts";
import { GeometryError } from "./shapes.ts";
import { continuousTwistDeg } from "./twist.ts";
import { radialWobbleDr, zWobbleDz } from "./wobble.ts";

export type Point3 = [number, number, number];

export interface WobbleDesign {
  amplitudeMm: number;
  lobes: number;
  phaseDeg?: number;
  perTurnPhaseDeg?: number;
  envelope?: string;
  source?: string;
  scale?: number;
  octaves?: number;
  seed?: number;
}

export interface HeightModulationDesign {
  expression: string;
}

export interface ThetaWarpDesign {
  expression: string;
}

export interface TwistOscillationDesign {
  amplitudeDeg: number;
  cycles: number;
  phaseDeg: number;
}

export interface ProfilePointDesign {
  heightFraction: number;
  radiusMm: number;
}

export interface MorphDesign {
  heightMm: number;
  profile: ProfilePointDesign[];
  risePerTurnMm: number;
  startAngleDeg?: number;
  segmentsPerTurn?: number;
  keyframes: KeyframeRecord[];
  twistPerTurnDeg?: number;
  radialWobble?: WobbleDesign | null;
  zWobble?: WobbleDesign | null;
  heightModulation?: HeightModulationDesign | null;
  thetaWarp?: ThetaWarpDesign | null;
  twistOscillation?: TwistOscillationDesign | null;
  blendMode?: "radius" | "cartesian" | "superellipse";
  blendExponent?: number;
}

/** Draft-resolution cap on generated points (same cap as the Python core). */
export const DRAFT_MAX_POINTS = 40_000;

const VALID_EASING = new Set(["linear", "smoothstep", "ease_in", "ease_out", "hold"]);

function requireFinite(value: unknown, name: string, context: string): number {
  if (typeof value !== "number" || Number.isNaN(value) || !Number.isFinite(value)) {
    throw new GeometryError(`${context}: ${name} must be a finite number, got ${String(value)}`);
  }
  return value;
}

function validateDesign(design: MorphDesign) {
  if (!design || typeof design !== "object") throw new GeometryError("design must be a mapping");
  const height = requireFinite(design.heightMm, "heightMm", "design");
  if (height <= 0) throw new GeometryError(`design: heightMm must be > 0, got ${height}`);

  const profileRaw = design.profile;
  if (!Array.isArray(profileRaw) || profileRaw.length < 1) {
    throw new GeometryError("design: profile must contain at least 1 point");
  }
  const profile: ProfilePointDesign[] = [];
  for (let i = 0; i < profileRaw.length; i++) {
    const p = profileRaw[i];
    if (!p || typeof p !== "object") throw new GeometryError(`design: profile[${i}] must be a mapping`);
    const frac = requireFinite(p.heightFraction, "heightFraction", `design.profile[${i}]`);
    const radius = requireFinite(p.radiusMm, "radiusMm", `design.profile[${i}]`);
    if (frac < 0.0 || frac > 1.0) throw new GeometryError(`design: profile[${i}].heightFraction must be in [0, 1], got ${frac}`);
    if (radius <= 0.0) throw new GeometryError(`design: profile[${i}].radiusMm must be > 0, got ${radius}`);
    profile.push({ heightFraction: frac, radiusMm: radius });
  }
  profile.sort((a, b) => a.heightFraction - b.heightFraction);
  const fractions = profile.map((p) => p.heightFraction);
  if (new Set(fractions).size !== fractions.length) {
    throw new GeometryError("design: profile contains duplicate heightFraction values");
  }

  const rise = requireFinite(design.risePerTurnMm, "risePerTurnMm", "design");
  if (rise <= 0) throw new GeometryError(`design: risePerTurnMm must be > 0, got ${rise}`);
  const totalTurns = height / rise;
  if (totalTurns < 1.0) {
    throw new GeometryError(
      `design: risePerTurnMm (${rise}) exceeds the total height (${height}); the spiral needs at least one turn`,
    );
  }

  const startAngle = requireFinite(design.startAngleDeg ?? 0.0, "startAngleDeg", "design");

  const segmentsPerTurn = design.segmentsPerTurn ?? 96;
  if (!Number.isInteger(segmentsPerTurn)) throw new GeometryError(`design: segmentsPerTurn must be an int, got ${String(segmentsPerTurn)}`);
  if (segmentsPerTurn < 4) throw new GeometryError(`design: segmentsPerTurn must be >= 4, got ${segmentsPerTurn}`);

  const keyframesRaw = design.keyframes;
  if (!Array.isArray(keyframesRaw) || keyframesRaw.length < 2) {
    throw new GeometryError("design: keyframes must contain at least 2 keyframes");
  }
  const keyframes: KeyframeRecord[] = [];
  for (let i = 0; i < keyframesRaw.length; i++) {
    const kf = keyframesRaw[i];
    if (!kf || typeof kf !== "object") throw new GeometryError(`design: keyframes[${i}] must be a mapping`);
    const frac = requireFinite(kf.heightFraction, "heightFraction", `design.keyframes[${i}]`);
    if (frac < 0.0 || frac > 1.0) throw new GeometryError(`design: keyframes[${i}].heightFraction must be in [0, 1], got ${frac}`);
    const rotation = requireFinite(kf.rotationDeg ?? 0.0, "rotationDeg", `design.keyframes[${i}]`);
    const easing = kf.easing ?? "smoothstep";
    if (!VALID_EASING.has(easing)) {
      throw new GeometryError(`design: keyframes[${i}].easing must be one of [linear, smoothstep, ease_in, ease_out, hold], got ${String(easing)}`);
    }
    if (!kf.shape || typeof kf.shape !== "object") throw new GeometryError(`design: keyframes[${i}].shape must be a mapping`);
    const scaleX = validateScale(kf.scaleX ?? 1.0, "scaleX", frac);
    const scaleY = validateScale(kf.scaleY ?? 1.0, "scaleY", frac);
    keyframes.push({ heightFraction: frac, rotationDeg: rotation, easing, shape: kf.shape, scaleX, scaleY });
  }
  keyframes.sort((a, b) => a.heightFraction - b.heightFraction);
  for (let i = 1; i < keyframes.length; i++) {
    if (keyframes[i].heightFraction <= keyframes[i - 1].heightFraction) {
      throw new GeometryError("design: keyframes must have strictly increasing heightFraction values");
    }
  }
  if (keyframes[0].heightFraction !== 0.0 || keyframes[keyframes.length - 1].heightFraction !== 1.0) {
    throw new GeometryError("design: keyframes must start at heightFraction 0.0 and end at 1.0");
  }

  const blendMode = design.blendMode ?? "radius";
  if (typeof blendMode !== "string" || !["radius", "cartesian", "superellipse"].includes(blendMode)) {
    throw new GeometryError(`design: blendMode must be one of [radius, cartesian, superellipse], got ${String(blendMode)}`);
  }
  const blendExponent = requireFinite(design.blendExponent ?? 1.0, "blendExponent", "design");
  if (blendExponent < 1.0 || blendExponent > 8.0) {
    throw new GeometryError(`design: blendExponent must be in [1.0, 8.0], got ${blendExponent}`);
  }

  const twistPerTurn = requireFinite(design.twistPerTurnDeg ?? 0.0, "twistPerTurnDeg", "design");

  const radialWobble = validateWobble(design.radialWobble, "radialWobble");
  const zWobble = validateWobble(design.zWobble, "zWobble");
  const heightModulation = validateHeightModulation(design.heightModulation);
  const thetaWarp = validateThetaWarp(design.thetaWarp);
  const twistOscillation = validateTwistOscillation(design.twistOscillation);

  return {
    heightMm: height,
    profile,
    risePerTurnMm: rise,
    totalTurns,
    startAngleDeg: startAngle,
    segmentsPerTurn,
    keyframes,
    twistPerTurnDeg: twistPerTurn,
    radialWobble,
    zWobble,
    heightModulation,
    thetaWarp,
    twistOscillation,
    blendMode,
    blendExponent,
  };
}

const VALID_ENVELOPES = ["constant", "taperIn", "taperOut", "bell", "sine"];

function validateWobble(value: WobbleDesign | null | undefined, name: string): WobbleDesign | null {
  if (value === null || value === undefined) return null;
  if (typeof value !== "object") throw new GeometryError(`design: ${name} must be a mapping or null`);
  const amplitude = requireFinite(value.amplitudeMm, "amplitudeMm", `design.${name}`);
  if (amplitude < 0.0) throw new GeometryError(`design: ${name}.amplitudeMm must be >= 0, got ${amplitude}`);
  const lobes = requireFinite(value.lobes, "lobes", `design.${name}`);
  if (lobes < 0.0) throw new GeometryError(`design: ${name}.lobes must be >= 0, got ${lobes}`);
  const phase = requireFinite(value.phaseDeg ?? 0.0, "phaseDeg", `design.${name}`);
  const perTurn = requireFinite(value.perTurnPhaseDeg ?? 0.0, "perTurnPhaseDeg", `design.${name}`);
  const envelope = value.envelope ?? "constant";
  if (!VALID_ENVELOPES.includes(envelope)) {
    throw new GeometryError(`design: ${name}.envelope must be one of [${VALID_ENVELOPES.join(", ")}], got ${String(envelope)}`);
  }
  const source = value.source ?? "sine";
  if (typeof source !== "string" || !["sine", "noise"].includes(source)) {
    throw new GeometryError(`design: ${name}.source must be one of [sine, noise], got ${String(source)}`);
  }
  const scale = value.scale ?? 1.0;
  if (typeof scale !== "number" || !Number.isFinite(scale)) {
    throw new GeometryError(`design: ${name}.scale must be a finite number, got ${String(scale)}`);
  }
  if (scale < 0.1 || scale > 10.0) {
    throw new GeometryError(`design: ${name}.scale must be in [0.1, 10.0], got ${scale}`);
  }
  const octaves = value.octaves ?? 1;
  if (typeof octaves !== "number" || !Number.isInteger(octaves) || octaves < 1 || octaves > 6) {
    throw new GeometryError(`design: ${name}.octaves must be an int in [1, 6], got ${String(octaves)}`);
  }
  const seed = value.seed ?? 0;
  if (typeof seed !== "number" || !Number.isInteger(seed) || seed < 0) {
    throw new GeometryError(`design: ${name}.seed must be an int >= 0, got ${String(seed)}`);
  }
  return { amplitudeMm: amplitude, lobes, phaseDeg: phase, perTurnPhaseDeg: perTurn, envelope, source, scale, octaves, seed };
}

function validateTwistOscillation(value: TwistOscillationDesign | null | undefined): TwistOscillationDesign | null {
  if (value === null || value === undefined) return null;
  if (typeof value !== "object") throw new GeometryError("design: twistOscillation must be a mapping or null");
  const amplitude = value.amplitudeDeg;
  const cycles = value.cycles;
  const phase = value.phaseDeg ?? 0.0;
  if (typeof amplitude !== "number" || !Number.isFinite(amplitude)) {
    throw new GeometryError("design: twistOscillation.amplitudeDeg must be a finite number");
  }
  if (typeof cycles !== "number" || !Number.isFinite(cycles)) {
    throw new GeometryError("design: twistOscillation.cycles must be a finite number");
  }
  if (typeof phase !== "number" || !Number.isFinite(phase)) {
    throw new GeometryError("design: twistOscillation.phaseDeg must be a finite number");
  }
  if (amplitude < 0.0 || amplitude > 360.0) {
    throw new GeometryError(`design: twistOscillation.amplitudeDeg must be in [0, 360], got ${amplitude}`);
  }
  if (cycles < 0.0 || cycles > 20.0) {
    throw new GeometryError(`design: twistOscillation.cycles must be in [0, 20], got ${cycles}`);
  }
  if (phase < -360.0 || phase > 360.0) {
    throw new GeometryError(`design: twistOscillation.phaseDeg must be in [-360, 360], got ${phase}`);
  }
  return { amplitudeDeg: amplitude, cycles, phaseDeg: phase };
}

function twistOscillationDeg(value: TwistOscillationDesign | null, u: number): number {
  if (value === null) return 0.0;
  return value.amplitudeDeg * Math.sin(2.0 * Math.PI * value.cycles * u + (value.phaseDeg * Math.PI) / 180.0);
}

function validateScale(value: unknown, name: string, heightFraction: number): number {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    throw new GeometryError(`design: keyframe (${heightFraction.toFixed(2)}): ${name} must be a number, got ${String(value)}`);
  }
  if (value < 0.1 || value > 3.0) {
    throw new GeometryError(`design: keyframe (${heightFraction.toFixed(2)}): ${name} must be in [0.1, 3.0], got ${value}`);
  }
  return value;
}

function validateThetaWarp(value: ThetaWarpDesign | null | undefined): ThetaWarpDesign | null {
  if (value === null || value === undefined) return null;
  if (typeof value !== "object") throw new GeometryError("design: thetaWarp must be a mapping or null");
  const expression = value.expression;
  if (typeof expression !== "string" || !expression.trim()) {
    throw new GeometryError("design: thetaWarp.expression must be a non-empty string");
  }
  try {
    new Expr(expression);
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err);
    throw new GeometryError(`design: thetaWarp: ${msg}`);
  }
  return { expression };
}

function validateHeightModulation(value: HeightModulationDesign | null | undefined): HeightModulationDesign | null {
  if (value === null || value === undefined) return null;
  if (typeof value !== "object") throw new GeometryError("design: heightModulation must be a mapping or null");
  const expression = value.expression;
  if (typeof expression !== "string" || !expression.trim()) {
    throw new GeometryError("design: heightModulation.expression must be a non-empty string");
  }
  try {
    new Expr(expression);
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err);
    throw new GeometryError(`design: heightModulation: ${msg}`);
  }
  return { expression };
}

function silhouetteRadiusFn(profile: ProfilePointDesign[], heightMm: number) {
  const fractions = profile.map((p) => p.heightFraction);
  const radii = profile.map((p) => p.radiusMm);

  return (zMm: number): number => {
    const frac = Math.max(0.0, Math.min(1.0, zMm / heightMm));
    if (frac <= fractions[0]) return radii[0];
    if (frac >= fractions[fractions.length - 1]) return radii[radii.length - 1];
    for (let i = 1; i < profile.length; i++) {
      const f0 = fractions[i - 1];
      const f1 = fractions[i];
      if (frac <= f1) {
        const span = f1 - f0;
        const w = span === 0 ? 0.0 : (frac - f0) / span;
        return radii[i - 1] + w * (radii[i] - radii[i - 1]);
      }
    }
    return radii[radii.length - 1];
  };
}

/** Generate the continuous toolpath point cloud for a morph-mesh design. */
export function generatePoints(design: MorphDesign, resolution: "full" | "draft" = "full"): Point3[] {
  if (resolution !== "full" && resolution !== "draft") {
    throw new GeometryError(`resolution must be 'full' or 'draft', got ${String(resolution)}`);
  }
  const d = validateDesign(design);

  let segmentsPerTurn = d.segmentsPerTurn;
  if (resolution === "draft") {
    // Draft cap: at most DRAFT_MAX_POINTS points — reduce sampling, never increase it.
    segmentsPerTurn = Math.min(segmentsPerTurn, Math.max(4, Math.floor((DRAFT_MAX_POINTS - 1) / d.totalTurns)));
  }

  const nPoints = Math.ceil(d.totalTurns * segmentsPerTurn) + 1;
  const radiusAt = silhouetteRadiusFn(d.profile, d.heightMm);
  const startAngleRad = (d.startAngleDeg * Math.PI) / 180.0;
  const track = new KeyframeTrack(d.keyframes, d.blendMode, d.blendExponent);
  const heightModulationExpr = d.heightModulation !== null ? new Expr(d.heightModulation.expression) : null;
  const thetaWarpExpr = d.thetaWarp !== null ? new Expr(d.thetaWarp.expression) : null;

  const points: Point3[] = [];
  for (let i = 0; i < nPoints; i++) {
    const tTurn = Math.min(i / segmentsPerTurn, d.totalTurns);
    const u = tTurn / d.totalTurns;
    const z = u * d.heightMm;
    const theta = 2.0 * Math.PI * tTurn + startAngleRad;

    const { radialFn, rotationDeg, scaleX, scaleY } = track.evaluate(u);
    const rotationTotalDeg = rotationDeg + continuousTwistDeg(d.twistPerTurnDeg, tTurn) + twistOscillationDeg(d.twistOscillation, u);

    let warp = 0.0;
    if (thetaWarpExpr !== null) {
      warp = thetaWarpExpr.eval({ theta, u, t: tTurn, z });
      if (!Number.isFinite(warp)) {
        throw new GeometryError(`theta warp produced a non-finite warp at turn ${tTurn.toFixed(4)}`);
      }
    }
    const thetaW = theta + warp;
    const phi = thetaW - (rotationTotalDeg * Math.PI) / 180.0;

    const rShape = radialFn(phi);
    let r = radiusAt(z) * rShape;

    if (d.radialWobble !== null) {
      const w = d.radialWobble;
      r += radialWobbleDr(w.amplitudeMm, w.lobes, w.perTurnPhaseDeg ?? 0.0, w.phaseDeg ?? 0.0, thetaW, tTurn, u, w.envelope ?? "constant", w.source ?? "sine", w.scale ?? 1.0, w.octaves ?? 1, w.seed ?? 0);
    }

    let zOut = z;
    if (d.zWobble !== null) {
      const w = d.zWobble;
      zOut = z + zWobbleDz(w.amplitudeMm, w.lobes, w.perTurnPhaseDeg ?? 0.0, w.phaseDeg ?? 0.0, thetaW, tTurn, u, w.envelope ?? "constant", w.source ?? "sine", w.scale ?? 1.0, w.octaves ?? 1, w.seed ?? 0);
    }
    if (heightModulationExpr !== null) {
      const dz = heightModulationExpr.eval({ theta: thetaW, u, t: tTurn, z });
      if (!Number.isFinite(dz)) {
        throw new GeometryError(`height modulation produced a non-finite dz at turn ${tTurn.toFixed(4)}`);
      }
      zOut = zOut + dz;
    }

    if (!Number.isFinite(r) || r <= 0.0) {
      throw new GeometryError(`radius collapsed through the axis at turn ${tTurn.toFixed(4)} (u=${u.toFixed(4)}, theta=${theta.toFixed(4)})`);
    }
    if (!Number.isFinite(zOut)) {
      throw new GeometryError(`non-finite z at turn ${tTurn.toFixed(4)}`);
    }

    points.push([r * scaleX * Math.cos(thetaW), r * scaleY * Math.sin(thetaW), zOut]);
  }

  return points;
}

/** The morphed cross-section at normalized height u (0..1). */
export function sectionPoints(design: MorphDesign, u: number, samples: number = 128): Point3[] {
  if (samples < 3) throw new Error("section_points: samples must be >= 3");
  const d = validateDesign(design);
  const clamped = Math.max(0.0, Math.min(1.0, u));

  const tTurn = clamped * d.totalTurns;
  const z = clamped * d.heightMm;
  const startAngleRad = (d.startAngleDeg * Math.PI) / 180.0;
  const radiusAt = silhouetteRadiusFn(d.profile, d.heightMm);
  const R = radiusAt(z);

  const track = new KeyframeTrack(d.keyframes, d.blendMode, d.blendExponent);
  const { radialFn, rotationDeg, scaleX, scaleY } = track.evaluate(clamped);
  const rotationTotalDeg = rotationDeg + continuousTwistDeg(d.twistPerTurnDeg, tTurn) + twistOscillationDeg(d.twistOscillation, clamped);
  const rotationTotalRad = (rotationTotalDeg * Math.PI) / 180.0;

  const heightModulationExpr = d.heightModulation !== null ? new Expr(d.heightModulation.expression) : null;
  const thetaWarpExpr = d.thetaWarp !== null ? new Expr(d.thetaWarp.expression) : null;

  const points: Point3[] = [];
  for (let j = 0; j < samples; j++) {
    const phi = (2.0 * Math.PI * j) / samples;
    const thetaWorld = phi + rotationTotalRad + startAngleRad;

    let warp = 0.0;
    if (thetaWarpExpr !== null) {
      warp = thetaWarpExpr.eval({ theta: thetaWorld, u: clamped, t: tTurn, z });
      if (!Number.isFinite(warp)) {
        throw new GeometryError(`theta warp produced a non-finite warp at section angle ${phi}`);
      }
    }
    const thetaW = thetaWorld + warp;
    const phiW = thetaW - rotationTotalRad - startAngleRad;

    let r = R * radialFn(phiW);
    if (d.radialWobble !== null) {
      const w = d.radialWobble;
      r += radialWobbleDr(w.amplitudeMm, w.lobes, w.perTurnPhaseDeg ?? 0.0, w.phaseDeg ?? 0.0, thetaW, tTurn, clamped, w.envelope ?? "constant", w.source ?? "sine", w.scale ?? 1.0, w.octaves ?? 1, w.seed ?? 0);
    }
    let zOut = z;
    if (d.zWobble !== null) {
      const w = d.zWobble;
      zOut = z + zWobbleDz(w.amplitudeMm, w.lobes, w.perTurnPhaseDeg ?? 0.0, w.phaseDeg ?? 0.0, thetaW, tTurn, clamped, w.envelope ?? "constant", w.source ?? "sine", w.scale ?? 1.0, w.octaves ?? 1, w.seed ?? 0);
    }
    if (heightModulationExpr !== null) {
      const dz = heightModulationExpr.eval({ theta: thetaW, u: clamped, t: tTurn, z });
      if (!Number.isFinite(dz)) {
        throw new GeometryError(`height modulation produced a non-finite dz at section angle ${phi}`);
      }
      zOut = zOut + dz;
    }
    if (!Number.isFinite(r) || r <= 0.0) {
      throw new GeometryError(`radius collapsed through the axis at section angle ${phi}`);
    }
    points.push([r * scaleX * Math.cos(thetaW), r * scaleY * Math.sin(thetaW), zOut]);
  }

  return points;
}
