import { useEffect, useState } from "react";
import Editor from "./components/Editor";
import PresetGallery from "./components/PresetGallery";
import Viewer3D, { type ViewportToggles } from "./components/Viewer3D";
import Toolbar from "./components/Toolbar";
import StatsPanel from "./components/StatsPanel";
import DiagnosticsPanel from "./components/DiagnosticsPanel";
import { fetchGenerators, fetchPreset, fetchPresets, postExportGcode, postPreview } from "./api";
import type { GeneratorInfo, PreviewPayload, PresetSummary, Project } from "./types";

const STORAGE_KEY = "mesh-studio:project:v1";

const DEFAULT_PROJECT: Project = {
  schemaVersion: 1,
  name: "Untitled",
  generator: { id: "ripple-mesh", version: 1 },
  shape: {
    heightMm: 60,
    profile: [
      { heightFraction: 0, radiusMm: 40 },
      { heightFraction: 1, radiusMm: 40 },
    ],
  },
  pattern: { ripplesPerTurn: 24, amplitudeMm: 0.6, phaseOffsetDeg: 0, phaseShiftPerTurnDeg: 0 },
  path: { risePerTurnMm: 0.5, startAngleDeg: 0, segmentsPerTurn: 64, segmentsPerRipple: 6 },
  extrusion: { widthMm: 0.45, heightMm: 0.2, filamentDiameterMm: 1.75, printSpeedMmS: 40, travelSpeedMmS: 120 },
  printerProfileId: null,
  notes: null,
};

function loadInitialProject(): Project {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as Project;
      if (parsed && parsed.generator && parsed.shape && parsed.path && parsed.extrusion) return parsed;
    }
  } catch {
    // fall through to the default
  }
  return DEFAULT_PROJECT;
}

function slug(name: string): string {
  const s = name.trim().toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "");
  return s || "mesh-studio-design";
}

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export default function App() {
  const [project, setProject] = useState<Project>(loadInitialProject);
  const [generators, setGenerators] = useState<GeneratorInfo[]>([]);
  const [presets, setPresets] = useState<PresetSummary[]>([]);
  const [preview, setPreview] = useState<PreviewPayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);
  const [presetBusy, setPresetBusy] = useState(false);
  const [resetNonce, setResetNonce] = useState(0);
  const [toggles, setToggles] = useState<ViewportToggles>({
    showTravel: true,
    colorByHeight: true,
    showGrid: true,
    showBox: true,
  });

  useEffect(() => {
    fetchGenerators().then(setGenerators).catch(() => setGenerators([]));
    fetchPresets().then(setPresets).catch(() => setPresets([]));
  }, []);

  // Debounced preview, with stale-response cancellation: firing a new
  // preview aborts the previous in-flight request.
  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;
    const timer = setTimeout(async () => {
      setLoading(true);
      try {
        const payload = await postPreview(project, controller.signal);
        if (!cancelled) {
          setPreview(payload);
          setError(null);
        }
      } catch (e) {
        if (cancelled) return;
        if (e instanceof DOMException && e.name === "AbortError") return;
        setError(e instanceof Error ? e.message : String(e));
      } finally {
        if (!cancelled) setLoading(false);
      }
    }, 400);
    return () => {
      cancelled = true;
      clearTimeout(timer);
      controller.abort();
    };
  }, [project]);

  // Persist the project locally.
  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(project));
    } catch {
      // storage unavailable — non-fatal
    }
  }, [project]);

  const loadPreset = async (id: string) => {
    setPresetBusy(true);
    try {
      const preset = await fetchPreset(id);
      setProject(preset);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setPresetBusy(false);
    }
  };

  const downloadGcode = async () => {
    setExporting(true);
    setExportError(null);
    try {
      const blob = await postExportGcode(project);
      downloadBlob(blob, `${slug(project.name)}.gcode`);
    } catch (e) {
      setExportError(e instanceof Error ? e.message : String(e));
    } finally {
      setExporting(false);
    }
  };

  const exportProject = () => {
    const blob = new Blob([JSON.stringify(project, null, 2)], { type: "application/json" });
    downloadBlob(blob, `${slug(project.name)}.json`);
  };

  const importProject = async (file: File) => {
    try {
      const text = await file.text();
      const data = JSON.parse(text) as Project;
      if (!data || typeof data !== "object" || !data.generator || !data.shape || !data.path || !data.extrusion) {
        throw new Error("That file is not a Mesh Studio project.");
      }
      setProject(data);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not read that file.");
    }
  };

  const toggle = (key: keyof ViewportToggles) => {
    setToggles((t) => ({ ...t, [key]: !t[key] }));
  };

  return (
    <div className="app">
      <aside className="sidebar">
        <header className="sidebar-header">
          <h1>Mesh Studio</h1>
          <p className="tagline">Parametric continuous-mesh toolpaths</p>
        </header>
        <PresetGallery presets={presets} busy={presetBusy} onSelect={loadPreset} />
        <Editor
          project={project}
          onChange={setProject}
          generators={generators}
          onExportGcode={downloadGcode}
          onExportProject={exportProject}
          onImportProject={importProject}
          exporting={exporting}
        />
      </aside>

      <main className="main">
        <div className="viewer-wrap">
          <Viewer3D payload={preview} toggles={toggles} resetNonce={resetNonce} />
          <Toolbar
            toggles={toggles}
            onToggle={toggle}
            onReset={() => setResetNonce((n) => n + 1)}
            loading={loading}
          />
          {error && (
            <div className="error-banner" role="alert">
              {error}
            </div>
          )}
          {exportError && (
            <div className="error-banner export-error" role="alert">
              G-code export failed: {exportError}
            </div>
          )}
        </div>
        <div className="bottom-bar">
          <StatsPanel stats={preview?.stats ?? null} />
          <DiagnosticsPanel diagnostics={preview?.diagnostics ?? null} />
        </div>
      </main>
    </div>
  );
}
