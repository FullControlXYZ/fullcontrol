/**
 * Keyframe morph track (TypeScript mirror of services/api/app/geometry/morph.py).
 *
 * A design carries an ordered list of keyframes: {heightFraction, rotationDeg,
 * easing, shape}. At normalized height u in [0, 1], the track interpolates
 * between the bracketing keyframes. The easing stored on keyframe i governs
 * the segment [i, i+1] (the last keyframe's easing is unused).
 *
 * Two equivalent views of the interpolated section are provided:
 *   - `KeyframeTrack` / `trackAt`: the radial function of the interpolated
 *     section (used by the toolpath generator; exact for star-shaped
 *     sections and cheap).
 *   - `morph` / `evaluateTrack`: the pointwise primitive and the sampled-section
 *     view used by the scrubber and ghost rings.
 *
 * Feature alignment: the second shape's angular phase is shifted so its
 * maximum-radius feature matches the first shape's maximum-radius feature.
 */

import { GeometryError, expression, fourier, polygon, superformula, type Shape, type FourierHarmonic } from "./shapes.ts";
import type { Point2 } from "./section.ts";

export interface ShapeRecord {
  kind: "superformula" | "fourier" | "polygon" | "expression";
  m?: number;
  a?: number;
  b?: number;
  n1?: number;
  n2?: number;
  n3?: number;
  baseRadiusMm?: number;
  harmonics?: FourierHarmonic[];
  sides?: number;
  cornerRadiusMm?: number;
  expression?: string;
}

export interface KeyframeRecord {
  heightFraction: number;
  rotationDeg?: number;
  easing?: string;
  shape: ShapeRecord;
  scaleX?: number;
  scaleY?: number;
}

export type EasingName = "linear" | "smoothstep" | "ease_in" | "ease_out" | "hold";

export function easingFn(name: string): (t: number) => number {
  if (name === "linear") return (t) => t;
  if (name === "smoothstep") return (t) => t * t * (3.0 - 2.0 * t);
  if (name === "ease_in") return (t) => t * t;
  if (name === "ease_out") return (t) => 1.0 - (1.0 - t) * (1.0 - t);
  if (name === "hold") return (t) => (t < 1.0 ? 0.0 : 1.0);
  throw new GeometryError(`unknown easing '${name}' (expected linear, smoothstep, ease_in, ease_out, hold)`);
}

/** Build the radial function for a shape record (a tagged union on `kind`). */
export function shapeRadialFn(shape: ShapeRecord): Shape {
  if (shape.kind === "superformula") {
    return superformula(
      shape.m as number, shape.a as number, shape.b as number,
      shape.n1 as number, shape.n2 as number, shape.n3 as number,
    );
  }
  if (shape.kind === "fourier") {
    return fourier(
      shape.baseRadiusMm as number,
      (shape.harmonics as FourierHarmonic[]) ?? [],
    );
  }
  if (shape.kind === "polygon") {
    return polygon(shape.sides as number, (shape.cornerRadiusMm as number) ?? 0.0);
  }
  if (shape.kind === "expression") {
    return expression(shape.expression as string);
  }
  throw new GeometryError(`unknown shape kind '${shape.kind}' (expected superformula, fourier, polygon, expression)`);
}

function featureAngle(radialFn: Shape, samples: number = 256): number {
  let bestAngle = 0.0;
  let bestRadius = -Infinity;
  for (let i = 0; i < samples; i++) {
    const theta = (2.0 * Math.PI * i) / samples;
    const r = radialFn(theta);
    if (r > bestRadius) {
      bestRadius = r;
      bestAngle = theta;
    }
  }
  return bestAngle;
}

interface Segment {
  rA: Shape;
  rB: Shape;
  delta: number;
  rotationA: number;
  rotationB: number;
  scaleXA: number;
  scaleXB: number;
  scaleYA: number;
  scaleYB: number;
  h0: number;
  h1: number;
  easing: string;
}

/** Precomputed keyframe morph track. */
export class KeyframeTrack {
  private keyframes: KeyframeRecord[];
  private segments: Segment[];
  private blendMode: string;
  private blendExponent: number;

  constructor(keyframes: KeyframeRecord[], blendMode: string = "radius", blendExponent: number = 1.0) {
    if (keyframes.length < 2) throw new GeometryError("morph track needs at least 2 keyframes");
    if (!["radius", "cartesian", "superellipse"].includes(blendMode)) {
      throw new GeometryError(`unknown blend mode '${blendMode}' (expected radius, cartesian, superellipse)`);
    }
    if (typeof blendExponent !== "number" || !Number.isFinite(blendExponent) || blendExponent < 1.0 || blendExponent > 8.0) {
      throw new GeometryError(`blend exponent must be in [1.0, 8.0], got ${blendExponent}`);
    }
    this.blendMode = blendMode;
    this.blendExponent = blendExponent;
    this.keyframes = keyframes.slice();
    this.segments = [];
    for (let i = 0; i < this.keyframes.length - 1; i++) {
      const kfA = this.keyframes[i];
      const kfB = this.keyframes[i + 1];
      const rA = shapeRadialFn(kfA.shape);
      const rB = shapeRadialFn(kfB.shape);
      const delta = featureAngle(rA) - featureAngle(rB);
      this.segments.push({
        rA,
        rB,
        delta,
        rotationA: kfA.rotationDeg ?? 0.0,
        rotationB: kfB.rotationDeg ?? 0.0,
        scaleXA: kfA.scaleX ?? 1.0,
        scaleXB: kfB.scaleX ?? 1.0,
        scaleYA: kfA.scaleY ?? 1.0,
        scaleYB: kfB.scaleY ?? 1.0,
        h0: kfA.heightFraction,
        h1: kfB.heightFraction,
        easing: kfA.easing ?? "smoothstep",
      });
    }
  }

  evaluate(u: number): { radialFn: Shape; rotationDeg: number; scaleX: number; scaleY: number; segmentIndex: number; easedT: number } {
    const keyframes = this.keyframes;
    const clamped = Math.max(0.0, Math.min(1.0, u));
    if (clamped <= keyframes[0].heightFraction) {
      const seg = this.segments[0];
      return { radialFn: seg.rA, rotationDeg: seg.rotationA, scaleX: seg.scaleXA, scaleY: seg.scaleYA, segmentIndex: 0, easedT: 0.0 };
    }
    if (clamped >= keyframes[keyframes.length - 1].heightFraction) {
      const seg = this.segments[this.segments.length - 1];
      return { radialFn: seg.rB, rotationDeg: seg.rotationB, scaleX: seg.scaleXB, scaleY: seg.scaleYB, segmentIndex: this.segments.length - 1, easedT: 1.0 };
    }
    for (let i = 0; i < this.segments.length; i++) {
      const seg = this.segments[i];
      if (seg.h0 <= clamped && clamped < seg.h1) {
        const t = (clamped - seg.h0) / (seg.h1 - seg.h0);
        const easedT = easingFn(seg.easing)(t);
        const { rA, rB, delta } = seg;
        const blendMode = this.blendMode;
        const blendExponent = this.blendExponent;
        const radialFn: Shape = (phi: number) => {
          if (blendMode === "cartesian") {
            // Pointwise interpolation in cartesian space (NO feature alignment).
            const ra = rA(phi);
            const rb = rB(phi);
            const ax = ra * Math.cos(phi);
            const ay = ra * Math.sin(phi);
            const bx = rb * Math.cos(phi);
            const by = rb * Math.sin(phi);
            const px = ax + (bx - ax) * easedT;
            const py = ay + (by - ay) * easedT;
            return Math.hypot(px, py);
          }
          if (blendMode === "superellipse") {
            // Weighted L-norm blend — metaball-like bulging.
            const ra = rA(phi);
            const rb = rB(phi - delta);
            return (ra ** blendExponent * (1.0 - easedT) + rb ** blendExponent * easedT) ** (1.0 / blendExponent);
          }
          // radius (default) — feature-aligned linear blend of radii
          return rA(phi) + (rB(phi - delta) - rA(phi)) * easedT;
        };
        const rotationDeg = seg.rotationA + (seg.rotationB - seg.rotationA) * easedT;
        const scaleX = seg.scaleXA + (seg.scaleXB - seg.scaleXA) * easedT;
        const scaleY = seg.scaleYA + (seg.scaleYB - seg.scaleYA) * easedT;
        return { radialFn, rotationDeg, scaleX, scaleY, segmentIndex: i, easedT };
      }
    }
    const seg = this.segments[this.segments.length - 1];
    return { radialFn: seg.rB, rotationDeg: seg.rotationB, scaleX: seg.scaleXB, scaleY: seg.scaleYB, segmentIndex: this.segments.length - 1, easedT: 1.0 };
  }
}

/** Radial function + rotationDeg of the interpolated section at height u. */
export function trackAt(
  keyframes: KeyframeRecord[],
  u: number,
  blendMode: string = "radius",
  blendExponent: number = 1.0,
): { radialFn: Shape; rotationDeg: number; scaleX: number; scaleY: number; segmentIndex: number; easedT: number } {
  return new KeyframeTrack(keyframes, blendMode, blendExponent).evaluate(u);
}

/** Pointwise interpolation of two aligned, equal-length loops. */
export function morph(pointsA: Point2[], pointsB: Point2[], t: number, easing: string = "smoothstep"): Point2[] {
  if (pointsA.length !== pointsB.length) throw new Error("morph: loops must have equal length");
  if (pointsA.length < 3) throw new Error("morph: need at least 3 points");
  const e = easingFn(easing)(t);
  return pointsA.map((a, i) => {
    const b = pointsB[i];
    return [a[0] + (b[0] - a[0]) * e, a[1] + (b[1] - a[1]) * e] as Point2;
  });
}

export interface TrackResult {
  section: Point2[];
  segmentIndex: number;
  easedT: number;
  rotationDeg: number;
  scaleX: number;
  scaleY: number;
}

/** Sampled section at height u (star-shaped, equal-theta steps). */
export function evaluateTrack(keyframes: KeyframeRecord[], u: number, samples: number = 256, blendMode: string = "radius", blendExponent: number = 1.0): TrackResult {
  if (samples < 3) throw new Error("evaluate_track: samples must be >= 3");
  const { radialFn, rotationDeg, scaleX, scaleY, segmentIndex, easedT } = new KeyframeTrack(keyframes, blendMode, blendExponent).evaluate(u);
  const section: Point2[] = [];
  for (let i = 0; i < samples; i++) {
    const theta = (2.0 * Math.PI * i) / samples;
    const r = radialFn(theta);
    section.push([r * scaleX * Math.cos(theta), r * scaleY * Math.sin(theta)]);
  }
  return { section, segmentIndex, easedT, rotationDeg, scaleX, scaleY };
}
