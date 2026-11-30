/** Pure geometry core (TypeScript mirror of services/api/app/geometry). */
export { GeometryError, superformula, fourier, polygon, type Shape, type FourierHarmonic } from "./shapes.ts";
export { sample, resampleArcLength, alignStartAngle, type Point2 } from "./section.ts";
export { easingFn, shapeRadialFn, KeyframeTrack, trackAt, morph, evaluateTrack, type KeyframeRecord, type ShapeRecord, type TrackResult } from "./morph.ts";
export { applyRotation, continuousTwistDeg } from "./twist.ts";
export { radialWobbleDr, zWobbleDz, seededValueNoise2d, seededValueNoise3d } from "./wobble.ts";
export { generatePoints, sectionPoints, DRAFT_MAX_POINTS, type MorphDesign, type Point3, type WobbleDesign, type ProfilePointDesign } from "./pipeline.ts";
