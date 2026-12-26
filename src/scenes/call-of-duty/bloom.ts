import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';

/** Draws a scene with a glow around whatever is brighter than white. */
export class Bloom {
  private readonly renderer: THREE.WebGLRenderer;
  private readonly composer: EffectComposer;
  private readonly view: RenderPass;

  /** `size` is in CSS pixels, and `samples` is how many smooth each edge. */
  constructor(renderer: THREE.WebGLRenderer, scene: THREE.Scene, size: THREE.Vector2, samples: number) {
    this.renderer = renderer;
    // The target starts at CSS size; setSize below applies the pixel ratio once.
    const target = new THREE.WebGLRenderTarget(size.x, size.y, { type: THREE.HalfFloatType, samples });
    this.composer = new EffectComposer(renderer, target);
    this.view = new RenderPass(scene, new THREE.PerspectiveCamera());
    this.composer.addPass(this.view);
    // Little but the neon and the lamps runs brighter than 1, so the threshold keeps the bloom on them.
    this.composer.addPass(new UnrealBloomPass(size.clone(), 0.55, 0.45, 1.0));
    this.composer.addPass(new OutputPass());
    this.setSize(size.x, size.y);
  }

  setSize(width: number, height: number): void {
    this.composer.setPixelRatio(this.renderer.getPixelRatio());
    this.composer.setSize(width, height);
  }

  render(camera: THREE.PerspectiveCamera): void {
    this.view.camera = camera;
    this.composer.render();
  }

  /** Frees every pass and both of the composer's targets. */
  dispose(): void {
    for (const pass of this.composer.passes) {
      pass.dispose();
    }
    this.composer.dispose();
  }
}
