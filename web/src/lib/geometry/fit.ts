/**
 * Least-squares harmonic fit (TypeScript): fit a drawn polar curve
 * r(theta) = R0 + sum_k [a_k sin(k theta) + b_k cos(k theta)]
 *
 * This is the "draw a shape, get parametric Fourier" engine behind the
 * SectionCanvas draw mode. The result is an ordinary fourier shape — the
 * server never knows it was drawn. Pure, deterministic, no I/O.
 *
 * Method: build the (samples x (2K+1)) design matrix, solve the small
 * normal equations with Gaussian elimination (partial pivoting). K <= 24,
 * so the system is at most 49x49 — no matrix library needed.
 *
 * The fourier shape convention used everywhere else in the repo:
 *   r(theta) = baseRadiusMm + sum_k amplitudeMm_k * sin(k*theta + phase_k)
 * so the fit converts a_k sin(k theta) + b_k cos(k theta) into
 *   amplitudeMm = sqrt(a_k^2 + b_k^2), phaseDeg = atan2(b_k, a_k) in degrees.
 */

export interface DrawPoint {
  theta: number;
  r: number;
}

export interface FittedHarmonic {
  k: number;
  amplitudeMm: number;
  phaseDeg: number;
}

export interface FitResult {
  baseRadiusMm: number;
  harmonics: FittedHarmonic[];
  /** RMS residual over the drawn samples (mm). */
  residualMm: number;
}

/** Solve Ax = b with Gaussian elimination + partial pivoting. */
function solveLinearSystem(matrix: number[][], rhs: number[]): number[] {
  const n = rhs.length;
  const a = matrix.map((row, i) => [...row, rhs[i]]);

  for (let col = 0; col < n; col++) {
    // pivot
    let pivot = col;
    for (let row = col + 1; row < n; row++) {
      if (Math.abs(a[row][col]) > Math.abs(a[pivot][col])) pivot = row;
    }
    if (Math.abs(a[pivot][col]) < 1e-14) {
      // Singular or near-singular system: leave the equation as-is; the
      // caller reports the residual. Zero-filled solution for that pivot.
      a[pivot][col] = 1e-14;
    }
    if (pivot !== col) {
      [a[col], a[pivot]] = [a[pivot], a[col]];
    }
    const pivotValue = a[col][col];
    for (let row = col + 1; row < n; row++) {
      const factor = a[row][col] / pivotValue;
      if (factor === 0) continue;
      for (let j = col; j < n + 1; j++) {
        a[row][j] -= factor * a[col][j];
      }
    }
  }

  // back-substitution
  const x = new Array(n).fill(0);
  for (let i = n - 1; i >= 0; i--) {
    let sum = a[i][n];
    for (let j = i + 1; j < n; j++) sum -= a[i][j] * x[j];
    x[i] = sum / a[i][i];
  }
  return x;
}

/**
 * Fit drawn polar points to R0 + sum_k A_k sin(k theta + phi_k).
 *
 * @param points at least 3 points (the draw mode requires >= 8)
 * @param k harmonic order (3..24 recommended; the UI clamps to [3, 24])
 * @returns base radius + harmonics in the schema's amplitude/phase form
 */
export function fitFourier(points: DrawPoint[], k: number): FitResult {
  if (points.length < 3) {
    throw new Error(`fitFourier: need at least 3 points, got ${points.length}`);
  }
  if (!Number.isInteger(k) || k < 1 || k > 24) {
    throw new Error(`fitFourier: harmonic order k must be an integer in [1, 24], got ${k}`);
  }
  for (const p of points) {
    if (!Number.isFinite(p.theta) || !Number.isFinite(p.r)) {
      throw new Error("fitFourier: points must be finite");
    }
    if (p.r <= 0.0) {
      throw new Error(`fitFourier: point radius must be > 0, got ${p.r}`);
    }
  }

  const n = 2 * k + 1;
  const unknowns: string[] = ["R0"];
  for (let i = 1; i <= k; i++) {
    unknowns.push(`a${i}`, `b${i}`);
  }

  // Design matrix rows (one per sample): [1, sin(theta), cos(theta), sin(2theta), cos(2theta), ...]
  const matrix: number[][] = [];
  const target: number[] = [];
  for (const p of points) {
    const row = [1.0];
    for (let i = 1; i <= k; i++) {
      row.push(Math.sin(i * p.theta), Math.cos(i * p.theta));
    }
    matrix.push(row);
    target.push(p.r);
  }

  // Normal equations: (M^T M) x = M^T y
  const normal = Array.from({ length: n }, () => new Array(n).fill(0));
  const rhs = new Array(n).fill(0);
  for (let i = 0; i < n; i++) {
    for (let j = 0; j < n; j++) {
      let sum = 0;
      for (let r = 0; r < matrix.length; r++) sum += matrix[r][i] * matrix[r][j];
      normal[i][j] = sum;
    }
    let sum = 0;
    for (let r = 0; r < matrix.length; r++) sum += matrix[r][i] * target[r];
    rhs[i] = sum;
  }

  const solution = solveLinearSystem(normal, rhs);
  const baseRadius = solution[0];
  const harmonics: FittedHarmonic[] = [];
  for (let i = 1; i <= k; i++) {
    const a = solution[2 * i - 1];
    const b = solution[2 * i];
    const amplitude = Math.hypot(a, b);
    if (amplitude < 1e-6) continue; // negligible harmonic — drop it
    harmonics.push({
      k: i,
      amplitudeMm: amplitude,
      phaseDeg: (Math.atan2(b, a) * 180.0) / Math.PI,
    });
  }

  // RMS residual
  let sumSq = 0;
  for (const p of points) {
    let r = baseRadius;
    for (const h of harmonics) {
      r += h.amplitudeMm * Math.sin(h.k * p.theta + (h.phaseDeg * Math.PI) / 180.0);
    }
    const err = r - p.r;
    sumSq += err * err;
  }
  const residual = Math.sqrt(sumSq / points.length);

  return { baseRadiusMm: baseRadius, harmonics, residualMm: residual };
}

/** Fit then apply the fourier convention: r(theta) = R + sum A sin(k theta + phi). */
export function evaluateFitted(result: FitResult, theta: number): number {
  let r = result.baseRadiusMm;
  for (const h of result.harmonics) {
    r += h.amplitudeMm * Math.sin(h.k * theta + (h.phaseDeg * Math.PI) / 180.0);
  }
  return r;
}
