import * as THREE from 'three';

import type { Lamp } from '../baked-surface';

// The machine's glass globe and the gumballs piled in it. They are drawn live:
// the glass because all it shows is reflection, and the gumballs because their
// colors follow the menu.

/** The most pages the gumballs can stand for. */
const COLORS = 8;

const GLASS_VERTEX = /* glsl */ `
  varying vec3 vWorld;
  varying vec3 vNormal;
  varying vec3 vLocal;
  void main() {
    vec4 world = modelMatrix * vec4(position, 1.0);
    vWorld = world.xyz;
    vNormal = normalize(mat3(modelMatrix) * normal);
    vLocal = vNormal;
    gl_Position = projectionMatrix * viewMatrix * world;
  }
`;

const GLASS_FRAGMENT = /* glsl */ `
  #include <common>
  uniform sampler2D surroundings;
  uniform vec3 lampAt[LAMPS];
  uniform vec3 lampColor[LAMPS];
  uniform float lampSize[LAMPS];
  uniform float time;
  uniform float inside;
  varying vec3 vWorld;
  varying vec3 vNormal;
  varying vec3 vLocal;

  float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
  float noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), u.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x), u.y);
  }

  vec3 look(vec3 dir, float blur) {
    vec2 at = vec2(atan(dir.z, dir.x) * RECIPROCAL_PI2 + 0.5, asin(clamp(dir.y, -1.0, 1.0)) * RECIPROCAL_PI + 0.5);
    vec3 shown = textureLod(surroundings, at, blur).rgb;
    return shown / (1.06 - 0.94 * max(max(shown.r, shown.g), shown.b));
  }

  // Raindrops on the glass: a height for each spot, from beads that sit in a
  // grid of cells. "at" runs around the globe and down it, in meters.
  float beads(vec2 at, float cell, float share) {
    vec2 id = floor(at / cell);
    vec2 part = fract(at / cell) - 0.5;
    float pick = hash(id);
    vec2 spot = (vec2(hash(id + 5.2), hash(id + 9.7)) - 0.5) * 0.5;
    // Many small beads and a few fat ones.
    float size = mix(0.07, 0.27, pow(hash(id + 2.4), 2.2));
    float lean = 0.7 + 0.35 * hash(id + 6.1);
    vec2 off = part - spot;
    off.y *= lean;
    off += (vec2(noise(at / cell * 5.0), noise(at / cell * 5.0 + 8.0)) - 0.5) * size * 0.35;
    float d = length(off) / size;
    // A low cap that meets the glass at an angle, as water does, not a half ball.
    return pick < share ? max(1.0 - d * d, 0.0) * size * cell * 0.5 : 0.0;
  }

  // Trails that drops have left as they ran, each with a drop at its end.
  float trails(vec2 at) {
    float lane = 0.085;
    float id = floor(at.x / lane);
    float wander = (noise(vec2(id * 3.1, at.y * 9.0)) - 0.5) * 0.03;
    float across = (fract(at.x / lane) - 0.5) * lane + wander;
    float pace = 0.02 + 0.03 * hash(vec2(id, 4.0));
    float head = fract(hash(vec2(id, 1.0)) + time * pace) * 1.3 - 0.1;
    float behind = head - at.y;
    float width = 0.0042;
    float body = max(1.0 - (across * across + behind * behind * 0.5) / 4e-5, 0.0) * 0.003;
    float tail = step(0.0, behind) * exp(-behind * 5.0) * max(1.0 - abs(across) / width, 0.0) * 0.0012;
    float broken = smoothstep(0.35, 0.6, noise(vec2(id * 7.7, at.y * 70.0)));
    return hash(vec2(id, 8.0)) < 0.45 ? max(body, tail * broken) : 0.0;
  }

  float rain(vec3 n) {
    vec2 at = vec2(atan(n.z, n.x) * 0.55 * max(sin(acos(clamp(n.y, -1.0, 1.0))), 0.35), acos(clamp(n.y, -1.0, 1.0)) * 0.55);
    float thick = smoothstep(-0.75, 0.6, n.y);
    return max(max(beads(at, 0.034, 0.4 * thick), beads(at + 3.7, 0.0145, 0.5 * thick)), trails(at));
  }

  void main() {
    vec3 dir = normalize(vWorld - cameraPosition);
    vec3 normal = normalize(vNormal) * (inside > 0.5 ? -1.0 : 1.0);
    float drop = 0.0;
    vec3 leaned = normal;
    if (inside < 0.5) {
      vec3 n = normalize(vLocal);
      drop = rain(n);
      vec3 east = normalize(cross(vec3(0.0, 1.0, 0.0), n) + vec3(1e-4));
      vec3 north = cross(n, east);
      float e = 0.0011;
      float dx = (rain(normalize(n + east * e / 0.55)) - drop) / e;
      float dy = (rain(normalize(n + north * e / 0.55)) - drop) / e;
      leaned = normalize(normal - (east * dx + north * dy) * 0.9);
    }
    float facing = clamp(-dot(dir, leaned), 0.0, 1.0);
    float edge = clamp(-dot(dir, normal), 0.0, 1.0);
    float share = 0.04 + 0.96 * pow(1.0 - facing, 5.0);
    vec3 light = look(reflect(dir, leaned), 0.0) * share;
    for (int i = 0; i < LAMPS; i++) {
      vec3 to = lampAt[i] - vWorld;
      float reach = length(to);
      to /= reach;
      float wide = 0.0016 + lampSize[i] * 0.02;
      float peak = max(dot(leaned, normalize(to - dir)), 0.0);
      float bell = peak * peak * (wide * wide - 1.0) + 1.0;
      light += lampColor[i] * share * min(0.02 / (bell * bell) * wide, 14.0) * step(0.0, dot(normal, to)) / (reach * reach);
    }
    float cover = share;
    if (inside < 0.5) {
      // A drop is a small lens: it shows what is behind it, upside down.
      float wet = smoothstep(0.0, 0.0005, drop);
      vec3 through = look(normalize(refract(dir, leaned, 0.75) * vec3(-1.0, -1.0, -1.0) + dir * 0.6), 2.0);
      light += through * wet * 0.3 * facing;
      cover = max(cover, wet * 0.24);
      // Grime: a haze low on the glass and wiped smears across it, lit by the street.
      vec2 at = vec2(atan(vLocal.z, vLocal.x), vLocal.y);
      float smear = noise(at * vec2(5.0, 9.0)) * noise(at * vec2(31.0, 6.0) + 4.0);
      float haze = (0.35 + 0.65 * (1.0 - smoothstep(-0.85, 0.1, vLocal.y))) * (0.25 + 1.6 * smear) * (1.0 - wet);
      light += vec3(0.62, 0.43, 0.27) * haze * 0.05;
      cover = max(cover, haze * 0.12);
    }
    // Seen along its wall the glass is thick, and green-gray.
    float wall = 1.0 - smoothstep(0.0, 0.42, edge);
    cover = max(cover, wall * 0.55);
    light += vec3(0.02, 0.026, 0.02) * wall;
    gl_FragColor = vec4(light / (1.0 + max(max(light.r, light.g), light.b) * 0.6), clamp(cover, 0.0, 1.0));
    #include <colorspace_fragment>
  }
`;

/** Two shells of the globe's glass: the far wall, drawn before the gumballs' near side, and the near one. */
export function glassShells(
  geometry: THREE.BufferGeometry,
  surroundings: THREE.Texture,
  lamps: readonly Lamp[],
  time: THREE.IUniform<number>,
): THREE.Group {
  const shells = new THREE.Group();
  for (const inside of [true, false]) {
    const shell = new THREE.Mesh(
      geometry,
      new THREE.ShaderMaterial({
        vertexShader: GLASS_VERTEX,
        fragmentShader: GLASS_FRAGMENT,
        defines: { LAMPS: lamps.length },
        uniforms: {
          surroundings: { value: surroundings },
          lampAt: { value: lamps.map((lamp) => lamp.at) },
          lampColor: { value: lamps.map((lamp) => lamp.color) },
          lampSize: { value: lamps.map((lamp) => lamp.size) },
          time,
          inside: { value: inside ? 1 : 0 },
        },
        transparent: true,
        depthWrite: false,
        side: inside ? THREE.BackSide : THREE.FrontSide,
        // The light the glass adds is already weighed by how much it reflects.
        blending: THREE.CustomBlending,
        blendSrc: THREE.OneFactor,
        blendDst: THREE.OneMinusSrcAlphaFactor,
        toneMapped: false,
      }),
    );
    shell.renderOrder = inside ? 1 : 2;
    shells.add(shell);
  }
  return shells;
}

/** How much of the sky above a point each neighbor hides: Quilez's sphere occlusion. */
function shade(point: THREE.Vector3, normal: THREE.Vector3, others: readonly THREE.Vector3[], radius: number): number {
  let open = 1;
  const to = new THREE.Vector3();
  for (const other of others) {
    to.subVectors(other, point);
    const away = Math.max(to.length(), radius);
    const lean = Math.max(to.dot(normal) / away, 0);
    open *= 1 - (lean * radius * radius) / (away * away);
  }
  return open;
}

/** A pile of gumballs in one mesh, so that each can be shaded by its neighbors. */
export class Gumballs {
  readonly mesh: THREE.Mesh<THREE.BufferGeometry, THREE.MeshPhysicalMaterial>;
  private readonly tints: readonly THREE.Color[] = Array.from({ length: COLORS }, () => new THREE.Color());

  /** `centers` holds x, y, z for each ball; the balls take turns among `colors` colors. */
  constructor(centers: readonly number[], radius: number, colors: number) {
    const balls = Array.from({ length: centers.length / 3 }, (_, i) => new THREE.Vector3().fromArray(centers, i * 3));
    const top = Math.max(...balls.map((ball) => ball.y));
    const ball = new THREE.SphereGeometry(radius, 22, 15);
    const spots = ball.getAttribute('position');
    const normals = ball.getAttribute('normal');
    const index = [...(ball.getIndex()?.array ?? [])];
    const count = spots.count * balls.length;
    const position = new Float32Array(count * 3);
    const normal = new Float32Array(count * 3);
    const look = new Float32Array(count * 2);
    const indices = new Uint32Array(index.length * balls.length);
    const point = new THREE.Vector3();
    const out = new THREE.Vector3();
    const turn = new THREE.Quaternion();
    for (const [i, center] of balls.entries()) {
      const near = balls.filter((other) => other !== center && other.distanceTo(center) < radius * 4.2);
      // Turned at random, so the spheres' poles don't line up.
      turn.setFromEuler(new THREE.Euler(i * 1.3, i * 2.1, i * 0.7));
      // Deeper in the pile less light arrives at all.
      const deep = 0.45 + 0.55 * Math.exp((center.y - top) * 2.2);
      const edge = Math.min(Math.hypot(center.x, center.z) / 0.42, 1) ** 2;
      const reached = deep + (1 - deep) * 0.6 * edge;
      for (let v = 0; v < spots.count; v++) {
        out.fromBufferAttribute(normals, v).applyQuaternion(turn);
        point.copy(out).multiplyScalar(radius).add(center);
        const at = i * spots.count + v;
        point.toArray(position, at * 3);
        out.toArray(normal, at * 3);
        look.set([i % colors, shade(point, out, near, radius) * reached], at * 2);
      }
      indices.set(
        index.map((v) => v + i * spots.count),
        i * index.length,
      );
    }
    ball.dispose();
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.BufferAttribute(position, 3));
    geometry.setAttribute('normal', new THREE.BufferAttribute(normal, 3));
    geometry.setAttribute('look', new THREE.BufferAttribute(look, 2));
    geometry.setIndex(new THREE.BufferAttribute(indices, 1));
    // Candy shell: soft color under a clear, slightly uneven glaze.
    const material = new THREE.MeshPhysicalMaterial({ roughness: 0.55, clearcoat: 0.8, clearcoatRoughness: 0.16 });
    material.onBeforeCompile = (shader) => {
      shader.uniforms['tints'] = { value: this.tints };
      shader.vertexShader = shader.vertexShader
        .replace(
          '#include <common>',
          `#include <common>\nattribute vec2 look;\nuniform vec3 tints[${COLORS}];\nvarying vec3 vTint;\nvarying float vOpen;`,
        )
        .replace(
          '#include <begin_vertex>',
          '#include <begin_vertex>\nvTint = tints[int(look.x + 0.5)];\nvOpen = look.y;',
        );
      shader.fragmentShader = shader.fragmentShader
        .replace('#include <common>', '#include <common>\nvarying vec3 vTint;\nvarying float vOpen;')
        .replace('#include <color_fragment>', 'diffuseColor.rgb *= vTint;')
        .replace(
          '#include <aomap_fragment>',
          `// Light that has bounced off a neighbor carries its color, so shade warms rather than grays.
          vec3 shaded = pow(vec3(max(vOpen, 0.0)), 1.0 - 0.45 * vTint);
          reflectedLight.indirectDiffuse *= shaded;
          reflectedLight.directDiffuse *= mix(shaded, vec3(1.0), 0.15);
          reflectedLight.indirectSpecular *= vOpen;
          reflectedLight.directSpecular *= vOpen;
          clearcoatSpecularIndirect *= vOpen * vOpen;
          clearcoatSpecularDirect *= vOpen;`,
        );
    };
    this.mesh = new THREE.Mesh(geometry, material);
  }

  /** Sets the color of the balls that stand for the page at `index`. */
  tint(index: number, color: THREE.Color): void {
    this.tints[index]?.copy(color);
  }
}
