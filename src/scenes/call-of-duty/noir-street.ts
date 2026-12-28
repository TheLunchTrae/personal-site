import * as THREE from 'three';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

import art from '../../../art/noir-street/scene.json';
import { bakedSurface, grainTexture, GroundMirror, type Lamp, type Probe, windowGlass } from '../baked-surface';
import { PackedTextures } from '../packed-textures';
import { Bloom } from './bloom';
import { glassShells } from './gumball-globe';
import type { Quality } from './quality';

// The gumball menu's street: a plaza after the Junction, Shadows of Evil's
// first room, modeled and lit in Blender with its lighting baked into textures
// (see art/noir-street). The far skyline and the burning sky are a panorama
// behind it. The live parts are the ones a bake can't hold: reflections, neon
// that brightens for the chosen page, the worm's pulse, rain, ripples, lamp
// haze, mist, steam, and bloom. Loaded on demand, so only the gumball menu
// pays for it.

const BASE = '/scenes/noir-street';

/**
 * Street lamps, from the Blender scene: where each one's light hangs and how
 * wide its haze spreads. The pillar's arm lamp has no haze cone, since its
 * cone would fall over the machine and wash it out; bloom carries its glow.
 */
const LANTERNS = [
  [-6.2, 4.55, -4.2, 1.35],
  [6.6, 4.55, -8.6, 1.35],
  [-7, 4.55, -18.5, 1.35],
  [7.2, 4.55, -24, 1.35],
  [-2.6, 4.55, -35.5, 1.35],
] as const;
/** The baked meshes that lie on the ground and mirror the scene. */
const GROUND: ReadonlySet<string> = new Set(['Baked_Corner', 'Baked_GroundNear', 'Baked_GroundFar', 'Baked_Canal']);
/** The machine's corner, whose panorama was taken there. */
const CORNER: ReadonlySet<string> = new Set([
  'Baked_Corner',
  'Baked_Pillar',
  'Baked_Machine',
  'Baked_Crank',
  'Baked_GroundNear',
]);
/** The meshes baked to be seen from close by. */
const CLOSE: ReadonlySet<string> = new Set(art.close.map((atlas) => `Baked_${atlas}`));
/** The meshes whose own textures are fine enough to stand beside. */
const FINEST: ReadonlySet<string> = new Set(art.finest.map((atlas) => `Baked_${atlas}`));
const MANHOLE = new THREE.Vector3(2.4, 0, -6);
/** Where the worm's glow shows: deep in its throat. */
const WORM_GLOW = new THREE.Vector3(10.8, 21.5, -66.5);
/** The quay, where the plaza's ground ends. */
const PLAZA_END = -38;

/** Where environment.webp was rendered from: the machine's own spot. */
const CORNER_FROM = new THREE.Vector3().fromArray(art.environments.environment.from);

function lamp(at: [number, number, number], color: string, power: number, size: number): Lamp {
  return {
    at: new THREE.Vector3(...at),
    color: new THREE.Color(color).multiplyScalar(power),
    size,
    aim: new THREE.Vector3(),
  };
}

/** The shop window's light from behind the menu's camera, which nothing in the scene shows. */
const WINDOW = lamp([1.8, 3.2, 3], '#ffcf96', 7, 0.8);
/** The pillar's own lamp. */
const PILLAR_LAMP = lamp([-0.73, 3.3, 0.72], '#ffc98a', 7, 0.12);
const STREET_LAMPS = LANTERNS.map(([x, y, z]) => lamp([x, y, z], '#ffc98a', 45, 0.2));
/** The lights around the corner, placed as the bake's are. */
const CORNER_LAMPS: readonly Lamp[] = [
  WINDOW,
  PILLAR_LAMP,
  lamp([6.6, 4.55, -8.6], '#ffc98a', 60, 0.2),
  lamp([-6.2, 4.55, -4.2], '#ffc98a', 30, 0.2),
  lamp([8.4, 4.6, -10.4], '#3fd8c8', 60, 0.9),
];

/** The truck's headlamps, from the Blender scene. */
const HEADLAMPS: readonly Lamp[] = (
  [
    [4.29, 1.25, -2.5],
    [3.19, 1.25, -3.08],
  ] as const
).map(([x, y, z]) => ({ ...lamp([x, y, z], '#ffcf94', 26, 0.16), aim: new THREE.Vector3(-0.459, -0.208, 0.864) }));

/**
 * The lamps whose highlights show on a mesh. The wet ground mirrors the street
 * lamps instead, but the headlamps hang so low that the mirror's blur can't
 * stretch them as far down the road as stone does.
 */
function lampsOn(name: string): readonly Lamp[] {
  if (GROUND.has(name)) {
    return [WINDOW, ...HEADLAMPS];
  }
  return CORNER.has(name) ? CORNER_LAMPS : STREET_LAMPS;
}

/** Where probe.webp was rendered from. */
const PROBE_FROM = new THREE.Vector3().fromArray(art.environments.probe.from);
/** The plaza between its walls, from the near end to the viaduct, up to the rooftops. */
const PLAZA_ROOM = new THREE.Box3(new THREE.Vector3(-11, 0, -38), new THREE.Vector3(11, 16, 9));
/** The canal between the quay and the wharf across it, up to its rooftops, from the water's level. */
const CANAL_ROOM = new THREE.Box3(new THREE.Vector3(-90, -0.75, -62), new THREE.Vector3(90, 40, PLAZA_END));
/** The crank's hub, the center of its dial: CRANK in art/noir-street/gumball_machine.py. */
const CRANK_HUB = new THREE.Vector3(0, 1.24, 0.44);

/**
 * The neon tubes' colors, keyed by the sign names in the Blender scene. The
 * home and story signs (HOME and OPEN) light up for their pages; the others
 * are scenery that only ever dims.
 */
const NEON: Record<string, string> = {
  home: '#efe2c8',
  about: '#3fd8c8',
  projects: '#ff4f9a',
  story: '#e04a3f',
};
const NEON_IDLE = 1.6;
const NEON_CHOSEN = 4.2;
const NEON_DIM = 0.9;

/** How many times brighter the neon and the lamps are than the screen shows them. */
const LAMP_POWER = 60;
/** The worm's glow is a halo already, so more would show the ground a solid disc. */
const WORM_POWER = 12;

interface TierSettings {
  file: string;
  /** The skyline panorama: 4096 wide on High, 2048 otherwise. */
  backdrop: string;
  /** The ground mirror's size as a share of the stage's; 0 reflects the probe instead, for one pass fewer. */
  mirror: number;
  mirrorSamples: number;
  rain: number;
  ripples: number;
  mist: number;
  steam: number;
  pixelRatio: number;
  samples: number;
}

/**
 * The three graphics presets. Atlases are capped at 1024, 2048, and 4096
 * pixels, and the weather and the pixel ratio scale with them.
 */
const TIERS: Record<Quality, TierSettings> = {
  low: {
    file: 'low.glb.gz',
    backdrop: 'backdrop-2k.webp',
    mirror: 0,
    mirrorSamples: 0,
    rain: 1600,
    ripples: 40,
    mist: 1,
    steam: 3,
    pixelRatio: 1,
    samples: 0,
  },
  medium: {
    file: 'medium.glb.gz',
    backdrop: 'backdrop-2k.webp',
    mirror: 0.75,
    mirrorSamples: 0,
    rain: 3600,
    ripples: 100,
    mist: 2,
    steam: 5,
    pixelRatio: 1.5,
    samples: 2,
  },
  high: {
    file: 'high.glb.gz',
    backdrop: 'backdrop-4k.webp',
    mirror: 1.5,
    mirrorSamples: 2,
    rain: 7000,
    ripples: 180,
    mist: 3,
    steam: 7,
    pixelRatio: 2,
    // At twice the pixel ratio, more samples cost far more memory than they show.
    samples: 2,
  },
};

/** Deterministic noise, so the rain and mist look the same every visit. */
function seeded(seed: number): () => number {
  let state = seed;
  return () => {
    state = (state * 1_664_525 + 1_013_904_223) % 4_294_967_296;
    return state / 4_294_967_296;
  };
}

/** How wide a square of ground the rain and the ripples cover around the camera, in meters. */
const RAIN_FIELD = 24;

const RAIN_VERTEX = /* glsl */ `
  #define RAIN_FIELD ${RAIN_FIELD.toFixed(1)}
  attribute vec4 drop;
  uniform float time;
  varying float vAlong;
  varying float vFade;
  void main() {
    // drop: x, z, start height, speed. Each streak falls and wraps at the top,
    // and the field repeats across the ground, so the rain is wherever the camera is.
    float height = 9.0;
    float y = mod(drop.z - drop.w * time, height);
    vec2 ground = cameraPosition.xz + mod(drop.xy - cameraPosition.xz, RAIN_FIELD) - RAIN_FIELD / 2.0;
    vec3 center = vec3(ground.x, y, ground.y);
    // The faster a drop falls, the longer the streak it leaves.
    vec4 view = viewMatrix * vec4(center + vec3(0.0, position.y * drop.w * 0.05, 0.0), 1.0);
    // Never thinner than about a pixel, or it would flicker; what it gains in width it loses in light.
    float wide = max(0.0035, 0.0011 * -view.z);
    view.x += position.x * wide;
    vAlong = position.y + 0.5;
    // Gone by the lens, where a drop would be a pillar across the view.
    vFade = exp(-0.05 * -view.z) * smoothstep(0.8, 3.0, -view.z) * (0.0035 / wide) * (0.55 + 0.45 * fract(drop.x * 7.3));
    gl_Position = projectionMatrix * view;
  }
`;

const RAIN_FRAGMENT = /* glsl */ `
  uniform float opacity;
  varying float vAlong;
  varying float vFade;
  void main() {
    float streak = smoothstep(0.0, 0.9, vAlong) * (1.0 - smoothstep(0.9, 1.0, vAlong));
    gl_FragColor = vec4(vec3(0.82, 0.78, 0.74) * streak * opacity * vFade, 1.0);
    #include <colorspace_fragment>
  }
`;

const RIPPLE_VERTEX = /* glsl */ `
  #define RAIN_FIELD ${RAIN_FIELD.toFixed(1)}
  attribute vec3 spot;
  uniform float time;
  varying vec2 vUv;
  varying float vAge;
  void main() {
    // spot: x, z, phase. A ring that widens and fades, then starts again. The
    // field follows the camera as the rain does, and stops at the quay.
    vAge = fract(time * 0.9 + spot.z);
    vUv = position.xy;
    vec2 ground = cameraPosition.xz + mod(spot.xy - cameraPosition.xz, RAIN_FIELD) - RAIN_FIELD / 2.0;
    float size = ground.y > ${PLAZA_END.toFixed(1)} ? 0.36 : 0.0;
    vec3 world = vec3(ground.x + position.x * size, 0.004, ground.y + position.y * size);
    gl_Position = projectionMatrix * viewMatrix * vec4(world, 1.0);
  }
`;

const RIPPLE_FRAGMENT = /* glsl */ `
  uniform float opacity;
  varying vec2 vUv;
  varying float vAge;
  void main() {
    float r = length(vUv) * 2.0;
    float ring = 1.0 - smoothstep(0.0, 0.08, abs(r - vAge));
    float alpha = ring * (1.0 - vAge) * step(r, 1.0) * opacity;
    gl_FragColor = vec4(vec3(0.8, 0.76, 0.72) * alpha, 1.0);
    #include <colorspace_fragment>
  }
`;

const HAZE_VERTEX = /* glsl */ `
  varying float vHeight;
  varying float vEdge;
  varying float vDepth;
  void main() {
    vec4 view = modelViewMatrix * vec4(position, 1.0);
    vec3 normal = normalize(normalMatrix * normal);
    vEdge = abs(dot(normal, normalize(-view.xyz)));
    vHeight = uv.y;
    vDepth = -view.z;
    gl_Position = projectionMatrix * view;
  }
`;

const HAZE_FRAGMENT = /* glsl */ `
  uniform vec3 color;
  uniform float opacity;
  varying float vHeight;
  varying float vEdge;
  varying float vDepth;
  void main() {
    // Brightest under the lantern and through the cone's middle, fading with distance
    // and as the camera comes up to it, so that walking in or out of one shows no edge.
    // Smoothing an edge can carry both a little below zero, where pow has no answer.
    float glow = pow(max(vHeight, 0.0), 1.6) * pow(max(vEdge, 0.0), 3.0) * exp(-0.035 * vDepth) * smoothstep(0.3, 2.5, vDepth);
    gl_FragColor = vec4(color * glow * opacity, 1.0);
    #include <colorspace_fragment>
  }
`;

const MIST_VERTEX = /* glsl */ `
  varying vec3 vWorld;
  varying float vDepth;
  void main() {
    vec4 world = modelMatrix * vec4(position, 1.0);
    vWorld = world.xyz;
    vec4 view = viewMatrix * world;
    vDepth = -view.z;
    gl_Position = projectionMatrix * view;
  }
`;

const MIST_FRAGMENT = /* glsl */ `
  uniform float time;
  uniform float opacity;
  uniform vec3 color;
  varying vec3 vWorld;
  varying float vDepth;
  float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
  float noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), u.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x), u.y);
  }
  void main() {
    vec2 p = vWorld.xz * 0.35 + vec2(time * 0.05, time * 0.02);
    float n = noise(p) * 0.6 + noise(p * 2.3 - time * 0.03) * 0.4;
    float near = smoothstep(1.0, 5.0, vDepth) * exp(-0.04 * vDepth);
    // A sheet of mist seen along its edge would be a line across the view.
    float open = smoothstep(0.0, 0.12, abs(normalize(vWorld - cameraPosition).y));
    // It thins out before the walls, which would cut it off in a line.
    float clear = (1.0 - smoothstep(7.0, 11.0, abs(vWorld.x))) * (1.0 - smoothstep(4.0, 9.0, vWorld.z));
    gl_FragColor = vec4(color * smoothstep(0.35, 0.9, n) * near * open * clear * opacity, 1.0);
    #include <colorspace_fragment>
  }
`;

function additive(
  vertexShader: string,
  fragmentShader: string,
  uniforms: Record<string, THREE.IUniform>,
): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    vertexShader,
    fragmentShader,
    uniforms,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
  });
}

function puffTexture(): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 128;
  canvas.height = 128;
  const ctx = canvas.getContext('2d');
  if (ctx !== null) {
    const random = seeded(5);
    // A few soft blobs make a lumpy puff rather than a perfect disc.
    for (let i = 0; i < 9; i++) {
      const x = 40 + random() * 48;
      const y = 40 + random() * 48;
      const gradient = ctx.createRadialGradient(x, y, 0, x, y, 30 + random() * 14);
      gradient.addColorStop(0, 'rgba(255,255,255,0.35)');
      gradient.addColorStop(1, 'rgba(255,255,255,0)');
      ctx.fillStyle = gradient;
      ctx.fillRect(0, 0, 128, 128);
    }
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

const DOME_VERTEX = /* glsl */ `
  varying vec3 vDir;
  void main() {
    vDir = position;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const DOME_FRAGMENT = /* glsl */ `
  uniform sampler2D map;
  varying vec3 vDir;
  void main() {
    vec3 dir = normalize(vDir);
    vec2 uv = vec2(atan(dir.z, dir.x) * 0.15915494 + 0.5, asin(clamp(dir.y, -1.0, 1.0)) * 0.31830989 + 0.5);
    gl_FragColor = vec4(texture2D(map, uv).rgb, 1.0);
    #include <colorspace_fragment>
  }
`;

/**
 * The skyline panorama on a sphere that rides with the camera, drawn first
 * and behind everything. three.js would turn an equirect scene.background
 * into a cube map with faces as tall as the image, about 100 MB for the
 * 4096 panorama; sampling the panorama directly needs only the image.
 */
function backdropDome(map: THREE.Texture): THREE.Mesh {
  const dome = new THREE.Mesh(
    new THREE.SphereGeometry(1, 64, 32),
    new THREE.ShaderMaterial({
      vertexShader: DOME_VERTEX,
      fragmentShader: DOME_FRAGMENT,
      uniforms: { map: { value: map } },
      side: THREE.BackSide,
      depthTest: false,
      depthWrite: false,
      toneMapped: false,
    }),
  );
  dome.name = 'Backdrop';
  dome.frustumCulled = false;
  dome.renderOrder = -10;
  // Close to the camera's far plane. Its size makes no difference to the camera,
  // but the ground mirror clips what is below the ground, which takes a wide
  // band above the horizon from a small dome.
  dome.scale.setScalar(200);
  dome.onBeforeRender = (_renderer, _scene, camera) => {
    dome.position.copy(camera.position);
    dome.updateMatrixWorld();
  };
  return dome;
}

function glowTexture(): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 128;
  canvas.height = 128;
  const ctx = canvas.getContext('2d');
  if (ctx !== null) {
    const gradient = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
    gradient.addColorStop(0, 'rgba(255,255,255,1)');
    gradient.addColorStop(0.25, 'rgba(255,255,255,0.45)');
    gradient.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, 128, 128);
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

export interface MachineParts {
  /** The crank, which turns about its own origin. */
  crank: THREE.Object3D;
  /** Where the gumballs lie in the globe: x, y, z for each. */
  gums: readonly number[];
  gumRadius: number;
}

function isNumbers(value: unknown): value is number[] {
  return Array.isArray(value) && value.every((entry) => typeof entry === 'number');
}

/** The loaded street and its live layers. */
export class NoirStreet {
  readonly machine: MachineParts;
  private readonly root: THREE.Object3D;
  private readonly scene: THREE.Scene;
  private readonly renderer: THREE.WebGLRenderer;
  private readonly neon = new Map<string, THREE.MeshBasicMaterial>();
  /** Seconds on the scene's clock, for the shaders that move. */
  private readonly time: THREE.IUniform<number> = { value: 0 };
  private readonly steam: THREE.Sprite[] = [];
  /** Rain, ripples, mist, and steam: the layers the Effects switch hides. */
  private readonly weather = new THREE.Group();
  /** The lamps' light in the wet air. A camera below the ground would look up through it. */
  private readonly haze = new THREE.Group();
  private readonly environment: THREE.WebGLRenderTarget;
  /** The images disposeTree can't reach, since only shaders hold them. */
  private readonly images: THREE.Texture[];
  private readonly mirror: GroundMirror | null;
  /** What glows: the neon, the lamp glass, and the worm. */
  private readonly lamps = new Map<THREE.MeshBasicMaterial | THREE.SpriteMaterial, number>();
  private readonly wormGlow: THREE.Sprite;
  private readonly settings: TierSettings;
  private bloom: Bloom | null = null;
  private chosen: string | null = null;
  private effects: boolean;
  private readonly size = new THREE.Vector2(1, 1);

  private constructor(
    scene: THREE.Scene,
    renderer: THREE.WebGLRenderer,
    gltf: { scene: THREE.Group },
    textures: {
      environment: THREE.WebGLRenderTarget;
      surroundings: THREE.Texture;
      backdrop: THREE.Texture;
      sky: THREE.Texture;
      probe: THREE.Texture;
    },
    tier: Quality,
    effects: boolean,
  ) {
    this.scene = scene;
    this.renderer = renderer;
    this.root = gltf.scene;
    this.environment = textures.environment;
    const grain = grainTexture();
    this.images = [textures.backdrop, textures.sky, textures.probe, textures.surroundings, grain];
    this.settings = TIERS[tier];
    this.effects = effects;
    renderer.getSize(this.size);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, this.settings.pixelRatio));
    scene.environment = this.environment.texture;
    const probe: Probe = { map: textures.probe, from: PROBE_FROM, room: PLAZA_ROOM };
    const canal: Probe = { ...probe, room: CANAL_ROOM };
    const corner: Probe = { map: textures.surroundings, from: CORNER_FROM, room: PLAZA_ROOM };
    const ground: THREE.Object3D[] = [];
    this.root.traverse((node) => {
      if (GROUND.has(node.name)) {
        ground.push(node);
      }
    });
    this.mirror =
      this.settings.mirror > 0
        ? new GroundMirror([...ground, this.weather, this.haze], this.lamps, this.settings.mirrorSamples)
        : null;
    const glass = new THREE.MeshBasicMaterial({
      color: new THREE.Color('#ffd49a').multiplyScalar(2.2),
      toneMapped: false,
    });
    this.lamps.set(glass, LAMP_POWER);
    this.root.traverse((node) => {
      if (!(node instanceof THREE.Mesh)) {
        return;
      }
      const material: unknown = node.material;
      const name = material instanceof THREE.Material ? material.name : '';
      if (name.startsWith('Baked_') && material instanceof THREE.MeshStandardMaterial) {
        const wet = GROUND.has(name);
        const water = name === 'Baked_Canal';
        node.material = bakedSurface(material, {
          sky: textures.sky,
          // The backdrop was faded by the same haze when it was rendered, so the two meet.
          fog: art.backdrop.fog,
          probe: water ? canal : CORNER.has(name) ? corner : probe,
          ground: wet ? this.mirror : null,
          close: CLOSE.has(name)
            ? { lamps: lampsOn(name), time: this.time, water: wet, grain: wet || FINEST.has(name) ? null : grain }
            : null,
          waves: water ? this.time : null,
        });
        const tint = material instanceof THREE.MeshPhysicalMaterial ? material.specularColorMap : null;
        this.images.push(...[material.roughnessMap, material.normalMap, tint].filter((map) => map !== null));
        material.dispose();
      } else if (node.name.startsWith('Neon_')) {
        const page = node.name.slice('Neon_'.length);
        const glow = new THREE.MeshBasicMaterial({ color: NEON[page] ?? '#ffffff', toneMapped: false, fog: false });
        node.material = glow;
        this.neon.set(page, glow);
        this.lamps.set(glow, LAMP_POWER);
      } else if (node.name.startsWith('LampGlass')) {
        node.material = glass;
      } else if (node.name === 'Panes') {
        node.material = windowGlass(probe, art.backdrop.fog, this.mirror);
      } else if (node.name === 'Machine_Eyes') {
        // The beast on the crest watches with violet eyes, bright enough to bloom.
        node.material = new THREE.MeshBasicMaterial({
          color: new THREE.Color('#c46aff').multiplyScalar(2.6),
          toneMapped: false,
        });
      }
    });
    // Compression moves each mesh's origin to its bounds' center, so the crank
    // turns inside a pivot set at its hub rather than about its own origin.
    const part = this.root.children.find((node) => node.name === 'Baked_Crank');
    if (part === undefined) {
      throw new Error('The street scene has no crank.');
    }
    const crank = new THREE.Group();
    crank.name = 'Machine_CrankPivot';
    crank.position.copy(CRANK_HUB);
    this.root.add(crank);
    this.root.updateMatrixWorld(true);
    crank.attach(part);
    const globe = this.root.children.find(
      (node): node is THREE.Mesh => node instanceof THREE.Mesh && node.name === 'Machine_Globe',
    );
    const { gums, gumRadius }: { gums?: unknown; gumRadius?: unknown } = globe?.userData ?? {};
    if (globe === undefined || !isNumbers(gums) || typeof gumRadius !== 'number') {
      throw new Error('The street scene has no globe of gumballs.');
    }
    const shells = glassShells(globe.geometry, textures.surroundings, CORNER_LAMPS, this.time);
    shells.applyMatrix4(globe.matrix);
    this.root.add(shells);
    globe.removeFromParent();
    this.machine = { crank, gums, gumRadius };
    scene.add(this.root);
    this.root.add(this.weather, this.haze);
    this.root.add(backdropDome(textures.backdrop));
    this.wormGlow = new THREE.Sprite(
      new THREE.SpriteMaterial({
        map: glowTexture(),
        color: '#ff8a38',
        blending: THREE.AdditiveBlending,
        transparent: true,
        depthWrite: false,
        fog: false,
        toneMapped: false,
      }),
    );
    this.wormGlow.position.copy(WORM_GLOW);
    this.wormGlow.renderOrder = 1;
    this.root.add(this.wormGlow);
    this.lamps.set(this.wormGlow.material, WORM_POWER);
    this.addHaze();
    this.addRain();
    this.addRipples();
    this.addMist();
    this.addSteam();
    this.highlight(null);
    this.setEffects(effects);
  }

  /**
   * Loads the street for a tier. Rejects when a file fails to load, or when
   * the signal aborts, which also cancels the model's download. A load that
   * rejects frees the images it had.
   */
  static async load(
    scene: THREE.Scene,
    renderer: THREE.WebGLRenderer,
    tier: Quality,
    effects: boolean,
    signal: AbortSignal,
  ): Promise<NoirStreet> {
    signal.throwIfAborted();
    // The model is fetched here rather than through GLTFLoader.load, whose
    // FileLoader shares one request per URL across every loader: aborting a
    // street torn down as the next one starts would cancel the next one's
    // download too. The textures load through <img>, which can't be
    // cancelled, but they are small next to the model.
    const file = `${BASE}/${TIERS[tier].file}`;
    const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
    const made: { dispose(): void }[] = [];
    if (PackedTextures.suits(renderer)) {
      const packed = new PackedTextures(renderer);
      made.push(packed);
      loader.register((parser) => packed.reader(parser));
    }
    const model = fetch(file, { signal })
      .then(async (response) => {
        if (!response.ok || response.body === null) {
          throw new Error(`${file} answered ${response.status}.`);
        }
        return new Response(response.body.pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
      })
      .then(async (data) => loader.parseAsync(data, `${BASE}/`));
    try {
      const textures = new THREE.TextureLoader();
      const [gltf, equirect, probe, backdrop, sky] = await Promise.all([
        model,
        textures.loadAsync(`${BASE}/environment.webp`),
        textures.loadAsync(`${BASE}/probe.webp`),
        textures.loadAsync(`${BASE}/${TIERS[tier].backdrop}`),
        textures.loadAsync(`${BASE}/sky.webp`),
      ]);
      made.push(equirect, probe, backdrop, sky);
      signal.throwIfAborted();
      for (const texture of [equirect, probe, backdrop, sky]) {
        texture.colorSpace = THREE.SRGBColorSpace;
      }
      probe.wrapS = THREE.RepeatWrapping;
      equirect.mapping = THREE.EquirectangularReflectionMapping;
      // The dome and the fog look these up by direction, so they wrap in
      // longitude and skip mipmaps, which would show a seam where u wraps.
      // Neither is drawn smaller than its size, so mipmaps would buy nothing.
      for (const texture of [backdrop, sky]) {
        texture.wrapS = THREE.RepeatWrapping;
        texture.generateMipmaps = false;
        texture.minFilter = THREE.LinearFilter;
      }
      const pmrem = new THREE.PMREMGenerator(renderer);
      const environment = pmrem.fromEquirectangular(equirect);
      pmrem.dispose();
      made.push(environment);
      // The corner's surfaces and the globe also look things up in it directly.
      equirect.wrapS = THREE.RepeatWrapping;
      equirect.needsUpdate = true;
      return new NoirStreet(
        scene,
        renderer,
        gltf,
        { environment, surroundings: equirect, backdrop, sky, probe },
        tier,
        effects,
      );
    } catch (error) {
      scene.environment = null;
      for (const item of made) {
        item.dispose();
      }
      throw error;
    }
  }

  /** Brightens the chosen page's sign and dims the others; null lights them all evenly. */
  highlight(page: string | null): void {
    this.chosen = page;
    for (const [id, material] of this.neon) {
      const level = page === null ? NEON_IDLE : id === page ? NEON_CHOSEN : NEON_DIM;
      material.color.set(NEON[id] ?? '#ffffff').multiplyScalar(level);
    }
  }

  /**
   * Turns the bloom and the weather layers on or off; the baked street and neon
   * stay. Off frees the bloom's buffers, which on the high tier are large.
   */
  setEffects(on: boolean): void {
    this.effects = on;
    this.weather.visible = on;
    if (!on) {
      this.freeEffects();
      return;
    }
    this.bloom ??= new Bloom(this.renderer, this.scene, this.size, this.settings.samples);
  }

  /** Sizes the effect buffers and the ground mirror to the stage, in CSS pixels. */
  setSize(width: number, height: number): void {
    this.size.set(width, height);
    this.mirror?.setSize(width * this.settings.mirror, height * this.settings.mirror);
    this.bloom?.setSize(width, height);
  }

  /** Advances the live layers. A frozen clock (reduced motion) leaves them still. */
  update(now: number, reducedMotion: boolean): void {
    const time = reducedMotion ? 0 : now;
    this.time.value = time;
    // The worm breathes: its tip swells and fades slowly.
    const breath = 0.5 + 0.5 * Math.sin(time * 0.9);
    this.wormGlow.material.opacity = 0.55 + breath * 0.45;
    this.wormGlow.scale.setScalar(5.5 + breath * 2);
    for (const [i, puff] of this.steam.entries()) {
      const age = (time * 0.18 + i / this.steam.length) % 1;
      puff.position.set(MANHOLE.x + Math.sin(i * 2.1 + age * 2) * 0.2, 0.1 + age * 2.6, MANHOLE.z + age * 0.5);
      puff.scale.setScalar(0.6 + age * 2.2);
      puff.material.opacity = Math.sin(age * Math.PI) * 0.22;
    }
    if (!reducedMotion && this.chosen !== null) {
      // The chosen sign hums a little.
      const glow = this.neon.get(this.chosen);
      glow?.color.set(NEON[this.chosen] ?? '#ffffff').multiplyScalar(NEON_CHOSEN + Math.sin(now * 3) * 0.4);
    }
    if (!reducedMotion) {
      // A tired tube that drops out for a beat now and then.
      const home = this.neon.get('home');
      if (home !== undefined && this.chosen !== 'home') {
        const out = Math.sin(now * 2.3) > 0.93 && Math.sin(now * 37) > 0;
        home.color
          .set(NEON['home'] ?? '#ffffff')
          .multiplyScalar(out ? 0.25 : this.chosen === null ? NEON_IDLE : NEON_DIM);
      }
    }
  }

  render(camera: THREE.PerspectiveCamera): void {
    this.mirror?.update(this.renderer, this.scene, camera);
    if (this.effects && this.bloom !== null) {
      this.bloom.render(camera);
      return;
    }
    this.renderer.render(this.scene, camera);
  }

  /** Frees what the scene's own cleanup can't reach: the panoramas, the mirror, and the effect targets. */
  dispose(): void {
    this.scene.environment = null;
    this.environment.dispose();
    for (const image of this.images) {
      image.dispose();
    }
    this.mirror?.dispose();
    this.freeEffects();
  }

  private freeEffects(): void {
    this.bloom?.dispose();
    this.bloom = null;
  }

  private addRain(): void {
    const count = this.settings.rain;
    const random = seeded(31);
    const quad = new THREE.PlaneGeometry(1, 1);
    const geometry = new THREE.InstancedBufferGeometry();
    geometry.index = quad.index;
    geometry.setAttribute('position', quad.getAttribute('position'));
    const drops = new Float32Array(count * 4);
    for (let i = 0; i < count; i++) {
      drops.set([random() * RAIN_FIELD, random() * RAIN_FIELD, random() * 9, 7 + random() * 4], i * 4);
    }
    geometry.setAttribute('drop', new THREE.InstancedBufferAttribute(drops, 4));
    geometry.instanceCount = count;
    const rain = new THREE.Mesh(
      geometry,
      additive(RAIN_VERTEX, RAIN_FRAGMENT, { time: this.time, opacity: { value: 0.55 } }),
    );
    rain.frustumCulled = false;
    rain.renderOrder = 3;
    this.weather.add(rain);
  }

  private addRipples(): void {
    const count = this.settings.ripples;
    const random = seeded(43);
    const quad = new THREE.PlaneGeometry(1, 1);
    const geometry = new THREE.InstancedBufferGeometry();
    geometry.index = quad.index;
    geometry.setAttribute('position', quad.getAttribute('position'));
    const spots = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      spots.set([random() * RAIN_FIELD, random() * RAIN_FIELD, random()], i * 3);
    }
    geometry.setAttribute('spot', new THREE.InstancedBufferAttribute(spots, 3));
    geometry.instanceCount = count;
    const ripples = new THREE.Mesh(
      geometry,
      additive(RIPPLE_VERTEX, RIPPLE_FRAGMENT, { time: this.time, opacity: { value: 0.22 } }),
    );
    ripples.frustumCulled = false;
    ripples.renderOrder = 2;
    this.weather.add(ripples);
  }

  private addHaze(): void {
    // A unit cone, stretched from each lantern down to the ground.
    const geometry = new THREE.ConeGeometry(1, 1, 32, 1, true);
    const material = additive(HAZE_VERTEX, HAZE_FRAGMENT, {
      color: { value: new THREE.Color('#ffc98a') },
      opacity: { value: 0.13 },
    });
    for (const [x, y, z, radius] of LANTERNS) {
      const cone = new THREE.Mesh(geometry, material);
      cone.scale.set(radius, y, radius);
      cone.position.set(x, y / 2, z);
      cone.renderOrder = 2;
      this.haze.add(cone);
    }
    // The headlamps' beams, from each lamp to about where they meet the ground.
    const reach = 6;
    for (const { at, aim } of HEADLAMPS) {
      const beam = new THREE.Mesh(geometry, material);
      beam.scale.set(1.25, reach, 1.25);
      beam.position.copy(at).addScaledVector(aim, reach / 2);
      beam.quaternion.setFromUnitVectors(new THREE.Vector3(0, -1, 0), aim);
      beam.renderOrder = 2;
      this.haze.add(beam);
    }
  }

  private addMist(): void {
    for (let i = 0; i < this.settings.mist; i++) {
      const mist = new THREE.Mesh(
        new THREE.PlaneGeometry(20, 47),
        additive(MIST_VERTEX, MIST_FRAGMENT, {
          time: this.time,
          opacity: { value: 0.035 },
          // Ember-lit mist, under a burning sky.
          color: { value: new THREE.Color('#c48a6a') },
        }),
      );
      mist.rotation.x = -Math.PI / 2;
      // From the near wall to the quay.
      mist.position.set(0, 0.35 + i * 0.6, -14.5);
      mist.renderOrder = 2;
      this.weather.add(mist);
    }
  }

  private addSteam(): void {
    const texture = puffTexture();
    for (let i = 0; i < this.settings.steam; i++) {
      const puff = new THREE.Sprite(
        new THREE.SpriteMaterial({ map: texture, color: '#94714c', transparent: true, depthWrite: false, opacity: 0 }),
      );
      puff.renderOrder = 2;
      this.steam.push(puff);
      this.weather.add(puff);
    }
  }
}
