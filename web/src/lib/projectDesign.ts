/**
 * Bridge between the Project document (schema v2, camelCase) and the pure
 * TypeScript geometry core (plain design records). The morph-mesh generator
 * on the Python side does the same translation; both sides must produce
 * identical designs — the golden vectors guard the geometry core, and the
 * API round-trip tests guard this bridge.
 */

import type { Project } from "../types";
import type { MorphDesign } from "./geometry/pipeline";

export function projectToDesign(project: Project): MorphDesign | null {
  if (project.generator.id !== "morph-mesh") return null;
  const ms = project.morphShape;
  if (!ms) return null;

  return {
    heightMm: project.shape.heightMm,
    profile: project.shape.profile.map((p) => ({ heightFraction: p.heightFraction, radiusMm: p.radiusMm })),
    risePerTurnMm: project.path.risePerTurnMm,
    startAngleDeg: project.path.startAngleDeg,
    segmentsPerTurn: project.path.segmentsPerTurn,
    keyframes: ms.keyframes.map((kf) => ({
      heightFraction: kf.heightFraction,
      rotationDeg: kf.rotationDeg,
      easing: kf.easing,
      shape: kf.shape,
      scaleX: kf.scaleX ?? 1.0,
      scaleY: kf.scaleY ?? 1.0,
    })),
    twistPerTurnDeg: ms.twist?.perTurnDeg ?? 0,
    radialWobble: ms.radialWobble
      ? {
          amplitudeMm: ms.radialWobble.amplitudeMm,
          lobes: ms.radialWobble.lobes,
          phaseDeg: ms.radialWobble.phaseDeg,
          perTurnPhaseDeg: ms.radialWobble.perTurnPhaseDeg,
          envelope: ms.radialWobble.envelope ?? "constant",
          source: ms.radialWobble.source ?? "sine",
          scale: ms.radialWobble.scale ?? 1.0,
          octaves: ms.radialWobble.octaves ?? 1,
          seed: ms.radialWobble.seed ?? 0,
        }
      : null,
    zWobble: ms.zWobble
      ? {
          amplitudeMm: ms.zWobble.amplitudeMm,
          lobes: ms.zWobble.lobes,
          phaseDeg: ms.zWobble.phaseDeg,
          perTurnPhaseDeg: ms.zWobble.perTurnPhaseDeg,
          envelope: ms.zWobble.envelope ?? "constant",
          source: ms.zWobble.source ?? "sine",
          scale: ms.zWobble.scale ?? 1.0,
          octaves: ms.zWobble.octaves ?? 1,
          seed: ms.zWobble.seed ?? 0,
        }
      : null,
    heightModulation: ms.heightModulation ? { expression: ms.heightModulation.expression } : null,
    thetaWarp: ms.thetaWarp ? { expression: ms.thetaWarp.expression } : null,
    twistOscillation: ms.twistOscillation ? { amplitudeDeg: ms.twistOscillation.amplitudeDeg, cycles: ms.twistOscillation.cycles, phaseDeg: ms.twistOscillation.phaseDeg } : null,
    blendMode: ms.blendMode ?? "radius",
    blendExponent: ms.blendExponent ?? 1.0,
  };
}
