/**
 * Pure mathematical shape definitions (TypeScript mirror of
 * services/api/app/geometry/shapes.py).
 *
 * Every shape is a star-shaped radial function `r(theta)` in "shape units" —
 * the silhouette profile (design `profile`) scales it into millimetres. A
 * shape that returns a non-finite or non-positive radius throws GeometryError
 * (validation errors, never crashes, never NaN leaking into the toolpath).
 *
 * The three supported kinds (the schema tag `kind`):
 *   - `superformula`: Gielis superformula. Parameters: m (lobes), a (x radius),
 *     b (y radius), n1, n2, n3 (exponents). m=4, a=b=1, n1=n2=n3=2 -> circle;
 *     m=5, a=b=1, n1=n2=n3=1 -> five-lobed star.
 *   - `fourier`: r = R + sum_k A_k * sin(k*theta + phi_k). Parameters:
 *     baseRadiusMm (R) and harmonics: [{k, amplitudeMm, phaseDeg}]. Signed
 *     amplitudes are allowed (a negative A_k is a phase flip).
 *   - `polygon`: regular n-gon with circular-arc corner rounding. Parameters:
 *     sides (int >= 3) and cornerRadiusMm (>= 0, in shape units). The sharp
 *     polygon is normalized so its mean radius over a full turn is 1.0; the
 *     corner radius is then a fraction of that unit (mm at unit scale).
 *   - `expression`: star-shaped section defined by a safe expression of the
 *     section angle — see expr.ts for the grammar, variables and limits.
 *     Compiled once, evaluated N times. Never eval.
 *
 * No FullControl, no numpy, no I/O. The algorithm is comment-identical to the
 * Python core; the shared golden vectors prove the two implementations agree.
 */

import { Expr } from "./expr.ts";

export class GeometryError extends Error {}

export type Shape = (theta: number) => number;

export interface FourierHarmonic {
  k: number;
  amplitudeMm: number;
  phaseDeg?: number;
}

function checkFiniteNumber(value: unknown, name: string, context: string): number {
  if (typeof value !== "number" || Number.isNaN(value) || !Number.isFinite(value)) {
    throw new GeometryError(`${context}: ${name} must be a finite number, got ${String(value)}`);
  }
  return value;
}

/** Gielis superformula: r(theta) = (|cos(m*theta/4)/a|^n2 + |sin(m*theta/4)/b|^n3)^(-1/n1). */
export function superformula(m: number, a: number, b: number, n1: number, n2: number, n3: number): Shape {
  m = checkFiniteNumber(m, "m", "superformula");
  a = checkFiniteNumber(a, "a", "superformula");
  b = checkFiniteNumber(b, "b", "superformula");
  n1 = checkFiniteNumber(n1, "n1", "superformula");
  n2 = checkFiniteNumber(n2, "n2", "superformula");
  n3 = checkFiniteNumber(n3, "n3", "superformula");
  if (m <= 0) throw new GeometryError(`superformula: m must be > 0, got ${m}`);
  if (a <= 0) throw new GeometryError(`superformula: a must be > 0, got ${a}`);
  if (b <= 0) throw new GeometryError(`superformula: b must be > 0, got ${b}`);
  if (n1 <= 0) throw new GeometryError(`superformula: n1 must be > 0, got ${n1}`);
  if (n2 <= 0) throw new GeometryError(`superformula: n2 must be > 0, got ${n2}`);
  if (n3 <= 0) throw new GeometryError(`superformula: n3 must be > 0, got ${n3}`);

  return (theta: number): number => {
    const c = Math.abs(Math.cos((m * theta) / 4.0) / a) ** n2;
    const s = Math.abs(Math.sin((m * theta) / 4.0) / b) ** n3;
    const val = (c + s) ** (-1.0 / n1);
    if (!Number.isFinite(val) || val <= 0.0) {
      throw new GeometryError(`superformula: non-finite/non-positive radius at theta=${theta}`);
    }
    return val;
  };
}

/** r(theta) = baseRadiusMm + sum_k amplitudeMm_k * sin(k*theta + phaseDeg_k in rad). */
export function fourier(baseRadiusMm: number, harmonics: FourierHarmonic[]): Shape {
  const base = checkFiniteNumber(baseRadiusMm, "baseRadiusMm", "fourier");
  if (base <= 0) throw new GeometryError(`fourier: baseRadiusMm must be > 0, got ${base}`);

  const parsed: Array<[number, number, number]> = [];
  for (let i = 0; i < (harmonics ?? []).length; i++) {
    const h = harmonics[i];
    if (!h || typeof h !== "object") throw new GeometryError(`fourier: harmonic ${i} must be a mapping`);
    const k = h.k;
    if (!Number.isInteger(k) || k < 1) throw new GeometryError(`fourier: harmonic ${i} k must be an int >= 1, got ${String(k)}`);
    const amp = checkFiniteNumber(h.amplitudeMm, "amplitudeMm", `fourier harmonic ${i}`);
    const phase = checkFiniteNumber(h.phaseDeg ?? 0.0, "phaseDeg", `fourier harmonic ${i}`);
    parsed.push([k, amp, (phase * Math.PI) / 180.0]);
  }

  return (theta: number): number => {
    let r = base;
    for (const [k, amp, phase] of parsed) {
      r += amp * Math.sin(k * theta + phase);
    }
    if (!Number.isFinite(r) || r <= 0.0) {
      throw new GeometryError(`fourier: non-finite/non-positive radius at theta=${theta}`);
    }
    return r;
  };
}

type OutlinePiece =
  | { kind: "seg"; x1: number; y1: number; x2: number; y2: number }
  | { kind: "arc"; cx: number; cy: number; radius: number; angleStart: number; sweep: number };

function rayPieceIntersection(piece: OutlinePiece, dx: number, dy: number): number | null {
  if (piece.kind === "seg") {
    const ex = piece.x2 - piece.x1;
    const ey = piece.y2 - piece.y1;
    const det = dy * ex - dx * ey;
    if (Math.abs(det) < 1e-15) return null;
    const s = (ex * piece.y1 - ey * piece.x1) / det;
    const u = (dx * piece.y1 - dy * piece.x1) / det;
    if (s > 0.0 && u >= -1e-9 && u <= 1.0 + 1e-9) return s;
    return null;
  }
  // arc
  const bDot = dx * piece.cx + dy * piece.cy;
  const cc = piece.cx * piece.cx + piece.cy * piece.cy;
  const disc = bDot * bDot - (cc - piece.radius * piece.radius);
  if (disc < 0.0) return null;
  const sqrtDisc = Math.sqrt(disc);
  let best: number | null = null;
  for (const s of [bDot - sqrtDisc, bDot + sqrtDisc]) {
    if (s <= 0.0) continue;
    const px = s * dx;
    const py = s * dy;
    const ang = Math.atan2(py - piece.cy, px - piece.cx);
    const diff = (ang - piece.angleStart) % (2.0 * Math.PI);
    // diff in [0, 2pi); sweep may be negative (arc going the other way).
    const normalized = diff < 0.0 ? diff + 2.0 * Math.PI : diff;
    if (piece.sweep >= 0.0) {
      if (normalized <= piece.sweep + 1e-9 && (best === null || s < best)) best = s;
    } else {
      if (normalized >= 2.0 * Math.PI + piece.sweep - 1e-9 && (best === null || s < best)) best = s;
    }
  }
  return best;
}

function polygonOutline(vertices: Array<[number, number]>, rho: number): OutlinePiece[] {
  const n = vertices.length;
  if (rho <= 0.0) {
    const pieces: OutlinePiece[] = [];
    for (let i = 0; i < n; i++) {
      const v = vertices[i];
      const next = vertices[(i + 1) % n];
      pieces.push({ kind: "seg", x1: v[0], y1: v[1], x2: next[0], y2: next[1] });
    }
    return pieces;
  }

  const interiorAngle = ((n - 2) * Math.PI) / n;
  const halfAngle = interiorAngle / 2.0;
  const tangentDistance = rho / Math.tan(halfAngle);
  const arcCenterDistance = rho / Math.sin(halfAngle);

  const tangentIn: Array<[number, number]> = [];
  const tangentOut: Array<[number, number]> = [];
  const arcCenter: Array<[number, number]> = [];
  const arcStart: number[] = [];
  const arcSweep: number[] = [];
  for (let i = 0; i < n; i++) {
    const v = vertices[i];
    const prevV = vertices[(i - 1 + n) % n];
    const nextV = vertices[(i + 1) % n];

    const inEdge = [v[0] - prevV[0], v[1] - prevV[1]];
    const inLen = Math.hypot(inEdge[0], inEdge[1]);
    const inDir = [inEdge[0] / inLen, inEdge[1] / inLen];
    const outEdge = [nextV[0] - v[0], nextV[1] - v[1]];
    const outLen = Math.hypot(outEdge[0], outEdge[1]);
    const outDir = [outEdge[0] / outLen, outEdge[1] / outLen];

    tangentIn.push([v[0] - inDir[0] * tangentDistance, v[1] - inDir[1] * tangentDistance]);
    tangentOut.push([v[0] + outDir[0] * tangentDistance, v[1] + outDir[1] * tangentDistance]);

    // The interior bisector points toward the origin (the polygon is
    // centered at the origin).
    const bv = Math.hypot(v[0], v[1]);
    const bisector = [-v[0] / bv, -v[1] / bv];
    const c: [number, number] = [v[0] + bisector[0] * arcCenterDistance, v[1] + bisector[1] * arcCenterDistance];
    arcCenter.push(c);
    const aStart = Math.atan2(tangentIn[i][1] - c[1], tangentIn[i][0] - c[0]);
    const aEnd = Math.atan2(tangentOut[i][1] - c[1], tangentOut[i][0] - c[0]);
    let sweep = (aEnd - aStart) % (2.0 * Math.PI);
    if (sweep < 0.0) sweep += 2.0 * Math.PI;
    if (sweep > Math.PI) sweep -= 2.0 * Math.PI;
    arcStart.push(aStart);
    arcSweep.push(sweep);
  }

  const pieces: OutlinePiece[] = [];
  for (let i = 0; i < n; i++) {
    const c = arcCenter[i];
    pieces.push({ kind: "arc", cx: c[0], cy: c[1], radius: rho, angleStart: arcStart[i], sweep: arcSweep[i] });
    const nextI = (i + 1) % n;
    pieces.push({ kind: "seg", x1: tangentOut[i][0], y1: tangentOut[i][1], x2: tangentIn[nextI][0], y2: tangentIn[nextI][1] });
  }
  return pieces;
}

/** Regular n-gon (normalized to mean radius 1.0) with circular-arc corners. */
/** Expression shape: compile the expression once, evaluate N times. */
export function expression(source: string): Shape {
  const compiled = new Expr(source);

  return (theta: number): number => {
    const val = compiled.eval({ theta });
    if (!Number.isFinite(val) || val <= 0.0) {
      throw new GeometryError(`expression: non-finite/non-positive radius at theta=${theta}`);
    }
    return val;
  };
}

/** Blocking validation for an expression shape (256 theta samples, u=0). */
export function validateExpressionShape(shape: Record<string, unknown>): void {
  const source = typeof shape === "object" && shape !== null ? (shape as { expression?: unknown }).expression : undefined;
  if (typeof source !== "string" || !source.trim()) {
    throw new GeometryError("expression: expression must be a non-empty string");
  }
  const compiled = new Expr(source);
  for (let i = 0; i < 256; i++) {
    const theta = (2.0 * Math.PI * i) / 256;
    let val: number;
    try {
      val = compiled.eval({ theta });
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      throw new GeometryError(`expression '${source}': evaluation failed at theta=${theta.toFixed(4)}: ${msg}`);
    }
    if (!Number.isFinite(val)) {
      throw new GeometryError(`expression '${source}': non-finite radius at theta=${theta.toFixed(4)}`);
    }
    if (val <= 0.0) {
      throw new GeometryError(`expression '${source}': radius must be > 0 at theta=${theta.toFixed(4)}, got ${val}`);
    }
  }
}

export function polygon(sides: number, cornerRadiusMm: number): Shape {
  if (!Number.isInteger(sides) || sides < 3 || sides > 64) {
    throw new GeometryError(`polygon: sides must be an int in [3, 64], got ${sides}`);
  }
  const rho = checkFiniteNumber(cornerRadiusMm, "cornerRadiusMm", "polygon");
  if (rho < 0) throw new GeometryError(`polygon: cornerRadiusMm must be >= 0, got ${rho}`);

  // Sharp regular polygon normalized so mean radius over a full turn is 1.0.
  // Mean over one sector: mean = (sides/2pi) * apothem * int_{-h}^{h} sec(delta) ddelta
  //   where h = pi/sides and int_{-h}^{h} sec(delta) ddelta = 2 * ln(sec(h) + tan(h)).
  const half = Math.PI / sides;
  const secHalf = 1.0 / Math.cos(half);
  const tanHalf = Math.tan(half);
  const meanSectorIntegral = 2.0 * Math.log(secHalf + tanHalf);
  const apothem = (2.0 * Math.PI) / (sides * meanSectorIntegral);
  if (rho >= apothem) {
    throw new GeometryError(`polygon: cornerRadiusMm (${rho}) must be smaller than the apothem (${apothem.toFixed(4)})`);
  }

  // Vertices of the sharp polygon (circumradius = apothem / cos(half)).
  const circRadius = apothem / Math.cos(half);
  const vertices: Array<[number, number]> = [];
  for (let i = 0; i < sides; i++) {
    const theta = (2.0 * Math.PI * i) / sides;
    vertices.push([circRadius * Math.cos(theta), circRadius * Math.sin(theta)]);
  }

  const pieces = polygonOutline(vertices, rho);

  return (theta: number): number => {
    const dx = Math.cos(theta);
    const dy = Math.sin(theta);
    let best = Infinity;
    for (const piece of pieces) {
      const s = rayPieceIntersection(piece, dx, dy);
      if (s !== null && s > 0.0 && s < best) best = s;
    }
    if (!Number.isFinite(best) || best <= 0.0) {
      throw new GeometryError(`polygon: non-finite/non-positive radius at theta=${theta}`);
    }
    return best;
  };
}
