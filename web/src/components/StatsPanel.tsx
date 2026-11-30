import type { PreviewStats } from "../types";

function formatSeconds(seconds: number): string {
  if (seconds < 60) return `${Math.round(seconds)} s`;
  const minutes = Math.floor(seconds / 60);
  const rest = Math.round(seconds % 60);
  if (minutes < 60) return rest ? `${minutes} min ${rest} s` : `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  return `${hours} h ${minutes % 60} min`;
}

function formatMm(mm: number): string {
  return `${mm.toLocaleString(undefined, { maximumFractionDigits: 1 })} mm`;
}

function formatMm3(mm3: number): string {
  return `${mm3.toLocaleString(undefined, { maximumFractionDigits: 0 })} mm³`;
}

export default function StatsPanel({ stats }: { stats: PreviewStats | null }) {
  if (!stats) {
    return <div className="stats-empty">No preview yet — adjust the design and the stats will appear here.</div>;
  }
  const cells: Array<[string, string]> = [
    ["Turns", stats.turns.toLocaleString(undefined, { maximumFractionDigits: 2 })],
    ["Points", stats.pointCount.toLocaleString()],
    ["Extruding length", formatMm(stats.extrusionPathLengthMm)],
    ["Travel length", formatMm(stats.travelPathLengthMm)],
    ["Est. volume (approx.)", formatMm3(stats.extrusionVolumeMm3)],
    ["Est. print time (approx.)", formatSeconds(stats.estimatedPrintSeconds)],
  ];
  return (
    <section className="panel" aria-label="Design statistics">
      <h2>Stats</h2>
      <div className="stats-grid">
        {cells.map(([label, value]) => (
          <div className="stat" key={label}>
            <span className="stat-value">{value}</span>
            <span className="stat-label">{label}</span>
          </div>
        ))}
        <div className="stat">
          <span className={`stat-value${stats.extrusionInterruptions > 0 ? " warn" : ""}`}>
            {stats.extrusionInterruptions}
          </span>
          <span className="stat-label">Extrusion interruptions</span>
        </div>
      </div>
    </section>
  );
}
