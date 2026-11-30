/** Stride decimation for large paths.
 *
 * Kept deliberately simple and shape-safe: evenly spaced points, always
 * retaining the final point. RDP was deliberately rejected — at ~6 segments
 * per ripple, even a modest epsilon flattens the ripple peaks and silently
 * changes the visual answer to "do the mesh openings stay open."
 */

export interface DecimatedPath {
  x: number[];
  y: number[];
  z: number[];
}

export function decimatePath(x: number[], y: number[], z: number[], maxPoints: number): DecimatedPath {
  const n = x.length;
  if (n <= maxPoints || maxPoints < 2) return { x, y, z };

  const stride = Math.ceil(n / maxPoints);
  const outX: number[] = [];
  const outY: number[] = [];
  const outZ: number[] = [];
  for (let i = 0; i < n; i += stride) {
    outX.push(x[i]);
    outY.push(y[i]);
    outZ.push(z[i]);
  }
  // Retain the final point if it was skipped.
  if ((n - 1) % stride !== 0) {
    outX.push(x[n - 1]);
    outY.push(y[n - 1]);
    outZ.push(z[n - 1]);
  }
  return { x: outX, y: outY, z: outZ };
}
