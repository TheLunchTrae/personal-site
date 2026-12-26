// What `mise run screenshot` needs to draw a scene that no page mounts. Each
// scene has a stage.ts in its art/ folder that exports a MountStage as `mount`.
// It mounts the scene's module as a page would, then poses its camera.

/** A camera in scene.json: three.js positions, and a vertical field of view in degrees. */
export interface Shot {
  at: readonly [number, number, number];
  look: readonly [number, number, number];
  fov: number;
}

interface StageOptions {
  /** The graphics preset to draw. */
  preset: 'low' | 'medium' | 'high';
  /** Seconds on the scene's clock, which stands still so that shots repeat. */
  time: number;
}

export interface Stage {
  /** Poses the camera; the scene's next frame shows it. */
  show: (shot: Shot) => void;
}

/** Resolves once everything the scene loads is in. */
export type MountStage = (container: HTMLElement, options: StageOptions) => Promise<Stage>;
