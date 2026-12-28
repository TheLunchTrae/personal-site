import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';

/**
 * Picks out what glows. It fades out toward the screen's edges: a lamp's glow
 * reaches far across the picture, and would otherwise vanish all at once when
 * the camera turns away from the lamp. It also drops any pixel that is infinite
 * or not a number, which the blur would spread over the whole picture. It tells
 * by the bits, because a shader compiler may assume that no such value exists.
 */
const BRIGHT_FRAGMENT = /* glsl */ `
  uniform sampler2D tDiffuse;
  uniform float luminosityThreshold;
  uniform float smoothWidth;
  varying vec2 vUv;
  void main() {
    vec4 texel = texture2D(tDiffuse, vUv);
    float bright = smoothstep(luminosityThreshold, luminosityThreshold + smoothWidth, luminance(texel.rgb));
    vec2 inside = smoothstep(vec2(0.0), vec2(0.09), min(vUv, 1.0 - vUv));
    bool broken = any(equal(floatBitsToUint(texel.rgb) & 0x7f800000u, uvec3(0x7f800000u)));
    gl_FragColor = broken ? vec4(0.0) : texel * bright * inside.x * inside.y;
  }
`;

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
    const glow = new UnrealBloomPass(size.clone(), 0.55, 0.45, 1.0);
    glow.materialHighPassFilter.fragmentShader = BRIGHT_FRAGMENT;
    this.composer.addPass(glow);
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
