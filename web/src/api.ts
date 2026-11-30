/** Fetch wrapper for the Mesh Studio API. Relative paths only — works both
 * behind the Vite dev proxy (dev) and the static mount (production). */

import type { GeneratorInfo, PresetSummary, PreviewPayload, PrinterInfo, Project } from "./types";

export async function fetchGenerators(): Promise<GeneratorInfo[]> {
  const res = await fetch("/api/generators");
  if (!res.ok) throw new Error(`GET /api/generators failed (${res.status})`);
  return res.json();
}

export async function fetchPrinters(): Promise<PrinterInfo[]> {
  const res = await fetch("/api/printers");
  if (!res.ok) throw new Error(`GET /api/printers failed (${res.status})`);
  return res.json();
}

export async function fetchPresets(): Promise<PresetSummary[]> {
  const res = await fetch("/api/presets");
  if (!res.ok) throw new Error(`GET /api/presets failed (${res.status})`);
  return res.json();
}

export async function fetchPreset(id: string): Promise<Project> {
  const res = await fetch(`/api/presets/${encodeURIComponent(id)}`);
  if (!res.ok) throw new Error(`GET /api/presets/${id} failed (${res.status})`);
  return res.json();
}

export async function postPreview(project: Project, signal: AbortSignal): Promise<PreviewPayload> {
  const res = await fetch("/api/preview", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(project),
    signal,
  });
  if (res.status === 422) {
    const detail = await res.json().catch(() => null);
    const messages = Array.isArray(detail?.detail)
      ? detail.detail.map((d: { msg?: string }) => d.msg ?? String(d))
      : ["invalid project"];
    throw new Error(`Invalid project: ${messages.join("; ")}`);
  }
  if (!res.ok) throw new Error(`POST /api/preview failed (${res.status})`);
  return res.json();
}

export async function postExportGcode(project: Project): Promise<Blob> {
  const res = await fetch("/api/export/gcode", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(project),
  });
  if (!res.ok) {
    const detail = await res.json().catch(() => null);
    const errors = detail?.detail?.errors;
    throw new Error(Array.isArray(errors) ? errors.join("; ") : `Export failed (${res.status})`);
  }
  return res.blob();
}
