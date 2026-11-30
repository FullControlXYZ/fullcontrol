/**
 * Morph-shape editor: keyframe timeline + per-keyframe shape editors +
 * twist/wobble controls. Rendered only when the generator is morph-mesh.
 *
 * The timeline is an SVG strip: keyframes sit at their heightFraction.
 * The first keyframe stays at 0.0 and the last at 1.0 (schema requirement);
 * middle keyframes are clamped between their neighbours.
 */

import { useMemo, useRef } from "react";
import type { EasingName, ExpressionShape, FourierShape, FourierHarmonic, HeightModulation, MorphKeyframe, MorphShape, PolygonShape, ShapeBlock, SuperformulaShape, ThetaWarp, TwistOscillation, WobbleEnvelope, WobbleParams } from "../types";
import NumberField from "./NumberField";
import ExpressionParamEditor from "./ExpressionParamEditor";

interface MorphSectionProps {
  morphShape: MorphShape;
  selected: number;
  onSelectChange: (index: number) => void;
  onChange: (morphShape: MorphShape) => void;
}

const EASING_OPTIONS: Array<{ value: EasingName; label: string }> = [
  { value: "linear", label: "Linear" },
  { value: "smoothstep", label: "Smoothstep" },
  { value: "ease_in", label: "Ease in" },
  { value: "ease_out", label: "Ease out" },
  { value: "hold", label: "Hold" },
];

function defaultShape(kind: ShapeBlock["kind"]): ShapeBlock {
  switch (kind) {
    case "superformula":
      return { kind: "superformula", m: 4, a: 1, b: 1, n1: 2, n2: 2, n3: 2 };
    case "fourier":
      return { kind: "fourier", baseRadiusMm: 1, harmonics: [{ k: 3, amplitudeMm: 0.2, phaseDeg: 0 }] };
    case "polygon":
      return { kind: "polygon", sides: 5, cornerRadiusMm: 0 };
    case "expression":
      return { kind: "expression", expression: "2 + 0.5*sin(3*theta)" };
  }
}

export default function MorphSection({ morphShape, selected, onSelectChange, onChange }: MorphSectionProps) {
  const setSelected = onSelectChange;
  const svgRef = useRef<SVGSVGElement>(null);
  const draggingRef = useRef(false);

  const keyframes = useMemo(() => [...morphShape.keyframes].sort((a, b) => a.heightFraction - b.heightFraction), [morphShape.keyframes]);
  const sel = Math.min(Math.max(selected, 0), keyframes.length - 1);
  const kf = keyframes[sel];

  const setKeyframes = (next: MorphKeyframe[]) => {
    onChange({ ...morphShape, keyframes: next });
  };

  const updateKeyframe = (index: number, patch: Partial<MorphKeyframe>) => {
    const next = keyframes.map((k, i) => (i === index ? { ...k, ...patch } : k));
    setKeyframes(next);
  };

  const clampFraction = (index: number, fraction: number): number => {
    const prev = keyframes[index - 1];
    const next = keyframes[index + 1];
    let lo = index === 0 ? 0.0 : (prev ? prev.heightFraction + 0.02 : 0.0);
    let hi = index === keyframes.length - 1 ? 1.0 : (next ? next.heightFraction - 0.02 : 1.0);
    if (index === 0) { lo = 0.0; hi = 0.0; }
    if (index === keyframes.length - 1) { lo = 1.0; hi = 1.0; }
    return Math.max(lo, Math.min(hi, fraction));
  };

  const setFraction = (index: number, fraction: number) => {
    const next = [...keyframes];
    next[index] = { ...next[index], heightFraction: clampFraction(index, fraction) };
    setKeyframes(next);
  };

  const addKeyframe = () => {
    if (keyframes.length >= 32) return;
    const selKf = keyframes[sel];
    const successor = keyframes[sel + 1];
    const insertBeforeLast = !successor;
    const prev = keyframes[sel - 1];

    // Insert between the selected keyframe and its successor; if the selected
    // keyframe is the last one, insert just before it.
    const lo = insertBeforeLast ? (prev ? prev.heightFraction : 0.0) : selKf.heightFraction;
    const hi = insertBeforeLast ? selKf.heightFraction : successor.heightFraction;
    const newFrac = (lo + hi) / 2;
    if (hi - lo < 0.04) return; // no room for a new keyframe here

    const next = [...keyframes];
    const newKeyframe: MorphKeyframe = {
      heightFraction: newFrac,
      rotationDeg: selKf.rotationDeg,
      easing: "smoothstep",
      shape: JSON.parse(JSON.stringify(selKf.shape)) as ShapeBlock,
      scaleX: selKf.scaleX ?? 1.0,
      scaleY: selKf.scaleY ?? 1.0,
    };
    const insertIndex = insertBeforeLast ? sel : sel + 1;
    next.splice(insertIndex, 0, newKeyframe);
    setKeyframes(next);
    setSelected(insertIndex);
  };

  const removeKeyframe = () => {
    if (keyframes.length <= 2) return;
    if (sel === 0 || sel === keyframes.length - 1) return; // boundary keyframes are required
    const next = keyframes.filter((_, i) => i !== sel);
    setKeyframes(next);
    setSelected(Math.max(0, Math.min(next.length - 1, sel - 1)));
  };

  const updateShape = (patch: Partial<ShapeBlock>) => {
    const next = keyframes.map((k, i) => (i === sel ? { ...k, shape: { ...k.shape, ...patch } as ShapeBlock } : k));
    setKeyframes(next);
  };

  const changeShapeKind = (kind: ShapeBlock["kind"]) => {
    updateKeyframe(sel, { shape: defaultShape(kind) });
  };

  const updateHarmonics = (harmonics: FourierHarmonic[]) => {
    updateShape({ harmonics } as Partial<FourierShape>);
  };

  const addHarmonic = () => {
    const current = (kf.shape as FourierShape).harmonics ?? [];
    updateHarmonics([...current, { k: current.length + 1, amplitudeMm: 0.1, phaseDeg: 0 }]);
  };

  const removeHarmonic = (index: number) => {
    const current = (kf.shape as FourierShape).harmonics ?? [];
    updateHarmonics(current.filter((_, i) => i !== index));
  };

  const updateHarmonic = (index: number, patch: Partial<FourierHarmonic>) => {
    const current = (kf.shape as FourierShape).harmonics ?? [];
    updateHarmonics(current.map((h, i) => (i === index ? { ...h, ...patch } : h)));
  };

  const updateWobble = (which: "radialWobble" | "zWobble", patch: Partial<WobbleParams>) => {
    const current = morphShape[which] ?? { amplitudeMm: 0.5, lobes: 6, phaseDeg: 0, perTurnPhaseDeg: 0 };
    onChange({ ...morphShape, [which]: { ...current, ...patch } });
  };

  // Toggles preserve the user's previous settings — toggling off keeps them in
  // a ref, re-enabling restores them instead of resetting to defaults.
  const savedRadialWobble = useRef<WobbleParams | null>(null);
  const savedZWobble = useRef<WobbleParams | null>(null);
  const savedHeightModulation = useRef<HeightModulation | null>(null);
  const savedThetaWarp = useRef<ThetaWarp | null>(null);
  const savedTwistOscillation = useRef<TwistOscillation | null>(null);

  const toggleWobble = (which: "radialWobble" | "zWobble", enabled: boolean) => {
    const saved = which === "radialWobble" ? savedRadialWobble : savedZWobble;
    if (enabled) {
      onChange({ ...morphShape, [which]: saved.current ?? { amplitudeMm: 0.5, lobes: 6, phaseDeg: 0, perTurnPhaseDeg: 0, envelope: "constant" } });
    } else {
      saved.current = morphShape[which];
      onChange({ ...morphShape, [which]: null });
    }
  };

  const toggleHeightModulation = (enabled: boolean) => {
    if (enabled) {
      onChange({ ...morphShape, heightModulation: savedHeightModulation.current ?? { expression: "0.4*sin(4*theta)*sin(pi*u)" } });
    } else {
      savedHeightModulation.current = morphShape.heightModulation;
      onChange({ ...morphShape, heightModulation: null });
    }
  };

  const updateHeightModulation = (patch: Partial<HeightModulation>) => {
    const current = morphShape.heightModulation ?? { expression: "" };
    onChange({ ...morphShape, heightModulation: { ...current, ...patch } });
  };

  const toggleThetaWarp = (enabled: boolean) => {
    if (enabled) {
      onChange({ ...morphShape, thetaWarp: savedThetaWarp.current ?? { expression: "0.5*sin(3*theta)" } });
    } else {
      savedThetaWarp.current = morphShape.thetaWarp;
      onChange({ ...morphShape, thetaWarp: null });
    }
  };

  const updateThetaWarp = (patch: Partial<ThetaWarp>) => {
    const current = morphShape.thetaWarp ?? { expression: "" };
    onChange({ ...morphShape, thetaWarp: { ...current, ...patch } });
  };

  const toggleTwistOscillation = (enabled: boolean) => {
    if (enabled) {
      onChange({ ...morphShape, twistOscillation: savedTwistOscillation.current ?? { amplitudeDeg: 20, cycles: 2, phaseDeg: 0 } });
    } else {
      savedTwistOscillation.current = morphShape.twistOscillation;
      onChange({ ...morphShape, twistOscillation: null });
    }
  };

  const updateTwistOscillation = (patch: Partial<TwistOscillation>) => {
    const current = morphShape.twistOscillation ?? { amplitudeDeg: 20, cycles: 2, phaseDeg: 0 };
    onChange({ ...morphShape, twistOscillation: { ...current, ...patch } });
  };

  // --- timeline drag ---
  const fractionFromPointer = (clientX: number): number => {
    const svg = svgRef.current;
    if (!svg) return 0;
    const rect = svg.getBoundingClientRect();
    const xSvg = ((clientX - rect.left) / rect.width) * 300;
    return Math.max(0, Math.min(1, (xSvg - 8) / 284));
  };

  const onMarkerPointerDown = (e: React.PointerEvent, index: number) => {
    e.preventDefault();
    setSelected(index);
    if (index === 0 || index === keyframes.length - 1) return; // boundary keyframes are fixed
    draggingRef.current = true;
    (e.currentTarget as Element).setPointerCapture(e.pointerId);
  };

  const onMarkerPointerMove = (e: React.PointerEvent) => {
    if (!draggingRef.current) return;
    setFraction(sel, fractionFromPointer(e.clientX));
  };

  const onMarkerPointerUp = () => {
    draggingRef.current = false;
  };

  const selFraction = kf.heightFraction;

  return (
    <div className="morph-section">
      {/* --- timeline --- */}
      <div className="morph-timeline-wrap">
        <svg
          ref={svgRef}
          viewBox="0 0 300 36"
          className="morph-timeline"
          role="slider"
          aria-label="Keyframe timeline"
        >
          <line x1="8" y1="18" x2="292" y2="18" className="morph-timeline-track" />
          <line x1="8" y1="8" x2="8" y2="28" className="morph-timeline-bound" />
          <line x1="292" y1="8" x2="292" y2="28" className="morph-timeline-bound" />
          {keyframes.map((k, i) => {
            const x = 8 + k.heightFraction * 284;
            const isSel = i === sel;
            const boundary = i === 0 || i === keyframes.length - 1;
            return (
              <g
                key={i}
                className="morph-marker"
                onPointerDown={(e) => onMarkerPointerDown(e, i)}
                onPointerMove={onMarkerPointerMove}
                onPointerUp={onMarkerPointerUp}
                onPointerCancel={onMarkerPointerUp}
                style={{ cursor: boundary ? "default" : "grab" }}
              >
                <circle cx={x} cy={18} r={isSel ? 9 : 6} className={isSel ? "morph-marker-dot morph-marker-selected" : "morph-marker-dot"} />
                <circle cx={x} cy={18} r={isSel ? 9 : 6} fill="transparent" />
              </g>
            );
          })}
        </svg>
        <p className="hint">
          Drag a marker to change its height. The first and last keyframes are anchored at 0% and 100%.
        </p>
      </div>

      {/* --- keyframe editor --- */}
      <div className="field-row">
        <NumberField
          label={`Keyframe ${sel + 1} height`}
          value={selFraction}
          min={0}
          max={1}
          step={0.05}
          onChange={(v) => setFraction(sel, v)}
        />
        <NumberField
          label="Rotation"
          value={kf.rotationDeg}
          min={-3600}
          max={3600}
          step={1}
          unit="°"
          onChange={(v) => updateKeyframe(sel, { rotationDeg: v })}
        />
        <NumberField
          label="Scale X"
          value={kf.scaleX ?? 1.0}
          min={0.1}
          max={3.0}
          step={0.05}
          onChange={(v) => updateKeyframe(sel, { scaleX: v })}
        />
        <NumberField
          label="Scale Y"
          value={kf.scaleY ?? 1.0}
          min={0.1}
          max={3.0}
          step={0.05}
          onChange={(v) => updateKeyframe(sel, { scaleY: v })}
        />
      </div>
      <p className="hint">Scale X/Y stretch the section along x and y after the morph — a circle becomes an ellipse.</p>
      <label className="field">
        <span className="field-label">Easing (segment → next keyframe)</span>
        <select value={kf.easing} onChange={(e) => updateKeyframe(sel, { easing: e.target.value as EasingName })}>
          {EASING_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>{o.label}</option>
          ))}
        </select>
      </label>

      {/* --- shape editor --- */}
      <label className="field">
        <span className="field-label">Shape kind</span>
        <select value={kf.shape.kind} onChange={(e) => changeShapeKind(e.target.value as ShapeBlock["kind"])}>
          <option value="superformula">Superformula</option>
          <option value="fourier">Fourier</option>
          <option value="polygon">Polygon</option>
          <option value="expression">Expression</option>
        </select>
      </label>

      {kf.shape.kind === "superformula" && (
        <div className="shape-editor">
          <div className="field-row">
            <NumberField label="m (lobes)" value={(kf.shape as SuperformulaShape).m} min={0.1} max={64} step={0.5} onChange={(v) => updateShape({ m: v })} />
            <NumberField label="a" value={(kf.shape as SuperformulaShape).a} min={0.1} max={500} step={0.1} onChange={(v) => updateShape({ a: v })} />
          </div>
          <div className="field-row">
            <NumberField label="b" value={(kf.shape as SuperformulaShape).b} min={0.1} max={500} step={0.1} onChange={(v) => updateShape({ b: v })} />
            <NumberField label="n1" value={(kf.shape as SuperformulaShape).n1} min={0.01} max={100} step={0.1} onChange={(v) => updateShape({ n1: v })} />
          </div>
          <div className="field-row">
            <NumberField label="n2" value={(kf.shape as SuperformulaShape).n2} min={0.01} max={100} step={0.1} onChange={(v) => updateShape({ n2: v })} />
            <NumberField label="n3" value={(kf.shape as SuperformulaShape).n3} min={0.01} max={100} step={0.1} onChange={(v) => updateShape({ n3: v })} />
          </div>
        </div>
      )}

      {kf.shape.kind === "fourier" && (
        <div className="shape-editor">
          <NumberField
            label="Base radius"
            value={(kf.shape as FourierShape).baseRadiusMm}
            min={0.1}
            max={500}
            step={0.1}
            unit="mm"
            onChange={(v) => updateShape({ baseRadiusMm: v })}
          />
          {((kf.shape as FourierShape).harmonics ?? []).map((h, i) => (
            <div className="harmonic-row" key={i}>
              <span className="harmonic-label">k={h.k}</span>
              <NumberField label="Amplitude" value={h.amplitudeMm} min={-100} max={100} step={0.05} unit="mm" onChange={(v) => updateHarmonic(i, { amplitudeMm: v })} />
              <NumberField label="Phase" value={h.phaseDeg} min={-360} max={360} step={1} unit="°" onChange={(v) => updateHarmonic(i, { phaseDeg: v })} />
              <NumberField label="k" value={h.k} min={1} max={200} step={1} onChange={(v) => updateHarmonic(i, { k: Math.round(v) })} />
              <button type="button" className="icon-btn" aria-label="Remove harmonic" onClick={() => removeHarmonic(i)}>×</button>
            </div>
          ))}
          <button type="button" className="ghost-btn" onClick={addHarmonic}>
            + Add harmonic
          </button>
        </div>
      )}

      {kf.shape.kind === "polygon" && (
        <div className="shape-editor">
          <div className="field-row">
            <NumberField label="Sides" value={(kf.shape as PolygonShape).sides} min={3} max={64} step={1} onChange={(v) => updateShape({ sides: Math.round(v) })} />
            <NumberField label="Corner radius" value={(kf.shape as PolygonShape).cornerRadiusMm} min={0} max={50} step={0.01} unit="mm" onChange={(v) => updateShape({ cornerRadiusMm: v })} />
          </div>
        </div>
      )}

      {kf.shape.kind === "expression" && (
        <div className="shape-editor">
          <ExpressionParamEditor
            value={(kf.shape as ExpressionShape).expression}
            onChange={(v) => updateShape({ expression: v })}
          />
        </div>
      )}

      {/* --- keyframe add/remove --- */}
      <div className="button-row">
        <button type="button" className="ghost-btn" onClick={addKeyframe} disabled={keyframes.length >= 32}>
          + Add keyframe
        </button>
        <button
          type="button"
          className="ghost-btn"
          onClick={removeKeyframe}
          disabled={keyframes.length <= 2 || sel === 0 || sel === keyframes.length - 1}
        >
          Remove keyframe
        </button>
      </div>

      {/* --- twist --- */}
      <NumberField
        label="Twist"
        value={morphShape.twist?.perTurnDeg ?? 0}
        min={-720}
        max={720}
        step={0.5}
        unit="°/turn"
        onChange={(v) => onChange({ ...morphShape, twist: { perTurnDeg: v } })}
      />

      {/* --- radial wobble --- */}
      <div className="wobble-block">
        <label className="wobble-toggle">
          <input type="checkbox" checked={morphShape.radialWobble !== null} onChange={(e) => toggleWobble("radialWobble", e.target.checked)} />
          <span>Radial wobble</span>
        </label>
        {morphShape.radialWobble && (
          <>
            <div className="field-row">
              <NumberField label="Amplitude" value={morphShape.radialWobble.amplitudeMm} min={0} max={100} step={0.1} unit="mm" onChange={(v) => updateWobble("radialWobble", { amplitudeMm: v })} />
              <NumberField label="Lobes" value={morphShape.radialWobble.lobes} min={0} max={500} step={0.5} onChange={(v) => updateWobble("radialWobble", { lobes: v })} />
            </div>
            <div className="field-row">
              <NumberField label="Phase" value={morphShape.radialWobble.phaseDeg} min={-360} max={360} step={1} unit="°" onChange={(v) => updateWobble("radialWobble", { phaseDeg: v })} />
              <NumberField label="Per-turn phase" value={morphShape.radialWobble.perTurnPhaseDeg} min={-360} max={360} step={1} unit="°" onChange={(v) => updateWobble("radialWobble", { perTurnPhaseDeg: v })} />
            </div>
            <label className="field">
              <span className="field-label">Envelope</span>
              <select
                value={morphShape.radialWobble.envelope ?? "constant"}
                onChange={(e) => updateWobble("radialWobble", { envelope: e.target.value as WobbleEnvelope })}
              >
                <option value="constant">Constant (uniform)</option>
                <option value="taperIn">Taper in (fade in from bottom)</option>
                <option value="taperOut">Taper out (fade out toward top)</option>
                <option value="bell">Bell (peaks mid-height)</option>
                <option value="sine">Sine (peaks at 25% height)</option>
              </select>
            </label>
            <label className="field">
              <span className="field-label">Source</span>
              <select
                value={morphShape.radialWobble.source ?? "sine"}
                onChange={(e) => updateWobble("radialWobble", { source: e.target.value as "sine" | "noise" })}
              >
                <option value="sine">Sine</option>
                <option value="noise">Noise (seeded)</option>
              </select>
            </label>
            {(morphShape.radialWobble.source ?? "sine") === "noise" && (
              <div className="field-row">
                <NumberField label="Scale" value={morphShape.radialWobble.scale ?? 1.0} min={0.1} max={10} step={0.1} onChange={(v) => updateWobble("radialWobble", { scale: v })} />
                <NumberField label="Octaves" value={morphShape.radialWobble.octaves ?? 1} min={1} max={6} step={1} onChange={(v) => updateWobble("radialWobble", { octaves: v })} />
                <NumberField label="Seed" value={morphShape.radialWobble.seed ?? 0} min={0} max={99999} step={1} onChange={(v) => updateWobble("radialWobble", { seed: v })} />
              </div>
            )}
          </>
        )}
      </div>

      {/* --- z wobble --- */}
      <div className="wobble-block">
        <label className="wobble-toggle">
          <input type="checkbox" checked={morphShape.zWobble !== null} onChange={(e) => toggleWobble("zWobble", e.target.checked)} />
          <span>Z wobble (not print-validated)</span>
        </label>
        {morphShape.zWobble && (
          <>
            <div className="field-row">
              <NumberField label="Amplitude" value={morphShape.zWobble.amplitudeMm} min={0} max={100} step={0.1} unit="mm" onChange={(v) => updateWobble("zWobble", { amplitudeMm: v })} />
              <NumberField label="Lobes" value={morphShape.zWobble.lobes} min={0} max={500} step={0.5} onChange={(v) => updateWobble("zWobble", { lobes: v })} />
            </div>
            <div className="field-row">
              <NumberField label="Phase" value={morphShape.zWobble.phaseDeg} min={-360} max={360} step={1} unit="°" onChange={(v) => updateWobble("zWobble", { phaseDeg: v })} />
              <NumberField label="Per-turn phase" value={morphShape.zWobble.perTurnPhaseDeg} min={-360} max={360} step={1} unit="°" onChange={(v) => updateWobble("zWobble", { perTurnPhaseDeg: v })} />
            </div>
            <label className="field">
              <span className="field-label">Envelope</span>
              <select
                value={morphShape.zWobble.envelope ?? "constant"}
                onChange={(e) => updateWobble("zWobble", { envelope: e.target.value as WobbleEnvelope })}
              >
                <option value="constant">Constant (uniform)</option>
                <option value="taperIn">Taper in (fade in from bottom)</option>
                <option value="taperOut">Taper out (fade out toward top)</option>
                <option value="bell">Bell (peaks mid-height)</option>
                <option value="sine">Sine (peaks at 25% height)</option>
              </select>
            </label>
            <label className="field">
              <span className="field-label">Source</span>
              <select
                value={morphShape.zWobble.source ?? "sine"}
                onChange={(e) => updateWobble("zWobble", { source: e.target.value as "sine" | "noise" })}
              >
                <option value="sine">Sine</option>
                <option value="noise">Noise (seeded)</option>
              </select>
            </label>
            {(morphShape.zWobble.source ?? "sine") === "noise" && (
              <div className="field-row">
                <NumberField label="Scale" value={morphShape.zWobble.scale ?? 1.0} min={0.1} max={10} step={0.1} onChange={(v) => updateWobble("zWobble", { scale: v })} />
                <NumberField label="Octaves" value={morphShape.zWobble.octaves ?? 1} min={1} max={6} step={1} onChange={(v) => updateWobble("zWobble", { octaves: v })} />
                <NumberField label="Seed" value={morphShape.zWobble.seed ?? 0} min={0} max={99999} step={1} onChange={(v) => updateWobble("zWobble", { seed: v })} />
              </div>
            )}
          </>
        )}
      </div>

      {/* --- morph blend mode --- */}
      <div className="wobble-block">
        <label className="field">
          <span className="field-label">Blend mode</span>
          <select
            value={morphShape.blendMode ?? "radius"}
            onChange={(e) => onChange({ ...morphShape, blendMode: e.target.value as "radius" | "cartesian" | "superellipse" })}
          >
            <option value="radius">Radius (linear blend)</option>
            <option value="cartesian">Cartesian (pointwise, no alignment)</option>
            <option value="superellipse">Superellipse (metaball bulge)</option>
          </select>
        </label>
        {(morphShape.blendMode ?? "radius") === "superellipse" && (
          <div className="field-row">
            <NumberField label="Exponent k" value={morphShape.blendExponent ?? 1.0} min={1} max={8} step={0.5} onChange={(v) => onChange({ ...morphShape, blendExponent: v })} />
          </div>
        )}
        {(morphShape.blendMode ?? "radius") === "cartesian" && (
          <p className="hint">Pointwise cartesian interpolation — no feature alignment, so the peaks sweep during the morph.</p>
        )}
        {(morphShape.blendMode ?? "radius") === "superellipse" && (
          <p className="hint">r = ((1-t)*r1^k + t*r2^k)^(1/k) — higher k bulges the radius beyond both shapes (metaball look).</p>
        )}
      </div>

      {/* --- twist oscillation --- */}
      <div className="wobble-block">
        <label className="wobble-toggle">
          <input type="checkbox" checked={morphShape.twistOscillation !== null} onChange={(e) => toggleTwistOscillation(e.target.checked)} />
          <span>Twist oscillation</span>
        </label>
        {morphShape.twistOscillation && (
          <div className="field-row">
            <NumberField label="Amplitude" value={morphShape.twistOscillation.amplitudeDeg} min={0} max={360} step={1} unit="°" onChange={(v) => updateTwistOscillation({ amplitudeDeg: v })} />
            <NumberField label="Cycles" value={morphShape.twistOscillation.cycles} min={0} max={20} step={0.5} onChange={(v) => updateTwistOscillation({ cycles: v })} />
            <NumberField label="Phase" value={morphShape.twistOscillation.phaseDeg} min={-360} max={360} step={1} unit="°" onChange={(v) => updateTwistOscillation({ phaseDeg: v })} />
          </div>
        )}
      </div>

      {/* --- theta warp --- */}
      <div className="wobble-block">
        <label className="wobble-toggle">
          <input type="checkbox" checked={morphShape.thetaWarp !== null} onChange={(e) => toggleThetaWarp(e.target.checked)} />
          <span>Theta warp (expression)</span>
        </label>
        {morphShape.thetaWarp && (
          <>
            <ExpressionParamEditor
              value={morphShape.thetaWarp.expression}
              onChange={(v) => updateThetaWarp({ expression: v })}
            />
            <p className="expression-hint">
              warp_rad = f(theta, u, t, z) ADDED to the world path angle — shears the nozzle around the section.
              Blocking when |warp| exceeds pi/2.
            </p>
          </>
        )}
      </div>

      {/* --- height modulation --- */}
      <div className="wobble-block">
        <label className="wobble-toggle">
          <input type="checkbox" checked={morphShape.heightModulation !== null} onChange={(e) => toggleHeightModulation(e.target.checked)} />
          <span>Height modulation (expression)</span>
        </label>
        {morphShape.heightModulation && (
          <>
            <ExpressionParamEditor
              value={morphShape.heightModulation.expression}
              onChange={(v) => updateHeightModulation({ expression: v })}
            />
            <p className="expression-hint">
              dz_mm = f(theta, u, t, z) added to the base z. Blocking when z leaves [0, heightMm];
              amber warning when z is non-monotonic within a turn.
            </p>
          </>
        )}
      </div>
    </div>
  );
}
