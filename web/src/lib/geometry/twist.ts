/**
 * Twist helpers (TypeScript mirror of services/api/app/geometry/twist.py).
 */

import type { Point2 } from "./section.ts";

/** Rotate 2D points around the origin by angleDeg (counterclockwise). */
export function applyRotation(points: Point2[], angleDeg: number): Point2[] {
  const rad = (angleDeg * Math.PI) / 180.0;
  const c = Math.cos(rad);
  const s = Math.sin(rad);
  return points.map(([x, y]) => [x * c - y * s, x * s + y * c] as Point2);
}

/** Continuous twist in degrees: perTurnDeg applied per turn coordinate. */
export function continuousTwistDeg(perTurnDeg: number, turns: number): number {
  return perTurnDeg * turns;
}
