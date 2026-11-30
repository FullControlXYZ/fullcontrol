/**
 * Local draft generation — the real-time half of the dual-core interaction
 * model. Every geometry-relevant input change re-generates the toolpath at
 * draft resolution (40k point cap, <50ms target) in the browser; the
 * debounced server preview then replaces it with the full-resolution truth.
 *
 * The synthesized payload is a PreviewPayload-shaped object so the viewer can
 * render it through the same path it uses for server payloads.
 */

import type { BoundingBox, PreviewPath, PreviewPayload, PreviewStats, Project } from "../types";
import { projectToDesign } from "./projectDesign";
import { generatePoints, type MorphDesign, type Point3 } from "./geometry/pipeline";

export interface LocalDraft {
  design: MorphDesign;
  points: Point3[];
  boundingBox: BoundingBox;
}

export function boundingBoxOf(points: Point3[]): BoundingBox {
  let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity, minZ = Infinity, maxZ = -Infinity;
  for (const [x, y, z] of points) {
    if (x < minX) minX = x;
    if (x > maxX) maxX = x;
    if (y < minY) minY = y;
    if (y > maxY) maxY = y;
    if (z < minZ) minZ = z;
    if (z > maxZ) maxZ = z;
  }
  return { x: [minX, maxX], y: [minY, maxY], z: [minZ, maxZ] };
}

/** Build the local draft for the project, or null when the project is not a
 * morph-mesh design or is invalid. Never throws — the server payload is the
 * source of truth for invalid designs. */
export function localDraft(project: Project): LocalDraft | null {
  const design = projectToDesign(project);
  if (!design) return null;
  try {
    const points = generatePoints(design, "draft");
    if (points.length < 2) return null;
    return { design, points, boundingBox: boundingBoxOf(points) };
  } catch {
    return null;
  }
}

/** Convert a local draft into a PreviewPayload-shaped object for the viewer. */
export function draftToPayload(draft: LocalDraft, project: Project): PreviewPayload {
  const x = draft.points.map((p) => p[0]);
  const y = draft.points.map((p) => p[1]);
  const z = draft.points.map((p) => p[2]);
  const path: PreviewPath = { extruderOn: true, x, y, z, widthMm: project.extrusion.widthMm, heightMm: project.extrusion.heightMm };
  return {
    schemaVersion: 1,
    generator: { id: project.generator.id, version: project.generator.version },
    paths: [path],
    boundingBox: draft.boundingBox,
    stats: null,
    diagnostics: { errors: [], warnings: [] },
  };
}

/** Compare the local draft against the server payload. Returns a human-readable
 * disagreement description, or null when the two agree within tolerance. */
export function disagreement(draft: LocalDraft, server: PreviewPayload, toleranceMm = 1.0): string | null {
  const serverBox = server.boundingBox;
  if (!serverBox) return null; // nothing to compare against
  const local = draft.boundingBox;
  const axes: Array<[string, [number, number], [number, number]]> = [
    ["x", local.x, serverBox.x],
    ["y", local.y, serverBox.y],
    ["z", local.z, serverBox.z],
  ];
  for (const [axis, [lo, hi], [slo, shi]] of axes) {
    const diff = Math.max(Math.abs(lo - slo), Math.abs(hi - shi));
    if (diff > toleranceMm) {
      return `local and server geometry disagree on the ${axis} axis (bounding-box edge differs by ${diff.toFixed(2)} mm)`;
    }
  }
  return null;
}

/** Approx. stats for the local draft (same rectangle-area model the server
 * uses; labelled approximate in the payload). */
export function statsFromDraft(draft: LocalDraft, project: Project): PreviewStats {
  const pts = draft.points;
  let length = 0;
  for (let i = 1; i < pts.length; i++) {
    const dx = pts[i][0] - pts[i - 1][0];
    const dy = pts[i][1] - pts[i - 1][1];
    const dz = pts[i][2] - pts[i - 1][2];
    length += Math.sqrt(dx * dx + dy * dy + dz * dz);
  }
  const width = project.extrusion.widthMm;
  const height = project.extrusion.heightMm;
  const speed = project.extrusion.printSpeedMmS;
  return {
    pointCount: pts.length,
    pathCount: 1,
    extrusionInterruptions: 0,
    extrusionPathLengthMm: length,
    travelPathLengthMm: 0,
    extrusionVolumeMm3: width * height * length,
    estimatedPrintSeconds: speed > 0 ? length / speed : 0,
    approximateTime: true,
    turns: project.shape.heightMm / project.path.risePerTurnMm,
  };
}
