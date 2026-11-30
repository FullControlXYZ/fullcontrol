/**
 * Cross-section canvas: draws the interpolated morph section at height u
 * (world-space, like a top-down view of the toolpath). Pure SVG, re-renders
 * live while the user drags any controlling control — no re-fetch.
 *
 * Draw mode: click/drag on the canvas to place control points on the polar
 * canvas (r, theta) — at least 8 points, closed automatically. The "Fit"
 * button least-squares fits the drawn curve to a parametric fourier shape
 * (R0 + sum_k [a_k sin(k theta) + b_k cos(k theta)]); "Apply" replaces the
 * selected keyframe's shape with the fitted fourier shape — an ordinary
 * data-only fourier shape the server never knows was drawn.
 */

import { useEffect, useMemo, useRef, useState } from "react";
import { sectionPoints } from "../lib/geometry/pipeline";
import { continuousTwistDeg } from "../lib/geometry/twist";
import { KeyframeTrack } from "../lib/geometry/morph";
import { fitFourier, evaluateFitted, type DrawPoint, type FitResult } from "../lib/geometry/fit";
import type { MorphDesign, Point3 } from "../lib/geometry/pipeline";
import type { FourierShape } from "../types";
import NumberField from "./NumberField";

interface SectionCanvasProps {
  design: MorphDesign | null;
  u: number;
  samples?: number;
  onHeightChange?: (u: number) => void;
  drawMode?: boolean;
  onDrawModeChange?: (active: boolean) => void;
  onApplyDraw?: (shape: FourierShape) => void;
}

function pathFromPoints(points: Point3[], cx: number, cy: number, scale: number): string {
  return points
    .map(([x, y], i) => `${i === 0 ? "M" : "L"}${(cx + x * scale).toFixed(2)},${(cy - y * scale).toFixed(2)}`)
    .join(" ") + " Z";
}

function profileRadiusAt(design: MorphDesign, u: number): number {
  const profile = design.profile ?? [];
  if (profile.length === 0) return 1.0;
  const sorted = [...profile].sort((a, b) => a.heightFraction - b.heightFraction);
  if (u <= sorted[0].heightFraction) return sorted[0].radiusMm;
  if (u >= sorted[sorted.length - 1].heightFraction) return sorted[sorted.length - 1].radiusMm;
  for (let i = 1; i < sorted.length; i++) {
    const f0 = sorted[i - 1].heightFraction;
    const f1 = sorted[i].heightFraction;
    if (u <= f1) {
      const span = f1 - f0;
      const w = span === 0 ? 0 : (u - f0) / span;
      return sorted[i - 1].radiusMm + w * (sorted[i].radiusMm - sorted[i - 1].radiusMm);
    }
  }
  return sorted[sorted.length - 1].radiusMm;
}

function pointPath(points: DrawPoint[], cx: number, cy: number, scale: number): string {
  const pts = points
    .map((p) => {
      const x = cx + p.r * Math.cos(p.theta) * scale;
      const y = cy - p.r * Math.sin(p.theta) * scale;
      return `${x.toFixed(2)},${y.toFixed(2)}`;
    })
    .join(" L");
  return `M${pts} Z`;
}

const MIN_DRAW_POINTS = 8;

export default function SectionCanvas({
  design,
  u,
  samples = 128,
  onHeightChange,
  drawMode = false,
  onDrawModeChange,
  onApplyDraw,
}: SectionCanvasProps) {
  const [points, setPoints] = useState<DrawPoint[]>([]);
  const [k, setK] = useState(8);
  const [fitResult, setFitResult] = useState<FitResult | null>(null);
  const [fitError, setFitError] = useState<string | null>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const dragIndexRef = useRef<number | null>(null);
  const drawingRef = useRef(false);

  // Reset the draw state whenever the mode exits.
  useEffect(() => {
    if (!drawMode) {
      setPoints([]);
      setFitResult(null);
      setFitError(null);
    }
  }, [drawMode]);

  const computed = useMemo(() => {
    if (!design) return null;
    const clamped = Math.max(0, Math.min(1, u));
    const totalTurns = design.heightMm / design.risePerTurnMm;
    const tTurn = clamped * totalTurns;
    const track = new KeyframeTrack(design.keyframes);
    const { segmentIndex, easedT, rotationDeg } = track.evaluate(clamped);
    const rotationTotalDeg = rotationDeg + continuousTwistDeg(design.twistPerTurnDeg ?? 0, tTurn);

    let points: Point3[] | null = null;
    let error: string | null = null;
    try {
      points = sectionPoints(design, clamped, samples);
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    }

    const radii = points ? points.map(([x, y]) => Math.hypot(x, y)) : [];
    const maxR = radii.length ? Math.max(...radii) : 1;
    const minR = radii.length ? Math.min(...radii) : 0;
    return { clamped, segmentIndex, easedT, rotationTotalDeg, points, maxR, minR, error };
  }, [design, u, samples]);

  if (!design) {
    return (
      <div className="section-canvas">
        <p className="hint">Switch the generator to morph-mesh to preview the morphed section.</p>
      </div>
    );
  }

  const maxR = Math.max(computed?.maxR ?? 1, 1) * 1.18;
  const scale = 86 / maxR; // fit in the 200x200 viewBox with padding
  const rAtU = profileRadiusAt(design, computed?.clamped ?? u); // profile radius at the scrubbed height (mm, world)
  const worldToShape = (rMm: number) => rMm / rAtU;
  const shapeToWorld = (rShape: number) => rShape * rAtU;
  const svgPath = computed?.points ? pathFromPoints(computed.points, 100, 100, scale) : null;

  const clientToPolar = (clientX: number, clientY: number): DrawPoint | null => {
    const svg = svgRef.current;
    if (!svg) return null;
    const rect = svg.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return null;
    const xSvg = ((clientX - rect.left) / rect.width) * 200;
    const ySvg = ((clientY - rect.top) / rect.height) * 200;
    const worldX = (xSvg - 100) / scale;
    const worldY = (100 - ySvg) / scale;
    const r = Math.hypot(worldX, worldY);
    if (r <= 0.01) return null;
    return { theta: Math.atan2(worldY, worldX), r };
  };

  const handlePointerDown = (e: React.PointerEvent<SVGSVGElement>) => {
    if (!drawMode) return;
    const polar = clientToPolar(e.clientX, e.clientY);
    if (!polar) return;
    // Find a nearby existing point to drag.
    const svg = svgRef.current;
    if (!svg) return;
    const rect = svg.getBoundingClientRect();
    const xSvg = ((e.clientX - rect.left) / rect.width) * 200;
    const ySvg = ((e.clientY - rect.top) / rect.height) * 200;
    let dragged = -1;
    for (let i = 0; i < points.length; i++) {
      const px = 100 + points[i].r * Math.cos(points[i].theta) * scale;
      const py = 100 - points[i].r * Math.sin(points[i].theta) * scale;
      if (Math.hypot(px - xSvg, py - ySvg) < 9) { dragged = i; break; }
    }
    (e.target as Element).setPointerCapture?.(e.pointerId);
    if (dragged >= 0) {
      dragIndexRef.current = dragged;
    } else {
      drawingRef.current = true;
      setPoints([...points, polar]);
      setFitResult(null);
    }
    setFitError(null);
  };

  const handlePointerMove = (e: React.PointerEvent<SVGSVGElement>) => {
    if (!drawMode) return;
    const svg = svgRef.current;
    if (!svg) return;
    const rect = svg.getBoundingClientRect();
    const xSvg = ((e.clientX - rect.left) / rect.width) * 200;
    const ySvg = ((e.clientY - rect.top) / rect.height) * 200;

    if (dragIndexRef.current !== null) {
      const polar = clientToPolar(e.clientX, e.clientY);
      if (!polar) return;
      const next = points.map((p, i) => (i === dragIndexRef.current ? polar : p));
      setPoints(next);
      setFitResult(null);
      return;
    }
    if (drawingRef.current) {
      const polar = clientToPolar(e.clientX, e.clientY);
      if (!polar) return;
      const last = points[points.length - 1];
      if (!last) return;
      const lastPx = 100 + last.r * Math.cos(last.theta) * scale;
      const lastPy = 100 - last.r * Math.sin(last.theta) * scale;
      if (Math.hypot(lastPx - xSvg, lastPy - ySvg) > 9) {
        setPoints([...points, polar]);
        setFitResult(null);
      }
    }
  };

  const handlePointerUp = () => {
    dragIndexRef.current = null;
    drawingRef.current = false;
  };

  const runFit = () => {
    setFitError(null);
    try {
      // Shape units: the fitted shape is a fourier shape whose radius is
      // multiplied by the profile radius at every height. Divide the drawn
      // world radii by R(z) so the applied shape lands at the drawn size.
      const shapePoints: DrawPoint[] = points.map((p) => ({ theta: p.theta, r: worldToShape(p.r) }));
      const result = fitFourier(shapePoints, k);
      // Report the fitted shape's minimum radius so the user sees it before applying.
      let minR = Infinity;
      for (let i = 0; i < 256; i++) {
        const theta = (2.0 * Math.PI * i) / 256;
        minR = Math.min(minR, evaluateFitted(result, theta));
      }
      if (minR <= 0.0) {
        setFitError(`fitted shape dips to ${minR.toFixed(3)} shape units — the server would reject it (radius must stay > 0)`);
        setFitResult(null);
        return;
      }
      setFitResult(result);
    } catch (e) {
      setFitError(e instanceof Error ? e.message : String(e));
      setFitResult(null);
    }
  };

  const applyFit = () => {
    if (!fitResult || !onApplyDraw) return;
    onApplyDraw({
      kind: "fourier",
      baseRadiusMm: fitResult.baseRadiusMm,
      harmonics: fitResult.harmonics.map((h) => ({ k: h.k, amplitudeMm: h.amplitudeMm, phaseDeg: h.phaseDeg })),
    });
  };

  const fittedPath = useMemo(() => {
    if (!fitResult) return null;
    const pts = [];
    for (let i = 0; i < 128; i++) {
      const theta = (2.0 * Math.PI * i) / 128;
      const r = shapeToWorld(evaluateFitted(fitResult, theta));
      pts.push({ theta, r });
    }
    return pointPath(pts, 100, 100, scale);
  }, [fitResult, scale, rAtU]);

  return (
    <div className="section-canvas">
      <div className="section-canvas-head">
        <span className="section-canvas-title">Section preview</span>
        <button
          type="button"
          className={`ghost-btn draw-btn${drawMode ? " active" : ""}`}
          onClick={() => onDrawModeChange?.(!drawMode)}
        >
          {drawMode ? "Exit draw" : "Draw"}
        </button>
        <span className="section-canvas-meta">
          u = {computed ? computed.clamped.toFixed(2) : "—"}
          {computed && !computed.error && !drawMode && (
            <>
              {" · "}seg {computed.segmentIndex + 1} · rotation {computed.rotationTotalDeg.toFixed(1)}°
              {" · "}r {computed.minR.toFixed(1)}–{computed.maxR.toFixed(1)} mm
            </>
          )}
        </span>
      </div>
      <svg
        ref={svgRef}
        viewBox="0 0 200 200"
        className={`section-canvas-svg${drawMode ? " draw-mode" : ""}`}
        role="img"
        aria-label="Morphed cross-section"
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerLeave={handlePointerUp}
      >
        <line x1="100" y1="10" x2="100" y2="190" className="section-axis" />
        <line x1="10" y1="100" x2="190" y2="100" className="section-axis" />
        {!drawMode && svgPath ? (
          <path d={svgPath} className="section-shape" />
        ) : !drawMode ? (
          <circle cx="100" cy="100" r="70" className="section-shape" fillOpacity="0.06" />
        ) : null}
        {drawMode && points.length >= 2 && <path d={pointPath(points, 100, 100, scale)} className="section-drawn" />}
        {drawMode && fittedPath && <path d={fittedPath} className="section-fitted" />}
        {drawMode && points.map((p, i) => (
          <circle
            key={i}
            cx={100 + p.r * Math.cos(p.theta) * scale}
            cy={100 - p.r * Math.sin(p.theta) * scale}
            r="3"
            className="section-draw-dot"
          />
        ))}
      </svg>
      {drawMode ? (
        <div className="draw-panel">
          <p className="hint">
            Click or drag to place control points (closed automatically). {points.length} point{points.length === 1 ? "" : "s"}
            {points.length < MIN_DRAW_POINTS ? ` — at least ${MIN_DRAW_POINTS} required` : ""}.
          </p>
          <div className="field-row">
            <NumberField label="Harmonic order K" value={k} min={3} max={24} step={1} onChange={(v) => setK(Math.round(v))} />
            <button type="button" className="ghost-btn" onClick={runFit} disabled={points.length < MIN_DRAW_POINTS}>
              Fit
            </button>
            <button type="button" className="ghost-btn" onClick={() => setPoints([])} disabled={points.length === 0}>
              Clear
            </button>
          </div>
          {fitError && <p className="expression-error" role="alert">{fitError}</p>}
          {fitResult && (
            <>
              <p className="hint">
                Fitted: base {fitResult.baseRadiusMm.toFixed(3)} shape units ({shapeToWorld(fitResult.baseRadiusMm).toFixed(1)} mm at this height) · {fitResult.harmonics.length} harmonics · RMS residual {(shapeToWorld(fitResult.residualMm)).toFixed(3)} mm
              </p>
              <div className="button-row">
                <button type="button" className="ghost-btn" onClick={applyFit}>
                  Apply to keyframe
                </button>
                <button type="button" className="ghost-btn" onClick={() => onDrawModeChange?.(false)}>
                  Cancel
                </button>
              </div>
            </>
          )}
        </div>
      ) : computed?.error ? (
        <p className="section-canvas-error">Section invalid: {computed.error}</p>
      ) : (
        <p className="hint">Top-down view of the toolpath at height u (world orientation).</p>
      )}
      {onHeightChange && !drawMode && (
        <label className="field field-inline">
          <span className="field-label">Height u</span>
          <input
            type="range"
            min={0}
            max={1}
            step={0.01}
            value={u}
            onChange={(e) => onHeightChange(Number(e.target.value))}
            aria-label="Section height"
          />
        </label>
      )}
    </div>
  );
}
