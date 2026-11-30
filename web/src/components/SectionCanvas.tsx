/**
 * Cross-section canvas: draws the interpolated morph section at height u
 * (world-space, like a top-down view of the toolpath). Pure SVG, re-renders
 * live while the user drags any controlling control — no re-fetch.
 */

import { useMemo } from "react";
import { sectionPoints } from "../lib/geometry/pipeline";
import { continuousTwistDeg } from "../lib/geometry/twist";
import { KeyframeTrack } from "../lib/geometry/morph";
import type { MorphDesign, Point3 } from "../lib/geometry/pipeline";

interface SectionCanvasProps {
  design: MorphDesign | null;
  u: number;
  samples?: number;
  onHeightChange?: (u: number) => void;
}

function pathFromPoints(points: Point3[], cx: number, cy: number, scale: number): string {
  return points
    .map(([x, y], i) => `${i === 0 ? "M" : "L"}${(cx + x * scale).toFixed(2)},${(cy - y * scale).toFixed(2)}`)
    .join(" ") + " Z";
}

export default function SectionCanvas({ design, u, samples = 128, onHeightChange }: SectionCanvasProps) {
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
  const svgPath = computed?.points ? pathFromPoints(computed.points, 100, 100, scale) : null;

  return (
    <div className="section-canvas">
      <div className="section-canvas-head">
        <span className="section-canvas-title">Section preview</span>
        <span className="section-canvas-meta">
          u = {computed ? computed.clamped.toFixed(2) : "—"}
          {computed && !computed.error && (
            <>
              {" · "}seg {computed.segmentIndex + 1} · rotation {computed.rotationTotalDeg.toFixed(1)}°
              {" · "}r {computed.minR.toFixed(1)}–{computed.maxR.toFixed(1)} mm
            </>
          )}
        </span>
      </div>
      <svg viewBox="0 0 200 200" className="section-canvas-svg" role="img" aria-label="Morphed cross-section">
        <line x1="100" y1="10" x2="100" y2="190" className="section-axis" />
        <line x1="10" y1="100" x2="190" y2="100" className="section-axis" />
        {svgPath ? (
          <path d={svgPath} className="section-shape" />
        ) : (
          <circle cx="100" cy="100" r="70" className="section-shape" fillOpacity="0.06" />
        )}
      </svg>
      {computed?.error ? (
        <p className="section-canvas-error">Section invalid: {computed.error}</p>
      ) : (
        <p className="hint">Top-down view of the toolpath at height u (world orientation).</p>
      )}
      {onHeightChange && (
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
