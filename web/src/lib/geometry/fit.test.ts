/**
 * Round-trip tests for the least-squares Fourier fit: generate samples from
 * known harmonics, fit, and require the coefficients to match.
 */

import { describe, it } from "node:test";
import assert from "node:assert/strict";

import { fitFourier, evaluateFitted, type DrawPoint } from "./fit.ts";
import { fourier } from "./shapes.ts";

function sampleFrom(base: number, harmonics: { k: number; a: number; b: number }[], count: number): DrawPoint[] {
  const pts: DrawPoint[] = [];
  for (let i = 0; i < count; i++) {
    const theta = (2.0 * Math.PI * i) / count;
    let r = base;
    for (const h of harmonics) {
      r += h.a * Math.sin(h.k * theta) + h.b * Math.cos(h.k * theta);
    }
    pts.push({ theta, r });
  }
  return pts;
}

describe("fitFourier (least-squares harmonic fit)", () => {
  it("recovers a known star", () => {
    // r = 2 + 0.5*sin(3 theta) + 0.3*cos(3 theta)
    const pts = sampleFrom(2.0, [{ k: 3, a: 0.5, b: 0.3 }], 96);
    const result = fitFourier(pts, 8);
    const h3 = result.harmonics.find((h) => h.k === 3);
    assert.ok(h3, "expected a k=3 harmonic");
    assert.ok(Math.abs(h3.amplitudeMm - Math.hypot(0.5, 0.3)) < 1e-6, `amplitude ${h3.amplitudeMm}`);
    const expectedPhase = (Math.atan2(0.3, 0.5) * 180.0) / Math.PI;
    // phase wrapped to [-180, 180) — compare with wrap tolerance
    const phaseDiff = Math.abs(((h3.phaseDeg - expectedPhase + 540) % 360) - 180);
    assert.ok(phaseDiff < 1e-4, `phase ${h3.phaseDeg} vs ${expectedPhase}`);
    assert.ok(Math.abs(result.baseRadiusMm - 2.0) < 1e-6, `base ${result.baseRadiusMm}`);
    assert.ok(result.residualMm < 1e-9, `residual ${result.residualMm}`);
  });

  it("recovers a circle (harmonics drop out)", () => {
    const pts: DrawPoint[] = [];
    for (let i = 0; i < 64; i++) {
      const theta = (2.0 * Math.PI * i) / 64;
      pts.push({ theta, r: 5.0 });
    }
    const result = fitFourier(pts, 8);
    assert.ok(Math.abs(result.baseRadiusMm - 5.0) < 1e-6);
    assert.ok(result.harmonics.length === 0, `expected no harmonics, got ${result.harmonics.length}`);
    assert.ok(result.residualMm < 1e-9);
  });

  it("recovers a multi-harmonic curve", () => {
    // r = 2 + 0.6*sin(3 theta) + 0.35*cos(7 theta)
    const pts = sampleFrom(2.0, [
      { k: 3, a: 0.6, b: 0.0 },
      { k: 7, a: 0.0, b: 0.35 },
    ], 144);
    const result = fitFourier(pts, 10);
    assert.ok(Math.abs(result.baseRadiusMm - 2.0) < 1e-6);
    const h3 = result.harmonics.find((h) => h.k === 3);
    const h7 = result.harmonics.find((h) => h.k === 7);
    assert.ok(h3 && Math.abs(h3.amplitudeMm - 0.6) < 1e-6, `h3 amplitude ${h3?.amplitudeMm}`);
    assert.ok(h7 && Math.abs(h7.amplitudeMm - 0.35) < 1e-6, `h7 amplitude ${h7?.amplitudeMm}`);
    assert.ok(result.residualMm < 1e-9);
  });

  it("fitted curve matches the source samples", () => {
    const pts = sampleFrom(2.5, [{ k: 5, a: 0.4, b: -0.2 }], 128);
    const result = fitFourier(pts, 8);
    for (const p of pts) {
      assert.ok(Math.abs(evaluateFitted(result, p.theta) - p.r) < 1e-6);
    }
  });

  it("rejects degenerate input", () => {
    assert.throws(() => fitFourier([], 8), /at least 3/);
    assert.throws(() => fitFourier([{ theta: 0, r: 1 }, { theta: 1, r: 1 }], 8), /at least 3/);
    assert.throws(() => fitFourier([{ theta: 0, r: 0 }, { theta: 1, r: 1 }, { theta: 2, r: 1 }], 8), /must be > 0/);
    assert.throws(() => fitFourier(sampleFrom(2, [], 10), 0), /integer in \[1, 24\]/);
    assert.throws(() => fitFourier(sampleFrom(2, [], 10), 25), /integer in \[1, 24\]/);
  });

  it("fitted fourier shape works through the real fourier() fn", () => {
    // The exact integration point: the drawn shape becomes a kind: "fourier"
    // shape consumed by the geometry core.
    const pts = sampleFrom(2.2, [{ k: 4, a: 0.45, b: 0.25 }], 128);
    const result = fitFourier(pts, 8);
    const shape = fourier(
      result.baseRadiusMm,
      result.harmonics.map((h) => ({ k: h.k, amplitudeMm: h.amplitudeMm, phaseDeg: h.phaseDeg })),
    );
    for (const p of pts) {
      assert.ok(Math.abs(shape(p.theta) - p.r) < 1e-6, `at theta=${p.theta}`);
    }
    // The shape must also be positive everywhere (server-side validation).
    for (let i = 0; i < 256; i++) {
      const theta = (2.0 * Math.PI * i) / 256;
      assert.ok(shape(theta) > 0);
    }
  });

  it("harmonic order 24 still fits (max UI order)", () => {
    const pts = sampleFrom(1.5, [
      { k: 2, a: 0.2, b: 0.1 },
      { k: 9, a: -0.15, b: 0.2 },
    ], 256);
    const result = fitFourier(pts, 24);
    assert.ok(result.residualMm < 1e-9);
  });
});
