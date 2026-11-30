/**
 * Section construction (TypeScript mirror of services/api/app/geometry/section.py).
 *
 * All functions are pure. `sample` produces equal-theta-step points;
 * `resampleArcLength` re-parametrizes a closed loop at equal arc length;
 * `alignStartAngle` cyclically shifts a loop so its first feature (the
 * maximum-radius point) matches the reference loop's first feature.
 */

export type Point2 = [number, number];

/** n points at equal-theta steps, closed (index 0 at theta = 0). */
export function sample(radialFn: (theta: number) => number, n: number): Point2[] {
  if (n < 3) throw new Error(`sample: n must be >= 3, got ${n}`);
  const pts: Point2[] = [];
  for (let i = 0; i < n; i++) {
    const theta = (2.0 * Math.PI * i) / n;
    const r = radialFn(theta);
    pts.push([r * Math.cos(theta), r * Math.sin(theta)]);
  }
  return pts;
}

/** Re-parametrize a closed loop to n points at equal arc length. */
export function resampleArcLength(points: Point2[], n: number): Point2[] {
  if (n < 3) throw new Error(`resample_arc_length: n must be >= 3, got ${n}`);
  const m = points.length;
  if (m < 3) throw new Error(`resample_arc_length: need at least 3 points, got ${m}`);

  const cum = [0.0];
  for (let i = 0; i < m; i++) {
    const [x1, y1] = points[i];
    const [x2, y2] = points[(i + 1) % m];
    cum.push(cum[cum.length - 1] + Math.hypot(x2 - x1, y2 - y1));
  }
  const total = cum[cum.length - 1];
  if (total <= 0.0) throw new Error("resample_arc_length: loop has zero arc length");

  const out: Point2[] = [];
  let segIdx = 0;
  for (let i = 0; i < n; i++) {
    const target = (total * i) / n;
    while (segIdx < m - 1 && cum[segIdx + 1] < target) segIdx++;
    const [x1, y1] = points[segIdx];
    const [x2, y2] = points[(segIdx + 1) % m];
    const segLen = cum[segIdx + 1] - cum[segIdx];
    let w = segLen <= 0.0 ? 0.0 : (target - cum[segIdx]) / segLen;
    w = Math.min(1.0, Math.max(0.0, w));
    out.push([x1 + (x2 - x1) * w, y1 + (y2 - y1) * w]);
  }
  return out;
}

/** Cyclically shift `points` so its first feature (max-radius point)
 * matches the reference loop's first feature. */
export function alignStartAngle(points: Point2[], reference: Point2[]): Point2[] {
  if (points.length !== reference.length) {
    throw new Error("align_start_angle: loops must have equal length");
  }
  let refMax = 0;
  for (let i = 1; i < reference.length; i++) {
    if (reference[i][0] ** 2 + reference[i][1] ** 2 > reference[refMax][0] ** 2 + reference[refMax][1] ** 2) refMax = i;
  }
  let ptsMax = 0;
  for (let i = 1; i < points.length; i++) {
    if (points[i][0] ** 2 + points[i][1] ** 2 > points[ptsMax][0] ** 2 + points[ptsMax][1] ** 2) ptsMax = i;
  }
  const shift = (ptsMax - refMax + points.length) % points.length;
  if (shift === 0) return points.slice();
  return Array.from({ length: points.length }, (_, i) => points[(i + shift) % points.length]);
}
