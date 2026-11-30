/** Mirrors services/api/app/schemas/project.py (schema v2, camelCase). */

export interface ProfilePoint {
  heightFraction: number;
  radiusMm: number;
}

export interface GeneratorRef {
  id: string;
  version: number;
}

export interface Shape {
  heightMm: number;
  profile: ProfilePoint[];
}

export interface Pattern {
  ripplesPerTurn: number;
  amplitudeMm: number;
  phaseOffsetDeg: number;
  phaseShiftPerTurnDeg: number;
}

export interface PathParams {
  risePerTurnMm: number;
  startAngleDeg: number;
  segmentsPerTurn: number;
  segmentsPerRipple: number;
}

export interface ExtrusionParams {
  widthMm: number;
  heightMm: number;
  filamentDiameterMm: number;
  printSpeedMmS: number;
  travelSpeedMmS: number;
}

export type EasingName = "linear" | "smoothstep" | "ease_in" | "ease_out" | "hold";

export interface SuperformulaShape {
  kind: "superformula";
  m: number;
  a: number;
  b: number;
  n1: number;
  n2: number;
  n3: number;
}

export interface FourierHarmonic {
  k: number;
  amplitudeMm: number;
  phaseDeg: number;
}

export interface FourierShape {
  kind: "fourier";
  baseRadiusMm: number;
  harmonics: FourierHarmonic[];
}

export interface PolygonShape {
  kind: "polygon";
  sides: number;
  cornerRadiusMm: number;
}

export interface ExpressionShape {
  kind: "expression";
  /** Safe expression of the section angle — see expr.ts for the grammar. Never eval. */
  expression: string;
}

export type ShapeBlock = SuperformulaShape | FourierShape | PolygonShape | ExpressionShape;

export interface MorphKeyframe {
  heightFraction: number;
  rotationDeg: number;
  easing: EasingName;
  shape: ShapeBlock;
  scaleX: number;
  scaleY: number;
}

export interface TwistParams {
  perTurnDeg: number;
}

export interface WobbleParams {
  amplitudeMm: number;
  lobes: number;
  phaseDeg: number;
  perTurnPhaseDeg: number;
  /** Envelope applied to the amplitude with height: constant (default) | taperIn | taperOut | bell | sine */
  envelope?: WobbleEnvelope;
  /** Source of the displacement: sine (default) | noise (seeded value noise) */
  source?: "sine" | "noise";
  /** Noise frequency scale (noise source only) */
  scale?: number;
  /** Fractional-octave count for the noise source (1..6) */
  octaves?: number;
  /** Seed for the noise source (deterministic) */
  seed?: number;
}

export type WobbleEnvelope = "constant" | "taperIn" | "taperOut" | "bell" | "sine";

export interface HeightModulation {
  /** Safe expression evaluated as dz_mm = f(theta, u, t, z) — ADDED to the base z. */
  expression: string;
}

export interface ThetaWarp {
  /** Safe expression evaluated as warp_rad = f(theta, u, t, z) — ADDED to the world path angle. */
  expression: string;
}

export interface TwistOscillation {
  /** Rotation oscillates along the height: amplitudeDeg * sin(2*pi*cycles*u + phaseDeg). */
  amplitudeDeg: number;
  cycles: number;
  phaseDeg: number;
}

export interface MorphShape {
  keyframes: MorphKeyframe[];
  twist: TwistParams;
  radialWobble: WobbleParams | null;
  zWobble: WobbleParams | null;
  heightModulation: HeightModulation | null;
  thetaWarp: ThetaWarp | null;
  twistOscillation: TwistOscillation | null;
  blendMode: "radius" | "cartesian" | "superellipse";
  blendExponent: number;
}

export interface Project {
  schemaVersion: number;
  name: string;
  generator: GeneratorRef;
  shape: Shape;
  pattern: Pattern;
  path: PathParams;
  extrusion: ExtrusionParams;
  printerProfileId: string | null;
  notes: string | null;
  morphShape: MorphShape | null;
}

export interface PreviewPath {
  extruderOn: boolean;
  x: number[];
  y: number[];
  z: number[];
  widthMm: number | null;
  heightMm: number | null;
}

export interface BoundingBox {
  x: [number, number];
  y: [number, number];
  z: [number, number];
}

export interface PreviewStats {
  pointCount: number;
  pathCount: number;
  extrusionInterruptions: number;
  extrusionPathLengthMm: number;
  travelPathLengthMm: number;
  extrusionVolumeMm3: number;
  estimatedPrintSeconds: number;
  approximateTime: boolean;
  turns: number;
}

export interface Diagnostics {
  errors: string[];
  warnings: string[];
  heuristics?: string[];
}

export interface PreviewPayload {
  schemaVersion: number;
  generator: { id: string; version: number } | null;
  paths: PreviewPath[];
  boundingBox: BoundingBox | null;
  stats: PreviewStats | null;
  diagnostics: Diagnostics;
}

export interface GeneratorInfo {
  id: string;
  version: number;
}

export interface PrinterInfo {
  id: string;
  name: string;
  printerModel: string;
  nozzleDiameterMm: number;
  material: string;
  bedType: string;
  status: string;
}

export interface PresetSummary {
  id: string;
  name: string;
  description: string | null;
  generatorId: string;
}
