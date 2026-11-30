import type { PresetSummary } from "../types";

interface PresetGalleryProps {
  presets: PresetSummary[];
  busy: boolean;
  onSelect: (id: string) => void;
}

export default function PresetGallery({ presets, busy, onSelect }: PresetGalleryProps) {
  return (
    <section className="card preset-card" aria-label="Presets">
      <h2>Presets</h2>
      {presets.length === 0 ? (
        <p className="hint">No presets available.</p>
      ) : (
        <ul className="preset-list">
          {presets.map((p) => (
            <li key={p.id}>
              <button type="button" className="preset-btn" disabled={busy} onClick={() => onSelect(p.id)}>
                <span className="preset-name">{p.name}</span>
                <span className="preset-meta">{p.generatorId}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <p className="hint">Load a preset, then edit it below.</p>
    </section>
  );
}
