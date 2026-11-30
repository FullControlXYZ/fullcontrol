import { useEffect, useState } from "react";
import type { GeneratorInfo, ProfilePoint, Project } from "../types";

interface NumberFieldProps {
  label: string;
  value: number;
  min: number;
  max: number;
  step?: number;
  unit?: string;
  onChange: (v: number) => void;
}

function NumberField({ label, value, min, max, step = 1, unit, onChange }: NumberFieldProps) {
  const [text, setText] = useState(String(value));
  const [focused, setFocused] = useState(false);

  useEffect(() => {
    if (!focused) setText(String(value));
  }, [value, focused]);

  return (
    <label className="field">
      <span className="field-label">{label}</span>
      <span className="field-input">
        <input
          type="number"
          value={text}
          min={min}
          max={max}
          step={step}
          onFocus={() => setFocused(true)}
          onBlur={() => setFocused(false)}
          onChange={(e) => {
            const t = e.target.value;
            setText(t);
            if (t.trim() === "") return;
            const n = Number(t);
            if (Number.isFinite(n)) onChange(n);
          }}
        />
        {unit && <span className="field-unit">{unit}</span>}
      </span>
    </label>
  );
}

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
  onExportGcode: () => void;
  onExportProject: () => void;
  onImportProject: (file: File) => void;
  exporting: boolean;
}

export default function Editor({
  project,
  onChange,
  generators,
  onExportGcode,
  onExportProject,
  onImportProject,
  exporting,
}: EditorProps) {
  const set = (patch: Partial<Project>) => onChange({ ...project, ...patch });
  const setShape = (patch: Partial<Project["shape"]>) => set({ shape: { ...project.shape, ...patch } });
  const setPattern = (patch: Partial<Project["pattern"]>) => set({ pattern: { ...project.pattern, ...patch } });
  const setPath = (patch: Partial<Project["path"]>) => set({ path: { ...project.path, ...patch } });
  const setExtrusion = (patch: Partial<Project["extrusion"]>) => set({ extrusion: { ...project.extrusion, ...patch } });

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
        <h2>Silhouette</h2>
        <NumberField label="Total height" value={project.shape.heightMm} min={0.1} max={1000} step={1} unit="mm" onChange={(v) => setShape({ heightMm: v })} />
        <ProfileEditor profile={project.shape.profile} onChange={(profile) => setShape({ profile })} />
      </section>

      <section className="card">
        <h2>Ripple pattern</h2>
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
