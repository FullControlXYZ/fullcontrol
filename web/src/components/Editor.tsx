import { useMemo, useState } from "react";
import type { GeneratorInfo, FourierShape, PrinterInfo, ProfilePoint, Project, MorphShape } from "../types";
import NumberField from "./NumberField";
import MorphSection from "./MorphSection";
import SectionCanvas from "./SectionCanvas";
import { projectToDesign } from "../lib/projectDesign";

const DEFAULT_MORPH_SHAPE: MorphShape = {
  keyframes: [
    { heightFraction: 0, rotationDeg: 0, easing: "smoothstep", shape: { kind: "superformula", m: 4, a: 1, b: 1, n1: 2, n2: 2, n3: 2 }, scaleX: 1, scaleY: 1 },
    { heightFraction: 1, rotationDeg: 0, easing: "smoothstep", shape: { kind: "superformula", m: 5, a: 1, b: 1, n1: 1, n2: 1, n3: 1 }, scaleX: 1, scaleY: 1 },
  ],
  twist: { perTurnDeg: 0 },
  radialWobble: null,
  zWobble: null,
  heightModulation: null,
  thetaWarp: null,
  twistOscillation: null,
  blendMode: "radius",
  blendExponent: 1.0,
};

interface ProfileEditorProps {
  profile: ProfilePoint[];
  onChange: (profile: ProfilePoint[]) => void;
}

function ProfileEditor({ profile, onChange }: ProfileEditorProps) {
  const update = (i: number, patch: Partial<ProfilePoint>) => {
    const next = profile.map((p, idx) => (idx === i ? { ...p, ...patch } : p));
    onChange(next);
  };
  const remove = (i: number) => {
    if (profile.length <= 1) return;
    onChange(profile.filter((_, idx) => idx !== i));
  };
  const add = () => {
    const last = profile[profile.length - 1];
    if (!last) {
      onChange([{ heightFraction: 0, radiusMm: 40 }]);
      return;
    }
    onChange([...profile, { heightFraction: Math.min(1, last.heightFraction + 0.25), radiusMm: last.radiusMm }]);
  };

  return (
    <div className="profile">
      {profile.map((p, i) => (
        <div className="profile-row" key={i}>
          <label className="field field-inline">
            <span className="field-label">Height fraction</span>
            <input
              type="number"
              min={0}
              max={1}
              step={0.05}
              value={p.heightFraction}
              onChange={(e) => {
                const n = Number(e.target.value);
                if (Number.isFinite(n)) update(i, { heightFraction: Math.max(0, Math.min(1, n)) });
              }}
            />
          </label>
          <label className="field field-inline">
            <span className="field-label">Radius</span>
            <input
              type="number"
              min={0.1}
              max={500}
              step={1}
              value={p.radiusMm}
              onChange={(e) => {
                const n = Number(e.target.value);
                if (Number.isFinite(n)) update(i, { radiusMm: Math.max(0.1, Math.min(500, n)) });
              }}
            />
          </label>
          <button type="button" className="icon-btn" aria-label="Remove profile point" disabled={profile.length <= 1} onClick={() => remove(i)}>
            ×
          </button>
        </div>
      ))}
      <button type="button" className="ghost-btn" onClick={add}>
        + Add silhouette point
      </button>
      <p className="hint">Control points (height fraction → radius). Linear interpolation between them.</p>
    </div>
  );
}

interface EditorProps {
  project: Project;
  onChange: (project: Project) => void;
  generators: GeneratorInfo[];
  printers: PrinterInfo[];
  onExportGcode: () => void;
  onExportProject: () => void;
  onImportProject: (file: File) => void;
  exporting: boolean;
  scrubberU: number;
  onScrubberChange: (u: number) => void;
}

export default function Editor({
  project,
  onChange,
  generators,
  printers,
  onExportGcode,
  onExportProject,
  onImportProject,
  exporting,
  scrubberU,
  onScrubberChange,
}: EditorProps) {
  const [selectedKeyframe, setSelectedKeyframe] = useState(0);
  const [drawMode, setDrawMode] = useState(false);

  const applyDrawnShape = (shape: FourierShape) => {
    const ms = project.morphShape;
    if (!ms) return;
    const keyframes = [...ms.keyframes];
    const sel = Math.min(Math.max(selectedKeyframe, 0), keyframes.length - 1);
    keyframes[sel] = { ...keyframes[sel], shape };
    onChange({ ...project, morphShape: { ...ms, keyframes } });
    setDrawMode(false);
  };

  const set = (patch: Partial<Project>) => onChange({ ...project, ...patch });
  const setShape = (patch: Partial<Project["shape"]>) => set({ shape: { ...project.shape, ...patch } });
  const setPattern = (patch: Partial<Project["pattern"]>) => set({ pattern: { ...project.pattern, ...patch } });
  const setPath = (patch: Partial<Project["path"]>) => set({ path: { ...project.path, ...patch } });
  const setExtrusion = (patch: Partial<Project["extrusion"]>) => set({ extrusion: { ...project.extrusion, ...patch } });
  const isMorph = project.generator.id === "morph-mesh";
  const morphDesign = useMemo(() => projectToDesign(project), [project]);

  return (
    <div className="editor">
      <section className="card">
        <h2>Design</h2>
        <label className="field">
          <span className="field-label">Name</span>
          <input
            type="text"
            value={project.name}
            maxLength={200}
            onChange={(e) => set({ name: e.target.value })}
          />
        </label>
        <label className="field">
          <span className="field-label">Generator</span>
          <select
            value={project.generator.id}
            onChange={(e) => {
              const id = e.target.value;
              const gen = generators.find((g) => g.id === id);
              set({ generator: { id, version: gen ? gen.version : project.generator.version } });
            }}
          >
            {generators.length === 0 && <option value={project.generator.id}>{project.generator.id}</option>}
            {generators.map((g) => (
              <option key={g.id} value={g.id}>
                {g.id} (v{g.version})
              </option>
            ))}
          </select>
        </label>
      </section>

      <section className="card">
        <h2>Printer</h2>
        <label className="field">
          <span className="field-label">Export profile</span>
          <select
            value={project.printerProfileId ?? ""}
            onChange={(e) => set({ printerProfileId: e.target.value || null })}
          >
            <option value="">Generic debug — no heating or homing</option>
            {printers.length === 0 && project.printerProfileId && (
              <option value={project.printerProfileId}>{project.printerProfileId}</option>
            )}
            {printers.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} ({p.status})
              </option>
            ))}
          </select>
        </label>
        {project.printerProfileId ? (
          <p className="hint">
            Official machine start/end sequences (heating, homing, AMS filament load, bed leveling)
            around the generated body.
          </p>
        ) : (
          <p className="hint">
            Debug export only: it has no heating, homing or filament load, so the printer follows
            the path without extruding. Select a printer profile for a printable job.
          </p>
        )}
      </section>

      {isMorph && (
        <section className="card">
          <h2>Morph shape</h2>
          {project.morphShape ? (
            <>
              <SectionCanvas
                design={morphDesign}
                u={scrubberU}
                onHeightChange={onScrubberChange}
                drawMode={drawMode}
                onDrawModeChange={setDrawMode}
                onApplyDraw={applyDrawnShape}
              />
              <MorphSection
                morphShape={project.morphShape}
                selected={selectedKeyframe}
                onSelectChange={setSelectedKeyframe}
                onChange={(ms) => set({ morphShape: ms })}
              />
            </>
          ) : (
            <div className="morph-empty">
              <p className="hint">
                The morph-mesh generator needs a morph shape: keyframes that define the section at each height.
              </p>
              <button type="button" className="ghost-btn" onClick={() => set({ morphShape: DEFAULT_MORPH_SHAPE })}>
                Enable morph shape
              </button>
            </div>
          )}
        </section>
      )}

      <section className="card">
        <h2>Silhouette</h2>
        <NumberField label="Total height" value={project.shape.heightMm} min={0.1} max={1000} step={1} unit="mm" onChange={(v) => setShape({ heightMm: v })} />
        <ProfileEditor profile={project.shape.profile} onChange={(profile) => setShape({ profile })} />
      </section>

      <section className="card">
        <h2>Ripple pattern</h2>
        {project.generator.id !== "ripple-mesh" && (
          <p className="hint">The ripple pattern is ignored by the {project.generator.id} generator.</p>
        )}
        <div className="field-row">
          <NumberField label="Ripples per turn" value={project.pattern.ripplesPerTurn} min={0} max={2000} step={1} onChange={(v) => setPattern({ ripplesPerTurn: Math.round(v) })} />
          <NumberField label="Amplitude" value={project.pattern.amplitudeMm} min={0} max={100} step={0.1} unit="mm" onChange={(v) => setPattern({ amplitudeMm: v })} />
        </div>
        <div className="field-row">
          <NumberField label="Phase offset" value={project.pattern.phaseOffsetDeg} min={-360} max={360} step={1} unit="°" onChange={(v) => setPattern({ phaseOffsetDeg: v })} />
          <NumberField label="Phase shift / turn" value={project.pattern.phaseShiftPerTurnDeg} min={-360} max={360} step={1} unit="°" onChange={(v) => setPattern({ phaseShiftPerTurnDeg: v })} />
        </div>
      </section>

      <section className="card">
        <h2>Path</h2>
        <NumberField label="Rise per turn" value={project.path.risePerTurnMm} min={0.01} max={50} step={0.1} unit="mm" onChange={(v) => setPath({ risePerTurnMm: v })} />
        <div className="field-row">
          <NumberField label="Start angle" value={project.path.startAngleDeg} min={-360} max={360} step={1} unit="°" onChange={(v) => setPath({ startAngleDeg: v })} />
          <NumberField label="Segments per turn" value={project.path.segmentsPerTurn} min={8} max={20000} step={8} onChange={(v) => setPath({ segmentsPerTurn: Math.round(v) })} />
        </div>
        <NumberField label="Segments per ripple" value={project.path.segmentsPerRipple} min={3} max={200} step={1} onChange={(v) => setPath({ segmentsPerRipple: Math.round(v) })} />
      </section>

      <section className="card">
        <h2>Extrusion</h2>
        <div className="field-row">
          <NumberField label="Width" value={project.extrusion.widthMm} min={0.1} max={5} step={0.05} unit="mm" onChange={(v) => setExtrusion({ widthMm: v })} />
          <NumberField label="Height" value={project.extrusion.heightMm} min={0.1} max={5} step={0.05} unit="mm" onChange={(v) => setExtrusion({ heightMm: v })} />
        </div>
        <div className="field-row">
          <NumberField label="Filament Ø" value={project.extrusion.filamentDiameterMm} min={0.1} max={10} step={0.05} unit="mm" onChange={(v) => setExtrusion({ filamentDiameterMm: v })} />
          <NumberField label="Print speed" value={project.extrusion.printSpeedMmS} min={0.1} max={500} step={1} unit="mm/s" onChange={(v) => setExtrusion({ printSpeedMmS: v })} />
        </div>
        <NumberField label="Travel speed" value={project.extrusion.travelSpeedMmS} min={0.1} max={1000} step={10} unit="mm/s" onChange={(v) => setExtrusion({ travelSpeedMmS: v })} />
      </section>

      <section className="card actions">
        <button type="button" className="primary-btn" onClick={onExportGcode} disabled={exporting}>
          {exporting ? "Exporting…" : "Download G-code"}
        </button>
        <div className="button-row">
          <button type="button" className="ghost-btn" onClick={onExportProject}>
            Export project (.json)
          </button>
          <label className="ghost-btn file-btn">
            Import project (.json)
            <input
              type="file"
              accept="application/json,.json"
              hidden
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) onImportProject(file);
                e.target.value = "";
              }}
            />
          </label>
        </div>
      </section>
    </div>
  );
}
