/** Mirrors services/api/app/schemas/project.py (schema v1, camelCase). */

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

export interface PresetSummary {
  id: string;
  name: string;
  description: string | null;
  generatorId: string;
}
