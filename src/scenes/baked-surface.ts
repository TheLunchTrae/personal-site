import * as THREE from 'three';
import { Reflector } from 'three/addons/objects/Reflector.js';

// Draws geometry whose light the pipeline in art/pipeline baked. The bake holds
// only light that looks the same from everywhere, so the shine is added here,
// from the camera's own point of view: the ground mirrors the scene itself, and
// every other surface looks up a panorama of it.

/** How the haze thickens with distance; the same formula fogs the backdrop in panorama.py. */
interface Fog {
  density: number;
  max: number;
}

/** A panorama of the scene from one spot, for surfaces to reflect. */
export interface Probe {
  /** Equirectangular, with mipmaps, which blur it for rough surfaces. */
  map: THREE.Texture;
  /** Where the panorama was rendered from. */
  from: THREE.Vector3;
  /** The space around it. Reflections land on its sides, so they shift as the camera moves. */
  room: THREE.Box3;
}

/** A light close enough to put its own highlight on a surface, beside what the bake holds. */
export interface Lamp {
  at: THREE.Vector3;
  /** Its color, times its strength a meter away. */
  color: THREE.Color;
  /** How wide it is, in meters; wide lamps make soft highlights. */
  size: number;
  /** Which way it shines, as a unit vector, or zero for a lamp that shines every way. */
  aim: THREE.Vector3;
}

/**
 * What a surface seen from close by adds: bumps on every side, highlights from
 * the lamps around it, and, on standing water, rings from the rain. The
 * pipeline bakes its atlas with more in it: see `close` in docs/3d.md.
 */
export interface CloseUp {
  lamps: readonly Lamp[];
  /** Seconds on the scene's clock. */
  time: THREE.IUniform<number>;
  /** Whether smooth parts are puddles rather than polish. */
  water: boolean;
  /** From `grainTexture`, for a surface whose own textures are too coarse to stand beside; null for one that isn't. */
  grain: THREE.Texture | null;
}

/** The materials that glow, and how many times brighter each is than the screen shows it. */
type Lamps = ReadonlyMap<THREE.MeshBasicMaterial | THREE.SpriteMaterial, number>;

/**
 * How many times taller the mirror's view is than the camera's. Rough ground
 * gathers light from far above what the camera could see mirrored in it, such
 * as a street lamp whose image falls below the frame.
 */
const MIRROR_REACH = 2.4;

/**
 * How many times wider it is. Rough ground averages so much of the mirror's
 * image that a lamp crossing its edge would light or darken the whole street at
 * once, so lamps fade out over the part that is wider than the screen.
 */
const MIRROR_WIDTH = 1.3;

const EDGES_VERTEX = /* glsl */ `
  varying vec2 vAt;
  void main() {
    vAt = uv;
    gl_Position = vec4(position.xy * 2.0, 0.0, 1.0);
  }
`;

const EDGES_FRAGMENT = /* glsl */ `
  varying vec2 vAt;
  void main() {
    vec2 inside = smoothstep(vec2(0.0), vec2(0.5 - 0.5 / MIRROR_WIDTH, 0.08), min(vAt, 1.0 - vAt));
    gl_FragColor = vec4(vec3(inside.x * inside.y), 1.0);
  }
`;

/** How many times brighter a lit room is than the screen shows it. */
const ROOM_POWER = 3.5;

/** The scene mirrored in the ground, y = 0, redrawn for each frame's camera. */
export class GroundMirror {
  readonly texture: THREE.Texture;
  /** Takes a point in the reflector's own space to where it shows in the texture. */
  readonly matrix: THREE.IUniform<unknown>;
  /** The height of the mirror's view one meter out, which turns angles into texels. */
  readonly span: THREE.IUniform<number> = { value: 1 };
  /** How deep in the mirror's view each texel lies. */
  readonly depth: THREE.DepthTexture;
  /** What turns that depth, times the distance to the ground, into how much of a reflected ray lies past the ground. */
  readonly past: THREE.IUniform<number> = { value: 0 };
  /** How many times brighter window glass draws the room behind it. */
  readonly rooms: THREE.IUniform<number> = { value: 1 };
  private readonly view = new THREE.PerspectiveCamera();
  private readonly reflector: Reflector;
  private readonly material: THREE.ShaderMaterial;
  /** Drawn over the mirror's image last, to fade it out toward its edges. */
  private readonly edges = new THREE.Mesh(
    new THREE.PlaneGeometry(1, 1),
    new THREE.ShaderMaterial({
      vertexShader: EDGES_VERTEX,
      fragmentShader: EDGES_FRAGMENT,
      defines: { MIRROR_WIDTH },
      transparent: true,
      depthTest: false,
      depthWrite: false,
      blending: THREE.CustomBlending,
      blendSrc: THREE.ZeroFactor,
      blendDst: THREE.SrcColorFactor,
    }),
  );
  /** Off while the mirror draws: the ground, which would hide the rest from below, and layers it can skip. */
  private readonly hidden: readonly THREE.Object3D[];
  private readonly lamps: Lamps;

  /**
   * The screen can't show how bright lamps and lit rooms are, and doesn't need to. The mirror
   * does, since wet ground gives back only a little of their light and rough
   * ground spreads that into a long streak.
   */
  constructor(hidden: readonly THREE.Object3D[], lamps: Lamps, samples: number) {
    this.hidden = hidden;
    this.lamps = lamps;
    this.reflector = new Reflector(new THREE.PlaneGeometry(1, 1), { multisample: samples });
    // Reflector mirrors in its own z = 0 plane, so this lays it flat.
    this.reflector.rotation.x = -Math.PI / 2;
    this.reflector.updateMatrixWorld();
    this.depth = new THREE.DepthTexture(1, 1, THREE.UnsignedIntType);
    this.reflector.getRenderTarget().depthTexture = this.depth;
    this.texture = this.reflector.getRenderTarget().texture;
    this.texture.generateMipmaps = true;
    this.texture.minFilter = THREE.LinearMipmapLinearFilter;
    const { material } = this.reflector;
    const matrix = material instanceof THREE.ShaderMaterial ? material.uniforms['textureMatrix'] : undefined;
    if (!(material instanceof THREE.ShaderMaterial) || matrix === undefined) {
      throw new TypeError('The reflector has no texture matrix.');
    }
    this.material = material;
    this.matrix = matrix;
    this.edges.frustumCulled = false;
    this.edges.renderOrder = Infinity;
  }

  /** Sizes the image for a camera's view of this many pixels. */
  setSize(width: number, height: number): void {
    const [wide, tall] = [width * MIRROR_WIDTH, height * MIRROR_REACH];
    this.reflector.getRenderTarget().setSize(Math.max(1, Math.round(wide)), Math.max(1, Math.round(tall)));
  }

  update(renderer: THREE.WebGLRenderer, scene: THREE.Scene, camera: THREE.PerspectiveCamera): void {
    camera.updateMatrixWorld();
    const { view } = this;
    // Not the camera's children, which would pile up here frame by frame.
    view.copy(camera, false);
    const reach = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) * MIRROR_REACH;
    view.fov = THREE.MathUtils.radToDeg(Math.atan(reach)) * 2;
    view.aspect = (camera.aspect * MIRROR_WIDTH) / MIRROR_REACH;
    view.updateProjectionMatrix();
    this.span.value = reach * 2;
    const shown = this.hidden.filter((object) => object.visible);
    for (const object of shown) {
      object.visible = false;
    }
    for (const [{ color }, power] of this.lamps) {
      color.multiplyScalar(power);
    }
    this.rooms.value = ROOM_POWER;
    scene.add(this.edges);
    // The reflector draws its mirror image when a scene is about to draw it. It is
    // never in the scene itself: the baked ground shows the image instead.
    this.reflector.onBeforeRender(renderer, scene, view, this.reflector.geometry, this.material, new THREE.Group());
    // The reflector leans its near plane onto the ground, which makes a texel's
    // depth its height over its distance, times a constant. The eye, its image
    // below the ground, and what it sees make similar triangles, so the same
    // number gives the part of the way that lies past the ground.
    this.past.value = -2 / this.reflector.getReflectionCamera(view).projectionMatrix.elements[14];
    for (const [{ color }, power] of this.lamps) {
      color.multiplyScalar(1 / power);
    }
    this.rooms.value = 1;
    scene.remove(this.edges);
    for (const object of shown) {
      object.visible = true;
    }
  }

  dispose(): void {
    this.reflector.geometry.dispose();
    this.reflector.dispose();
    this.depth.dispose();
    this.edges.geometry.dispose();
    this.edges.material.dispose();
  }
}

const VERTEX_HEAD = /* glsl */ `
  varying vec3 vWorld;
  varying vec3 vFacing;
`;

const VERTEX_BODY = /* glsl */ `
  vWorld = (modelMatrix * vec4(transformed, 1.0)).xyz;
  vFacing = mat3(modelMatrix) * normal;
`;

/** Looks up the panorama a probe holds, from where a surface is. */
const PROBE_HEAD = /* glsl */ `
  varying vec3 vWorld;
  varying vec3 vFacing;
  uniform sampler2D probeMap;
  uniform vec3 probeFrom;
  uniform vec3 roomMin;
  uniform vec3 roomMax;
  uniform float fogDensity;
  uniform float fogMax;

  vec2 equirectangular(vec3 dir) {
    return vec2(atan(dir.z, dir.x) * RECIPROCAL_PI2 + 0.5, asin(clamp(dir.y, -1.0, 1.0)) * RECIPROCAL_PI + 0.5);
  }

  // How wide a rough surface smears what it reflects, in radians.
  float smear(float roughness) {
    return 4.0 * roughness * roughness;
  }

  // Where a reflection lands: on the room's side, or far off from outside the room.
  vec3 landing(vec3 dir) {
    vec3 safe = dir + vec3(1e-5);
    vec3 sides = max((roomMin - vWorld) / safe, (roomMax - vWorld) / safe);
    float reach = min(min(sides.x, sides.y), sides.z);
    return vWorld + dir * (reach > 0.0 ? reach : 100.0);
  }

  vec3 probeLight(vec3 dir, float roughness) {
    vec3 seen = normalize(landing(dir) - probeFrom);
    float texels = float(textureSize(probeMap, 0).x) * RECIPROCAL_PI2;
    return textureLod(probeMap, equirectangular(seen), log2(1.0 + smear(roughness) * texels)).rgb;
  }

  // The panoramas and the baked surfaces hold light as a screen shows it, so
  // lamps and lit windows in them are no brighter than white. This gives them
  // back some of what they lost, up to where the live lamps take over.
  vec3 relit(vec3 shown) {
    float peak = max(max(shown.r, shown.g), shown.b);
    return shown * (peak < 1.0 ? 1.0 / (1.2 - 0.85 * peak) : max(1.0 / (0.35 * peak), 1.0));
  }

  float haze(float distance) {
    return min(1.0 - exp(-pow(fogDensity * distance, 2.0)), fogMax);
  }
`;

const FRAGMENT_HEAD = /* glsl */ `
  ${PROBE_HEAD}
  uniform sampler2D surfaceMap;
  uniform sampler2D bumpMap;
  uniform sampler2D skyMap;
  uniform sampler2D mirrorMap;
  uniform mat4 mirrorMatrix;
  uniform float mirrorSpan;
  uniform highp sampler2D mirrorDepth;
  uniform float mirrorPast;
  uniform float time;
  #ifdef CLOSE_UP
    uniform vec3 lampAt[CLOSE_UP];
    uniform vec3 lampColor[CLOSE_UP];
    uniform float lampSize[CLOSE_UP];
    uniform vec3 lampAim[CLOSE_UP];
    uniform sampler2D tintMap;
  #endif
  #ifdef GRAIN
    uniform sampler2D grainMap;

    // The pits and specks of a surface, finer than its baked textures hold: how
    // they tilt it, and how light each spot is. They lie on the world's axes, so
    // no layout is needed, and average out where they are too far off to see.
    vec3 grain(vec3 normal) {
      vec3 across = abs(normal);
      vec2 on = across.y > max(across.x, across.z) ? vWorld.xz : vec2(across.x > across.z ? vWorld.z : vWorld.x, vWorld.y);
      return (texture2D(grainMap, on * 1.7).rgb + texture2D(grainMap, on.yx * 5.3 + 0.37).rgb) - 1.0;
    }
  #endif

  #ifdef WAVES
    // How wind tilts open water, and how much of that is too fine to see: waves
    // that each run their own way and drag the next, shorter ones along.
    vec3 waves(vec2 at) {
      float pixel = length(fwidth(at));
      vec2 tilt = vec2(0.0);
      float unseen = 0.0;
      vec2 along = vec2(0.47, 0.88);
      float wide = 2.3;
      // It comes in gusts, so some of the water lies calmer than the rest.
      float gust = 0.012 + 0.008 * sin(at.x * 0.31 + time * 0.11 + 1.7 * sin(at.y * 0.23)) * sin(at.y * 0.47 - time * 0.07);
      for (int i = 0; i < 10; i++) {
        float turns = PI2 / wide;
        float phase = dot(at, along) * turns + time * sqrt(9.8 * turns) * 0.5 + float(i) * 2.1;
        float shown = 1.0 - smoothstep(0.2, 0.6, pixel / wide);
        tilt += along * cos(phase) * shown * gust;
        unseen += 1.0 - shown;
        at += along * sin(phase) * wide * 0.07;
        along = mat2(-0.66, 0.75, -0.75, -0.66) * along;
        wide *= 0.68;
      }
      return vec3(tilt, unseen * 0.00003);
    }
  #endif

  // The normal that the baked bumps give the ground. Its length falls short of
  // one where the texture averages bumps that point different ways.
  vec3 bumped(vec3 normal, float roughness) {
    vec3 bump = texture2D(bumpMap, vMapUv).xyz * 2.0 - 1.0;
    #ifdef STANDING_WATER
      // Rain fills a stone's grain, so light rolls over its shoulders instead of
      // breaking off at each one: mostly the shape is left, from a blurred copy.
      bump = mix(bump, texture2D(bumpMap, vMapUv, 2.0).xyz * 2.0 - 1.0, 0.7);
    #endif
    // Smooth ground is standing water, which is level. The image's compression
    // leaves faint blocks there, which would break up a sharp reflection.
    #if !defined(CLOSE_UP) || defined(STANDING_WATER)
      bump = mix(vec3(0.0, 0.0, 1.0), bump, smoothstep(0.03, 0.2, roughness));
    #endif
    vec3 east = cross(dFdy(vWorld), normal);
    vec3 north = cross(normal, dFdx(vWorld));
    vec2 across = dFdx(vMapUv);
    vec2 up = dFdy(vMapUv);
    vec3 tangent = east * across.x + north * up.x;
    vec3 bitangent = east * across.y + north * up.y;
    float size = inversesqrt(max(max(dot(tangent, tangent), dot(bitangent, bitangent)), 1e-20));
    // glTF images run down the page, so green points against v.
    return tangent * size * bump.x - bitangent * size * bump.y + normal * bump.z;
  }

  vec3 mirrorLight(vec3 dir, float roughness, float facing) {
    // The mirror's image is taken from below the ground, looking at the scene
    // itself, so a reflection shows wherever the point it lands on does. The
    // mirror's own space is the world turned a quarter about x.
    vec3 lands = landing(normalize(vec3(dir.x, max(dir.y, 0.02), dir.z)));
    vec4 shown = mirrorMatrix * vec4(lands.x, -lands.z, lands.y, 1.0);
    vec2 at = shown.xy / max(shown.w, 1e-3);
    vec2 size = vec2(textureSize(mirrorMap, 0));
    // Rough ground draws a light out into a streak toward the viewer, so the
    // smear is as tall as on any surface but only as wide as the ground tilts.
    float smeared = min(smear(roughness) / mirrorSpan, 0.5);
    // What stands on the ground shows sharp at its foot, and what is far above it
    // blurs, since a tilted ray strays further the longer it runs.
    float past = 0.0;
    for (int i = 0; i < 6; i++) {
      past += textureLod(mirrorDepth, at + vec2(0.0, (float(i) - 2.5) / 6.0 * smeared), 0.0).r;
    }
    smeared *= clamp(past / 6.0 * mirrorPast / gl_FragCoord.w, 0.02, 1.0);
    // Never finer than a few texels, or the edges of a sharp image show its steps.
    float tall = max(smeared, 2.5 / size.y);
    float texels = smeared * size.y;
    // In a sharp image a lamp is so bright that any share of it fills a texel, so
    // there each sample counts for less the brighter it is: Karis's average.
    float even = smoothstep(2.0, 12.0, texels);
    vec3 light = vec3(0.0);
    float total = 0.0;
    for (int i = 0; i < 12; i++) {
      // A streak is bright at its heart and has no end, only a long fade, as GGX
      // does. So samples crowd its middle and thin out along its tails, where each
      // takes in as much of the image as lies between it and the next.
      float u = (float(i) - 5.5) / 6.0;
      float fall = 1.0 - u * u;
      float offset = 0.4 * u / fall * tall;
      float gap = 0.4 * (1.0 + u * u) / (fall * fall) / 6.0 * tall;
      float wide = even * size.y * max(gap, tall * max(facing, 0.125));
      float level = log2(1.0 + wide);
      // Texels are square, so side by side they would keep a sign's upright edges.
      float aside = (fract(float(i) * 0.618 + 0.3) - 0.5) * (2.5 * (1.0 - even) + 1.4 * wide) / size.x;
      vec3 found = relit(textureLod(mirrorMap, at + vec2(aside, offset), level).rgb);
      float weight = mix(1.0 / (1.0 + max(max(found.r, found.g), found.b)), 1.0, even);
      light += found * weight;
      total += weight;
    }
    light /= total;
    #ifdef WAVES
      // The mirror shows nothing below the ground, where water sees its own dark walls.
      light *= smoothstep(-0.3, 0.1, lands.y);
    #endif
    return light;
  }

  // The share of light a surface reflects, by angle and roughness: Karis's fit
  // for GGX, "Physically Based Shading on Mobile".
  vec3 reflectedShare(vec3 reflectance, float roughness, float facing) {
    vec4 r = roughness * vec4(-1.0, -0.0275, -0.572, 0.022) + vec4(1.0, 0.0425, 1.04, -0.04);
    float a = min(r.x * r.x, exp2(-9.28 * facing)) * r.x + r.y;
    vec2 scale = vec2(-1.04, 1.04) * a + r.zw;
    return reflectance * scale.x + scale.y;
  }

  #ifdef CLOSE_UP
    // The lamps' highlights: GGX, with each lamp's width added to the roughness.
    vec3 highlights(vec3 normal, vec3 dir, vec3 reflectance, float roughness) {
      vec3 light = vec3(0.0);
      float facing = max(-dot(normal, dir), 1e-3);
      for (int i = 0; i < CLOSE_UP; i++) {
        vec3 to = lampAt[i] - vWorld;
        float reach = length(to);
        to /= reach;
        float lit = dot(normal, to);
        if (lit <= 0.0) {
          continue;
        }
        float a = max(roughness * roughness, 0.012);
        float wide = min(a + lampSize[i] / (3.0 * reach), 1.0);
        vec3 between = normalize(to - dir);
        float peak = max(dot(normal, between), 0.0);
        float bell = peak * peak * (wide * wide - 1.0) + 1.0;
        float spread = a * a * RECIPROCAL_PI / (bell * bell);
        float k = a * 0.5;
        float seen = 0.25 / ((facing * (1.0 - k) + k) * (lit * (1.0 - k) + k));
        vec3 share = reflectance + (1.0 - reflectance) * pow(1.0 - clamp(dot(to, between), 0.0, 1.0), 5.0);
        float beam = mix(1.0, smoothstep(0.1, 0.9, -dot(to, lampAim[i])), dot(lampAim[i], lampAim[i]));
        light += lampColor[i] * share * (beam * spread * seen * lit / (reach * reach));
      }
      return light;
    }

    float hashed(vec2 p) {
      return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
    }

    // How raindrops tilt standing water: rings that spread from a spot in each
    // cell of the ground and die away, then start again somewhere else.
    vec2 rings(vec2 ground) {
      vec2 tilt = vec2(0.0);
      for (int layer = 0; layer < 3; layer++) {
        float cell = 0.42 + 0.17 * float(layer);
        vec2 at = ground / cell + float(layer) * 7.3;
        vec2 id = floor(at);
        float clock = time * (0.75 + 0.2 * float(layer)) + hashed(id + 3.1);
        float turn = floor(clock);
        float age = clock - turn;
        vec2 spot = 0.3 + 0.4 * vec2(hashed(id + turn * 1.7), hashed(id - turn * 2.3));
        vec2 out_ = (fract(at) - spot) * cell;
        float away = length(out_);
        float front = age * 0.3 * cell;
        float behind = away - front;
        float wave = sin(behind * 210.0) * exp(-4225.0 * behind * behind);
        tilt += out_ / max(away, 1e-3) * wave * (1.0 - age) * (1.0 - age);
      }
      return tilt;
    }

    // What a surface reflects of its surroundings and the lamps, given how open
    // to them the pipeline found the spot.
    vec3 shineOf(vec3 normal, vec3 flatNormal, vec3 dir, vec3 reflectance, float roughness, float openness) {
      float facing = clamp(-dot(normal, dir), 0.02, 1.0);
      vec3 mirrored = reflect(dir, normal);
      vec3 seen = relit(probeLight(mirrored, roughness));
      #ifdef GROUND_MIRROR
        seen = mix(seen, mirrorLight(mirrored, roughness, facing), smoothstep(0.6, 0.86, normal.y));
      #endif
      // Creases see little of what they would reflect: Lagarde's fit.
      float open = clamp(pow(facing + openness, exp2(-16.0 * roughness - 1.0)) - 1.0 + openness, 0.0, 1.0);
      // A bump can lean a reflection into the surface itself, which is dark.
      open *= smoothstep(-0.25, 0.1, dot(mirrored, flatNormal));
      return (seen * reflectedShare(reflectance, roughness, facing) + highlights(normal, dir, reflectance, roughness)) * open;
    }
  #endif
`;

const FRAGMENT_BODY = /* glsl */ `
  {
    vec3 ray = vWorld - cameraPosition;
    float distance = length(ray);
    vec3 dir = ray / max(distance, 1e-4);
    vec3 normal = normalize(vFacing);
    normal = faceforward(normal, dir, normal);
    vec4 surface = texture2D(surfaceMap, vMapUv);
    float roughness = surface.g;
    float facing = clamp(-dot(normal, dir), 0.0, 1.0);
    vec3 reflectance = vec3(surface.b * surface.b);
    vec3 shine;
    #ifdef CLOSE_UP
      #ifdef STANDING_WATER
        // How much of this spot is under water. The two are lit apart and then
        // mixed, so that the water's edge is as soft as the texture has it.
        float standing = clamp((0.17 - surface.g) / 0.158, 0.0, 1.0);
        roughness = max(roughness, 0.17);
      #endif
      vec3 bump = bumped(normal, surface.g);
      float evenness = length(bump);
      vec3 flatNormal = normal;
      normal = bump / evenness;
      float scatter = max(1.0 - evenness - 0.01, 0.0) / evenness;
      #ifdef GRAIN
        vec3 specks = grain(flatNormal);
        normal = normalize(normal + (specks.x * vec3(flatNormal.z, 0.0, -flatNormal.x) + specks.y * vec3(0.0, 1.0, 0.0)) * 0.18);
        roughness = clamp(roughness + specks.z * 0.25, 0.04, 1.0);
        outgoingLight *= 1.0 + specks.z * 0.55;
      #endif
      #ifdef STANDING_WATER
        // Seen at a slant, a stone's shape is finer than a pixel along the view
        // but not across it, where it would glitter.
        float slant = 1.0 - smoothstep(0.1, 0.7, facing);
        normal = normalize(mix(normal, flatNormal, 0.45 * slant));
        // Its bumps then scatter evenly: how much the image averages them is too
        // coarse a measure on stone this smooth, and draws patches on it. The
        // film on it thickens toward the water, and evens them out.
        scatter = mix(0.002, 0.009, smoothstep(0.17, 0.34, surface.g));
      #endif
      roughness = min(pow(pow(roughness, 4.0) + scatter, 0.25), 1.0);
      #ifdef TINTED
        reflectance = texture2D(tintMap, vMapUv).rgb;
      #endif
      shine = shineOf(normal, flatNormal, dir, reflectance, roughness, surface.r);
      #ifdef STANDING_WATER
        if (standing > 0.0) {
          vec2 ring = rings(vWorld.xz) * 0.05 / (1.0 + 0.12 * distance * distance);
          // Water lies level, whatever the mesh under it does between its corners.
          vec3 level = normalize(vec3(ring.x, 1.0, ring.y));
          // Rings too far off to see still break up what it mirrors, so a lamp
          // in a distant puddle is a soft streak rather than a cut-out.
          float ruffled = mix(0.055, 0.18, smoothstep(1.5, 8.0, distance));
          shine = mix(shine, shineOf(level, vec3(0.0, 1.0, 0.0), dir, reflectance, ruffled, surface.r), standing);
        }
      #endif
    #else
      vec3 reflected;
      #ifdef GROUND_MIRROR
        if (normal.y > 0.9) {
          #ifdef GROUND_BUMPS
            vec3 bump = bumped(normal, roughness);
            float evenness = length(bump);
            normal = bump / evenness;
            facing = clamp(-dot(normal, dir), 0.0, 1.0);
            // Bumps too small to see still scatter light, as roughness does. The
            // slack is what an image's 8 bits lose on their own.
            float scatter = max(1.0 - evenness - 0.01, 0.0) / evenness;
            roughness = min(pow(pow(roughness, 4.0) + 2.0 * scatter, 0.25), 1.0);
          #endif
          #ifdef WAVES
            vec3 wave = waves(vWorld.xz);
            normal = normalize(vec3(wave.x, 1.0, wave.y));
            facing = clamp(-dot(normal, dir), 0.02, 1.0);
            roughness = pow(pow(roughness, 4.0) + wave.z, 0.25);
          #endif
          reflected = mirrorLight(reflect(dir, normal), roughness, facing);
        } else {
          reflected = probeLight(reflect(dir, normal), roughness);
        }
      #else
        reflected = probeLight(reflect(dir, normal), roughness);
      #endif
      shine = reflected * reflectedShare(reflectance, roughness, facing);
    #endif
    // The baked light already has its film look, which eases bright light toward
    // white. This does the same for the shine, so a mirrored sign keeps its color,
    // but lets a mirrored lamp run bright enough to bloom, though less than the lamp.
    float peak = max(max(max(shine.r, shine.g), shine.b), 1e-4);
    float bright = min(peak, 6.0);
    outgoingLight += shine * bright / peak * (1.0 + bright / 12.0) / (1.0 + bright);

    // Fade toward the sky in the view's direction, so the haze is orange low
    // down and dark overhead, as the sky is. Mixed in sRGB, as panorama.py
    // mixes, so dark shapes stay dark through the haze.
    float amount = haze(distance);
    // The fit for the shine can take a little away from a rough, black surface.
    vec3 near = sRGBTransferOETF(vec4(max(outgoingLight, 0.0), 1.0)).rgb;
    vec3 far = sRGBTransferOETF(vec4(texture2D(skyMap, equirectangular(dir)).rgb, 1.0)).rgb;
    outgoingLight = sRGBTransferEOTF(vec4(mix(near, far, amount), 1.0)).rgb;
  }
  #include <opaque_fragment>
`;

function probeUniforms(probe: Probe, fog: Fog): Record<string, THREE.IUniform> {
  return {
    probeMap: { value: probe.map },
    probeFrom: { value: probe.from },
    roomMin: { value: probe.room.min },
    roomMax: { value: probe.room.max },
    fogDensity: { value: fog.density },
    fogMax: { value: fog.max },
  };
}

const PANE_VERTEX = /* glsl */ `
  ${VERTEX_HEAD}
  void main() {
    vec3 transformed = position;
    ${VERTEX_BODY}
    gl_Position = projectionMatrix * viewMatrix * vec4(vWorld, 1.0);
  }
`;

const PANE_FRAGMENT = /* glsl */ `
  #include <common>
  ${PROBE_HEAD}
  uniform float rooms;

  float hashed(vec2 p) {
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
  }

  float blotches(vec2 p) {
    vec2 cell = floor(p);
    vec2 t = fract(p);
    t = t * t * (3.0 - 2.0 * t);
    float low = mix(hashed(cell), hashed(cell + vec2(1.0, 0.0)), t.x);
    float high = mix(hashed(cell + vec2(0.0, 1.0)), hashed(cell + 1.0), t.x);
    return mix(low, high, t.y);
  }

  void main() {
    vec3 ray = vWorld - cameraPosition;
    float distance = length(ray);
    vec3 dir = ray / max(distance, 1e-4);
    vec3 normal = normalize(vFacing);
    normal = faceforward(normal, dir, normal);
    // Old glass isn't flat, so what it mirrors swims a little.
    vec2 on = vec2(vWorld.x + vWorld.z, vWorld.y);
    vec2 swim = vec2(blotches(on * 1.9), blotches(on * 1.4 + 40.0)) - 0.5;
    normal = normalize(normal + vec3(swim.x, swim.y, -swim.x) * 0.006);
    float facing = clamp(-dot(normal, dir), 0.0, 1.0);
    // Both sides of the pane reflect.
    float share = 0.08 + 0.87 * pow(1.0 - facing, 5.0);
    vec3 light = relit(probeLight(reflect(dir, normal), 0.04)) * share;
    // Rain has dragged the street's dust down it, which dims what is behind and catches the light.
    float runs = blotches(vec2(on.x * 26.0, on.y * 1.3)) * blotches(on * 5.0 + 9.0);
    float dust = smoothstep(0.25, 0.7, runs) * 0.12 + 0.03;
    light += probeLight(normal, 0.8) * dust * 0.3;
    float covered = (share + dust * (1.0 - share)) * (1.0 - haze(distance));
    light *= 1.0 - haze(distance);
    // Blending keeps one part less alpha of the room, so a negative alpha brightens it.
    gl_FragColor = vec4(light / (1.0 + max(max(light.r, light.g), light.b)), 1.0 - (1.0 - covered) * rooms);
    #include <colorspace_fragment>
  }
`;

/** Fine noise that tiles, for `CloseUp.grain`: a tilt in red and green, and a tone in blue, each even around a half. */
export function grainTexture(): THREE.DataTexture {
  const size = 256;
  const heights = new Float32Array(size * size);
  // Specks of a few sizes, the smallest a texel wide. Each layer's grid wraps, so the texture tiles.
  for (const [cells, share] of [
    [16, 0.2],
    [32, 0.25],
    [64, 0.3],
    [128, 0.35],
    [256, 0.3],
  ] as const) {
    let state = cells * 7919;
    const spots = Float32Array.from({ length: cells * cells }, () => {
      state = (state * 1_664_525 + 1_013_904_223) % 4_294_967_296;
      return state / 4_294_967_296 - 0.5;
    });
    const spot = (x: number, y: number): number => spots[(y % cells) * cells + (x % cells)] ?? 0;
    for (let y = 0; y < size; y++) {
      const down = (y * cells) / size;
      const row = Math.floor(down);
      for (let x = 0; x < size; x++) {
        const along = (x * cells) / size;
        const column = Math.floor(along);
        const top = THREE.MathUtils.lerp(spot(column, row), spot(column + 1, row), along - column);
        const bottom = THREE.MathUtils.lerp(spot(column, row + 1), spot(column + 1, row + 1), along - column);
        heights[y * size + x] = (heights[y * size + x] ?? 0) + THREE.MathUtils.lerp(top, bottom, down - row) * share;
      }
    }
  }
  const at = (x: number, y: number): number => heights[((y + size) % size) * size + ((x + size) % size)] ?? 0;
  const pixels = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const tilt = [at(x - 1, y) - at(x + 1, y), at(x, y - 1) - at(x, y + 1), at(x, y)];
      pixels.set(
        [...tilt.map((value) => 127.5 + 255 * THREE.MathUtils.clamp(value, -0.5, 0.5)), 255],
        (y * size + x) * 4,
      );
    }
  }
  const texture = new THREE.DataTexture(pixels, size, size);
  texture.wrapS = THREE.RepeatWrapping;
  texture.wrapT = THREE.RepeatWrapping;
  texture.magFilter = THREE.LinearFilter;
  texture.minFilter = THREE.LinearMipmapLinearFilter;
  texture.generateMipmaps = true;
  texture.anisotropy = 4;
  texture.needsUpdate = true;
  return texture;
}

/**
 * Window glass, over the baked room behind it: what the pane mirrors, and the
 * dust that rain left on it. `ground` is the mirror that shows lit rooms brighter.
 */
export function windowGlass(probe: Probe, fog: Fog, ground: GroundMirror | null): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    vertexShader: PANE_VERTEX,
    fragmentShader: PANE_FRAGMENT,
    uniforms: { ...probeUniforms(probe, fog), rooms: ground?.rooms ?? { value: 1 } },
    transparent: true,
    premultipliedAlpha: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    toneMapped: false,
  });
}

/**
 * The material for a mesh the pipeline baked, from the one GLTFLoader gives it:
 * the light as it was baked, live reflections, then haze. `ground` surfaces show
 * the mirror wherever they face up, rippled by their bumps if the atlas has
 * them; without a mirror they reflect the probe. `close` is for atlases baked
 * to be seen from close by, and `waves` is the clock that moves open water.
 */
export function bakedSurface(
  baked: THREE.MeshStandardMaterial,
  {
    sky,
    fog,
    probe,
    ground,
    close = null,
    waves = null,
  }: {
    sky: THREE.Texture;
    fog: Fog;
    probe: Probe;
    ground: GroundMirror | null;
    close?: CloseUp | null;
    waves?: THREE.IUniform<number> | null;
  },
): THREE.MeshBasicMaterial {
  const material = new THREE.MeshBasicMaterial({ map: baked.map, side: THREE.DoubleSide, toneMapped: false });
  if (material.map !== null) {
    // Streets are seen at a slant, where plain mipmaps blur them away.
    material.map.anisotropy = 8;
  }
  // Metals reflect in their own color, which the pipeline keeps as glTF's specular color.
  const tint = baked instanceof THREE.MeshPhysicalMaterial ? baked.specularColorMap : null;
  const defines: Record<string, string | number> = {};
  if (ground !== null) {
    defines['GROUND_MIRROR'] = '';
    if (baked.normalMap !== null) {
      defines['GROUND_BUMPS'] = '';
    }
    if (waves !== null) {
      defines['WAVES'] = '';
    }
  }
  if (close !== null) {
    defines['CLOSE_UP'] = close.lamps.length;
    if (close.grain !== null) {
      defines['GRAIN'] = '';
    }
    if (close.water) {
      defines['STANDING_WATER'] = '';
    }
    if (tint !== null) {
      defines['TINTED'] = '';
    }
    for (const map of [baked.normalMap, baked.roughnessMap, tint]) {
      if (map !== null) {
        map.anisotropy = 8;
      }
    }
  }
  material.defines = defines;
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, {
      surfaceMap: { value: baked.roughnessMap },
      bumpMap: { value: baked.normalMap },
      skyMap: { value: sky },
      ...probeUniforms(probe, fog),
      mirrorMap: { value: ground?.texture ?? null },
      mirrorMatrix: ground?.matrix ?? { value: new THREE.Matrix4() },
      mirrorSpan: ground?.span ?? { value: 1 },
      mirrorDepth: { value: ground?.depth ?? null },
      mirrorPast: ground?.past ?? { value: 0 },
      lampAt: { value: close?.lamps.map((lamp) => lamp.at) },
      lampColor: { value: close?.lamps.map((lamp) => lamp.color) },
      lampSize: { value: close?.lamps.map((lamp) => lamp.size) },
      lampAim: { value: close?.lamps.map((lamp) => lamp.aim) },
      time: close?.time ?? waves ?? { value: 0 },
      tintMap: { value: tint },
      grainMap: { value: close?.grain ?? null },
    });
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', `#include <common>\n${VERTEX_HEAD}`)
      .replace('#include <project_vertex>', `#include <project_vertex>\n${VERTEX_BODY}`);
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <map_pars_fragment>', `#include <map_pars_fragment>\n${FRAGMENT_HEAD}`)
      .replace('#include <opaque_fragment>', FRAGMENT_BODY);
  };
  return material;
}
