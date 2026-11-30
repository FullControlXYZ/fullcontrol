import type { Diagnostics } from "../types";

export default function DiagnosticsPanel({ diagnostics }: { diagnostics: Diagnostics | null }) {
  if (!diagnostics) {
    return (
      <section className="panel" aria-label="Diagnostics">
        <h2>Diagnostics</h2>
        <p className="diag-empty">Waiting for a preview…</p>
      </section>
    );
  }
  const { errors, warnings, heuristics } = diagnostics;
  return (
    <section className="panel" aria-label="Diagnostics">
      <h2>Diagnostics</h2>
      {errors.length === 0 && warnings.length === 0 ? (
        <p className="diag-ok">No errors or warnings.</p>
      ) : (
        <div className="diag-lists">
          {errors.length > 0 && (
            <div>
              <h3 className="diag-errors">Errors</h3>
              <ul>
                {errors.map((e, i) => <li key={i}>{e}</li>)}
              </ul>
            </div>
          )}
          {warnings.length > 0 && (
            <div>
              <h3 className="diag-warnings">Warnings</h3>
              <ul>
                {warnings.map((w, i) => <li key={i}>{w}</li>)}
              </ul>
            </div>
          )}
        </div>
      )}
      {heuristics && heuristics.length > 0 && (
        <p className="diag-note">{heuristics.join(" ")}</p>
      )}
    </section>
  );
}
