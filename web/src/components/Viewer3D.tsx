import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import type { PreviewPayload } from "../types";
import { decimatePath } from "../lib/decimate";
import { rampColor } from "../lib/colors";
import { sectionPoints } from "../lib/geometry/pipeline";
import type { MorphDesign } from "../lib/geometry/pipeline";

export interface ViewportToggles {
  showTravel: boolean;
  colorByHeight: boolean;
  showGrid: boolean;
  showBox: boolean;
  showSections: boolean;
  showSilhouette: boolean;
  showAxes: boolean;
  autoRotate: boolean;
}

interface Viewer3DProps {
  payload: PreviewPayload | null;
  toggles: ViewportToggles;
  resetNonce: number;
  design?: MorphDesign | null;
  scrubberU?: number;
}

/** Rendered points per path stay below this; decimation is stride-only. */
const RENDER_POINT_TARGET = 30000;

const EXTRUDING_COLOR = new THREE.Color(0x22d3ee);
const TRAVEL_COLOR = new THREE.Color(0x64748b);
const BG_COLOR = 0x0b1220;
const GHOST_COLOR = 0xfbbf24;
const SECTION_COLOR = 0x22d3ee;

function clearGroup(group: THREE.Group) {
  for (const child of [...group.children]) {
    group.remove(child);
    const line = child as THREE.Line;
    if (line.geometry) line.geometry.dispose();
    const material = line.material as THREE.Material | THREE.Material[];
    if (Array.isArray(material)) material.forEach((m) => m.dispose());
    else if (material) material.dispose();
  }
}

function disposeBox(helper: THREE.Box3Helper | null) {
  if (!helper) return;
  helper.parent?.remove(helper);
  (helper.geometry as THREE.BufferGeometry | undefined)?.dispose?.();
  const material = helper.material as THREE.Material | undefined;
  material?.dispose?.();
}

export default function Viewer3D({ payload, toggles, resetNonce, design = null, scrubberU = 0.5 }: Viewer3DProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [webglError, setWebglError] = useState<string | null>(null);
  const rendererRef = useRef<THREE.WebGLRenderer | null>(null);
  const sceneRef = useRef<THREE.Scene | null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
  const controlsRef = useRef<OrbitControls | null>(null);
  const gridRef = useRef<THREE.GridHelper | null>(null);
  const boxRef = useRef<THREE.Box3Helper | null>(null);
  const pathsGroupRef = useRef<THREE.Group | null>(null);
  const ringsGroupRef = useRef<THREE.Group | null>(null);
  const silhouetteRef = useRef<THREE.Mesh | null>(null);
  const axesRef = useRef<THREE.AxesHelper | null>(null);
  const frameBoxRef = useRef<THREE.Box3 | null>(null);
  const prevSizeRef = useRef<THREE.Vector3 | null>(null);

  // --- one-time scene setup ---
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true });
    } catch (e) {
      // WebGL unavailable (restricted/headless/VM): degrade gracefully — the
      // editor and stats must still render.
      setWebglError(e instanceof Error ? e.message : String(e));
      return;
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(container.clientWidth, container.clientHeight);
    container.appendChild(renderer.domElement);
    rendererRef.current = renderer;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(BG_COLOR);
    sceneRef.current = scene;

    const camera = new THREE.PerspectiveCamera(
      50,
      container.clientWidth / Math.max(container.clientHeight, 1),
      0.5,
      10000,
    );
    camera.position.set(220, 160, 220);
    cameraRef.current = camera;

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.minDistance = 5;
    controls.maxDistance = 3000;
    controls.target.set(0, 40, 0);
    controlsRef.current = controls;

    const grid = new THREE.GridHelper(200, 20, 0x334155, 0x1e293b);
    scene.add(grid);
    gridRef.current = grid;

    const pathsGroup = new THREE.Group();
    scene.add(pathsGroup);
    pathsGroupRef.current = pathsGroup;

    const ringsGroup = new THREE.Group();
    scene.add(ringsGroup);
    ringsGroupRef.current = ringsGroup;

    // Silhouette envelope: translucent lathe surface built from the design
    // profile (radiusMm, heightFraction) — shows the intended outer envelope.
    const silhouette = new THREE.Mesh(
      new THREE.BufferGeometry(),
      new THREE.MeshBasicMaterial({
        color: 0x38bdf8,
        transparent: true,
        opacity: 0.13,
        side: THREE.DoubleSide,
        depthWrite: false,
      }),
    );
    silhouette.visible = false;
    scene.add(silhouette);
    silhouetteRef.current = silhouette;

    const axes = new THREE.AxesHelper(50);
    axes.visible = false;
    scene.add(axes);
    axesRef.current = axes;

    const observer = new ResizeObserver(() => {
      const w = container.clientWidth;
      const h = container.clientHeight;
      if (w === 0 || h === 0) return;
      renderer.setSize(w, h);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    });
    observer.observe(container);

    let raf = 0;
    const loop = () => {
      raf = requestAnimationFrame(loop);
      controls.update();
      renderer.render(scene, camera);
    };
    loop();

    return () => {
      cancelAnimationFrame(raf);
      observer.disconnect();
      controls.dispose();
      clearGroup(pathsGroup);
      clearGroup(ringsGroup);
      silhouetteRef.current?.geometry.dispose();
      (silhouetteRef.current?.material as THREE.Material | undefined)?.dispose();
      if (axesRef.current) {
        axesRef.current.geometry.dispose();
        (axesRef.current.material as THREE.Material | undefined)?.dispose();
      }
      disposeBox(boxRef.current);
      grid.geometry.dispose();
      (grid.material as THREE.Material).dispose();
      renderer.dispose();
      if (renderer.domElement.parentElement === container) {
        container.removeChild(renderer.domElement);
      }
      rendererRef.current = null;
      sceneRef.current = null;
      cameraRef.current = null;
      controlsRef.current = null;
      gridRef.current = null;
      pathsGroupRef.current = null;
      ringsGroupRef.current = null;
      silhouetteRef.current = null;
      axesRef.current = null;
      boxRef.current = null;
      frameBoxRef.current = null;
    };
  }, []);

  // --- rebuild geometry when the payload changes ---
  useEffect(() => {
    const scene = sceneRef.current;
    const pathsGroup = pathsGroupRef.current;
    if (!scene || !pathsGroup) return;

    clearGroup(pathsGroup);
    disposeBox(boxRef.current);
    boxRef.current = null;

    const paths = payload?.paths ?? [];
    if (!paths.length) {
      frameBoxRef.current = null;
      prevSizeRef.current = null;
      return;
    }

    const bb = payload?.boundingBox ?? null;
    let box: THREE.Box3;
    if (bb) {
      // Design coords: x/y bed plane, z height. Three.js: x right, y up, z toward viewer.
      box = new THREE.Box3(
        new THREE.Vector3(bb.x[0], bb.z[0], bb.y[0]),
        new THREE.Vector3(bb.x[1], bb.z[1], bb.y[1]),
      );
    } else {
      box = new THREE.Box3();
      for (const p of paths) {
        for (let i = 0; i < p.x.length; i += 1) {
          box.expandByPoint(new THREE.Vector3(p.x[i], p.z[i], p.y[i]));
        }
      }
    }
    if (box.isEmpty()) {
      frameBoxRef.current = null;
      return;
    }
    frameBoxRef.current = box;

    const zSpan = Math.max(bb ? bb.z[1] - bb.z[0] : box.max.y - box.min.y, 1e-6);
    const zMin = bb ? bb.z[0] : box.min.y;

    for (const path of paths) {
      const decimated = decimatePath(path.x, path.y, path.z, RENDER_POINT_TARGET);
      const n = decimated.x.length;
      if (n < 2) continue;
      const positions = new Float32Array(n * 3);
      const colors = new Float32Array(n * 3);
      for (let i = 0; i < n; i++) {
        // Map design (x, y, z) -> three (x, z_height, y).
        positions[i * 3] = decimated.x[i];
        positions[i * 3 + 1] = decimated.z[i];
        positions[i * 3 + 2] = decimated.y[i];
        const t = (decimated.z[i] - zMin) / zSpan;
        const [r, g, b] = rampColor(t);
        colors[i * 3] = r;
        colors[i * 3 + 1] = g;
        colors[i * 3 + 2] = b;
      }
      const geometry = new THREE.BufferGeometry();
      geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
      geometry.setAttribute("color", new THREE.BufferAttribute(colors, 3));

      const material = new THREE.LineBasicMaterial({
        vertexColors: toggles.colorByHeight,
        color: path.extruderOn ? EXTRUDING_COLOR : TRAVEL_COLOR,
        transparent: true,
        opacity: path.extruderOn ? 0.95 : 0.3,
        depthWrite: false,
      });
      const line = new THREE.Line(geometry, material);
      line.userData.extruderOn = path.extruderOn;
      line.visible = path.extruderOn || toggles.showTravel;
      pathsGroup.add(line);
    }

    // Grid sized to the design.
    const extent = Math.max(box.max.x - box.min.x, box.max.z - box.min.z, 40);
    const gridSize = Math.ceil((extent * 1.6) / 10) * 10;
    const grid = gridRef.current;
    if (grid) {
      grid.scale.set(gridSize / 200, 1, gridSize / 200);
      grid.visible = toggles.showGrid;
    }

    // Bounding box.
    const helper = new THREE.Box3Helper(box, 0x475569);
    helper.visible = toggles.showBox;
    scene.add(helper);
    boxRef.current = helper;

    autoFitCamera();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [payload]);

  // --- ghost rings: section at every keyframe height + the current scrubber section ---
  useEffect(() => {
    const ringsGroup = ringsGroupRef.current;
    if (!ringsGroup) return;

    clearGroup(ringsGroup);

    // Silhouette envelope from the design profile (radiusMm, heightFraction).
    const silhouette = silhouetteRef.current;
    if (silhouette) {
      if (!design || !design.profile || design.profile.length < 2) {
        silhouette.geometry.dispose();
        silhouette.geometry = new THREE.BufferGeometry();
      } else {
        const pts = design.profile
          .slice()
          .sort((a, b) => a.heightFraction - b.heightFraction)
          .map((p) => new THREE.Vector2(Math.max(p.radiusMm, 0.01), p.heightFraction * design.heightMm));
        const geo = new THREE.LatheGeometry(pts, 48);
        silhouette.geometry.dispose();
        silhouette.geometry = geo;
      }
    }

    if (!design) return;

    const ringPoints = (u: number, samples: number): THREE.Vector3[] | null => {
      try {
        const pts = sectionPoints(design, u, samples);
        return pts.map(([x, y, z]) => new THREE.Vector3(x, z, y));
      } catch {
        return null;
      }
    };

    // Ghost rings for each keyframe height.
    for (const kf of design.keyframes) {
      const pts = ringPoints(kf.heightFraction, 96);
      if (!pts) continue;
      const geometry = new THREE.BufferGeometry().setFromPoints(pts);
      const material = new THREE.LineBasicMaterial({ color: GHOST_COLOR, transparent: true, opacity: 0.45 });
      ringsGroup.add(new THREE.LineLoop(geometry, material));
    }

    // Current section at the scrubber height.
    const section = ringPoints(scrubberU, 128);
    if (section) {
      const geometry = new THREE.BufferGeometry().setFromPoints(section);
      const material = new THREE.LineBasicMaterial({ color: SECTION_COLOR, transparent: true, opacity: 0.95 });
      ringsGroup.add(new THREE.LineLoop(geometry, material));
    }
  }, [design, scrubberU]);

  // --- toggles ---
  useEffect(() => {
    const pathsGroup = pathsGroupRef.current;
    if (pathsGroup) {
      for (const child of pathsGroup.children) {
        const line = child as THREE.Line;
        const mat = line.material as THREE.LineBasicMaterial;
        const extruding = Boolean(line.userData.extruderOn);
        mat.vertexColors = toggles.colorByHeight;
        mat.color.set(toggles.colorByHeight ? 0xffffff : extruding ? 0x22d3ee : 0x64748b);
        mat.opacity = extruding ? 0.95 : 0.3;
        mat.needsUpdate = true;
        line.visible = extruding || toggles.showTravel;
      }
    }
    if (gridRef.current) gridRef.current.visible = toggles.showGrid;
    if (boxRef.current) boxRef.current.visible = toggles.showBox;
    if (ringsGroupRef.current) ringsGroupRef.current.visible = toggles.showSections;
    if (silhouetteRef.current) silhouetteRef.current.visible = toggles.showSilhouette;
    if (axesRef.current) axesRef.current.visible = toggles.showAxes;
    const controls = controlsRef.current;
    if (controls) controls.autoRotate = toggles.autoRotate;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [toggles]);

  // --- reset ---
  useEffect(() => {
    if (resetNonce > 0) {
      prevSizeRef.current = null;
      fitCamera();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [resetNonce]);

  function fitCamera() {
    const camera = cameraRef.current;
    const controls = controlsRef.current;
    if (!camera || !controls) return;
    const box = frameBoxRef.current;
    if (!box) {
      camera.position.set(220, 160, 220);
      controls.target.set(0, 40, 0);
      controls.update();
      return;
    }
    const center = new THREE.Vector3();
    box.getCenter(center);
    const size = new THREE.Vector3();
    box.getSize(size);
    const radius = Math.max(size.x, size.y, size.z, 10) / 2;
    const distance = Math.max(radius * 3.2, 60);
    const azimuth = Math.PI * 0.25;
    const elevation = Math.PI * 0.34;
    camera.position.set(
      center.x + distance * Math.cos(elevation) * Math.sin(azimuth),
      center.y + distance * Math.sin(elevation),
      center.z + distance * Math.cos(elevation) * Math.cos(azimuth),
    );
    camera.near = Math.max(distance / 200, 0.5);
    camera.far = distance * 30;
    camera.updateProjectionMatrix();
    controls.target.copy(center);
    controls.update();
    prevSizeRef.current = size;
  }

  // Auto-fit only when the design's bounding box actually changed
  // significantly — editing a parameter must not yank the camera away.
  function autoFitCamera() {
    const box = frameBoxRef.current;
    if (!box) return;
    const size = new THREE.Vector3();
    box.getSize(size);
    const prev = prevSizeRef.current;
    if (!prev) {
      fitCamera();
      return;
    }
    const ratio = Math.max(size.x, size.y, size.z) / Math.max(prev.x, prev.y, prev.z, 1e-6);
    if (ratio > 1.15 || ratio < 0.87) {
      fitCamera();
    }
  }

  if (webglError) {
    return (
      <div className="viewer-3d viewer-unavailable" aria-label="3D toolpath preview unavailable" role="status">
        <div className="viewer-unavailable-inner">
          <p className="viewer-unavailable-title">3D viewer unavailable</p>
          <p className="viewer-unavailable-detail">
            WebGL context could not be created ({webglError}). The editor, stats and
            diagnostics are still available — the toolpath renders once WebGL is available.
          </p>
        </div>
      </div>
    );
  }

  return <div ref={containerRef} className="viewer-3d" aria-label="3D toolpath preview" />;
}
