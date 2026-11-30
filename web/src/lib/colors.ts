/** Height-based color ramp for the 3D viewport: sky (low) -> emerald -> orange (high).
 * Returns [r, g, b] in 0..1 for vertex colors. */

const STOPS: ReadonlyArray<readonly [number, readonly [number, number, number]]> = [
  [0.0, [56 / 255, 189 / 255, 248 / 255]],
  [0.5, [52 / 255, 211 / 255, 153 / 255]],
  [1.0, [251 / 255, 146 / 255, 60 / 255]],
];

export function rampColor(t: number): [number, number, number] {
  const clamped = Math.max(0, Math.min(1, t));
  for (let i = 1; i < STOPS.length; i++) {
    const [t1, c1] = STOPS[i];
    if (clamped <= t1) {
      const [t0, c0] = STOPS[i - 1];
      const span = t1 - t0;
      const w = span === 0 ? 0 : (clamped - t0) / span;
      return [c0[0] + (c1[0] - c0[0]) * w, c0[1] + (c1[1] - c0[1]) * w, c0[2] + (c1[2] - c0[2]) * w];
    }
  }
  const last = STOPS[STOPS.length - 1][1];
  return [last[0], last[1], last[2]];
}
