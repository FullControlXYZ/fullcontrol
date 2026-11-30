import type { ViewportToggles } from "./Viewer3D";

interface ToolbarProps {
  toggles: ViewportToggles;
  onToggle: (key: keyof ViewportToggles) => void;
  onReset: () => void;
  loading: boolean;
}

const TOGGLE_LABELS: Array<{ key: keyof ViewportToggles; label: string }> = [
  { key: "showTravel", label: "Travel" },
  { key: "colorByHeight", label: "Color by height" },
  { key: "showGrid", label: "Grid" },
  { key: "showBox", label: "Bounding box" },
  { key: "showSections", label: "Sections" },
  { key: "showSilhouette", label: "Silhouette" },
  { key: "showAxes", label: "Axes" },
  { key: "autoRotate", label: "Spin" },
];

export default function Toolbar({ toggles, onToggle, onReset, loading }: ToolbarProps) {
  return (
    <div className="toolbar" role="toolbar" aria-label="View options">
      {TOGGLE_LABELS.map(({ key, label }) => (
        <button
          key={key}
          type="button"
          className={`toggle-btn${toggles[key] ? " active" : ""}`}
          aria-pressed={toggles[key]}
          onClick={() => onToggle(key)}
        >
          {label}
        </button>
      ))}
      <button type="button" className="toggle-btn" onClick={onReset}>
        Reset view
      </button>
      {loading && <span className="spinner" aria-label="Previewing" />}
    </div>
  );
}
