import * as THREE from 'three';
import type { GLTFLoaderPlugin, GLTFParser } from 'three/addons/loaders/GLTFLoader.js';

// Packs a model's images into ASTC, which a phone's GPU reads as it is, at a
// quarter of the memory. The files stay WebP, which downloads smaller than any
// format a GPU reads. Images are unpacked and packed one at a time, so only one
// at its full size is ever in memory.

const EXTENSION = 'WEBGL_compressed_texture_astc';
/** How many texels wide and tall a block is. Each block takes 16 bytes. */
const BLOCK = 4;
/** The first byte of every block that the shader writes. */
const BLOCK_START = 0x53;

const VERTEX = /* glsl */ `
  in vec3 position;
  void main() {
    gl_Position = vec4(position, 1.0);
  }
`;

/**
 * Writes one block for each pixel: two colors, 8 bits a channel, and for each
 * texel 3 bits that say where between them it lies.
 */
const FRAGMENT = /* glsl */ `
  precision highp float;
  precision highp int;
  uniform highp sampler2D image;
  uniform int level;
  uniform bool encoded;
  out uvec4 block;

  vec3 texels[16];
  float places[16];

  // Where each texel lies between two colors, in sevenths, and how far off that leaves them all.
  float place(vec3 from, vec3 to, out float found[16]) {
    vec3 along = to - from;
    float size = max(dot(along, along), 1e-6);
    float off = 0.0;
    for (int i = 0; i < 16; i++) {
      found[i] = floor(clamp(dot(texels[i] - from, along) / size, 0.0, 1.0) * 7.0 + 0.5);
      vec3 miss = from + along * found[i] / 7.0 - texels[i];
      off += dot(miss, miss);
    }
    return off;
  }

  vec3 whole(vec3 color) {
    return floor(clamp(color, 0.0, 255.0) + 0.5);
  }

  void main() {
    ivec2 last = textureSize(image, level) - 1;
    ivec2 corner = ivec2(gl_FragCoord.xy) * ${BLOCK};
    vec3 middle = vec3(0.0);
    for (int i = 0; i < 16; i++) {
      vec3 color = texelFetch(image, min(corner + ivec2(i % ${BLOCK}, i / ${BLOCK}), last), level).rgb;
      if (encoded) {
        color = mix(1.055 * pow(color, vec3(1.0 / 2.4)) - 0.055, color * 12.92, vec3(lessThanEqual(color, vec3(0.0031308))));
      }
      texels[i] = color * 255.0;
      middle += texels[i] / 16.0;
    }

    // The line through the block's colors along which they differ most.
    mat3 spread = mat3(0.0);
    for (int i = 0; i < 16; i++) {
      vec3 away = texels[i] - middle;
      spread += outerProduct(away, away);
    }
    vec3 line = spread[0][0] > spread[1][1] ? spread[0] : spread[1];
    line = spread[2][2] > max(spread[0][0], spread[1][1]) ? spread[2] : line;
    for (int i = 0; i < 6; i++) {
      line = spread * (line / max(max(abs(line.x), abs(line.y)), max(abs(line.z), 1e-6)));
    }
    line /= max(length(line), 1e-6);
    float low = 0.0;
    float high = 0.0;
    for (int i = 0; i < 16; i++) {
      float at = dot(texels[i] - middle, line);
      low = min(low, at);
      high = max(high, at);
    }
    vec3 from = whole(middle + line * low);
    vec3 to = whole(middle + line * high);
    float off = place(from, to, places);

    // The two colors that suit those places best, by least squares.
    float aa = 0.0;
    float ab = 0.0;
    float bb = 0.0;
    vec3 a = vec3(0.0);
    vec3 b = vec3(0.0);
    for (int i = 0; i < 16; i++) {
      float t = places[i] / 7.0;
      aa += (1.0 - t) * (1.0 - t);
      ab += (1.0 - t) * t;
      bb += t * t;
      a += (1.0 - t) * texels[i];
      b += t * texels[i];
    }
    float scale = aa * bb - ab * ab;
    if (scale > 1e-3) {
      vec3 newFrom = whole((a * bb - b * ab) / scale);
      vec3 newTo = whole((b * aa - a * ab) / scale);
      float found[16];
      if (place(newFrom, newTo, found) < off) {
        from = newFrom;
        to = newTo;
        places = found;
      }
    }

    uvec3 first = uvec3(from);
    uvec3 second = uvec3(to);
    // A brighter first color would mean another way to store the two.
    bool swapped = first.r + first.g + first.b > second.r + second.g + second.b;
    if (swapped) {
      uvec3 kept = first;
      first = second;
      second = kept;
    }
    // From the lowest bit: 11 for a grid of 4 by 4 places of 3 bits, 2 for one
    // pair of colors, 4 for plain RGB, then the colors. The places run down
    // from the highest bit, each with its bits reversed.
    uvec4 bits = uvec4(
      0x10000u | ${BLOCK_START}u | first.r << 17 | second.r << 25,
      second.r >> 7 | first.g << 1 | second.g << 9 | first.b << 17 | second.b << 25,
      second.b >> 7,
      0u
    );
    for (int i = 0; i < 16; i++) {
      uint at = uint(places[i]);
      at = swapped ? 7u - at : at;
      for (int bit = 0; bit < 3; bit++) {
        int spot = 127 - i * 3 - bit;
        bits[spot / 32] |= (at >> bit & 1u) << (spot % 32);
      }
    }
    block = bits;
  }
`;

/** What a glTF file says of its textures, as far as the packer reads it. */
interface TextureIndex {
  textures?: readonly { extensions?: Record<string, { source: number }> }[];
  images?: readonly { name?: string; bufferView: number; mimeType: string }[];
  materials?: readonly {
    pbrMetallicRoughness?: { baseColorTexture?: { index: number } };
    extensions?: Record<string, { specularColorTexture?: { index: number } }>;
  }[];
}

/** The loader keeps one plugin for each name, so this takes the place of its own WebP reader. */
const NAME = 'EXT_texture_webp';

/**
 * Packs a model's WebP images as GLTFLoader reads them, where the GPU can take
 * them. An image that fails to load rejects the whole model, where the loader
 * on its own would leave a surface blank. It reads base and specular colors as
 * colors and every other image as plain numbers, which is all a baked model
 * has, and repeats every image.
 */
export class PackedTextures {
  private readonly renderer: THREE.WebGLRenderer;
  private readonly material = new THREE.RawShaderMaterial({
    glslVersion: THREE.GLSL3,
    vertexShader: VERTEX,
    fragmentShader: FRAGMENT,
    uniforms: { image: { value: null }, level: { value: 0 }, encoded: { value: false } },
    blending: THREE.NoBlending,
    depthTest: false,
    depthWrite: false,
  });
  private readonly sheet = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), this.material);
  private readonly camera = new THREE.Camera();
  /** The image in progress, which the next one waits for. */
  private last: Promise<unknown> = Promise.resolve();
  private readonly made: THREE.Texture[] = [];
  private stopped = false;

  constructor(renderer: THREE.WebGLRenderer) {
    this.renderer = renderer;
    this.sheet.frustumCulled = false;
  }

  static suits(renderer: THREE.WebGLRenderer): boolean {
    return renderer.extensions.has(EXTENSION);
  }

  /** The plugin for one model's loader. */
  reader(parser: GLTFParser): GLTFLoaderPlugin {
    return {
      name: NAME,
      loadTexture: (index) => this.load(parser, index),
      afterRoot: () => {
        this.freeTools();
        return null;
      },
    };
  }

  /** Stops the packing and frees the images packed so far, for a model that won't be shown. */
  dispose(): void {
    this.stopped = true;
    this.freeTools();
    for (const texture of this.made) {
      texture.dispose();
    }
  }

  private load(parser: GLTFParser, index: number): Promise<THREE.Texture> | null {
    // eslint-disable-next-line @typescript-eslint/no-unsafe-assignment -- three.js types a file's JSON as any, and the loader has checked it by now
    const json: TextureIndex = parser.json;
    const image = json.images?.[json.textures?.[index]?.extensions?.[NAME]?.source ?? -1];
    if (image === undefined) {
      return null;
    }
    const colored = json.materials?.some(
      ({ pbrMetallicRoughness, extensions }) =>
        pbrMetallicRoughness?.baseColorTexture?.index === index ||
        extensions?.['KHR_materials_specular']?.specularColorTexture?.index === index,
    );
    const loaded = this.last.then(async () => {
      const bytes = await parser.loadBufferView(image.bufferView);
      this.checkStopped();
      const bitmap = await createImageBitmap(new Blob([bytes], { type: image.mimeType }), {
        colorSpaceConversion: 'none',
        premultiplyAlpha: 'none',
      });
      try {
        this.checkStopped();
        const texture = this.pack(bitmap, colored === true ? THREE.SRGBColorSpace : THREE.NoColorSpace);
        texture.name = image.name ?? '';
        this.made.push(texture);
        return texture;
      } finally {
        bitmap.close();
      }
    });
    this.last = loaded;
    return loaded;
  }

  private checkStopped(): void {
    if (this.stopped) {
      throw new Error('The packing was stopped.');
    }
  }

  private freeTools(): void {
    this.sheet.geometry.dispose();
    this.material.dispose();
  }

  /** Packs an image and every smaller copy of it. */
  private pack(bitmap: ImageBitmap, colorSpace: THREE.ColorSpace): THREE.CompressedTexture {
    const { renderer, material } = this;
    const { width, height } = bitmap;
    const gl = renderer.getContext();
    if (!(gl instanceof WebGL2RenderingContext)) {
      throw new TypeError('Packing needs WebGL 2.');
    }
    const image = new THREE.Texture(bitmap);
    image.flipY = false;
    image.colorSpace = colorSpace;
    image.needsUpdate = true;
    const across = Math.ceil(width / BLOCK);
    const down = Math.ceil(height / BLOCK);
    const target = new THREE.WebGLRenderTarget(across, down, {
      format: THREE.RGBAIntegerFormat,
      type: THREE.UnsignedIntType,
      internalFormat: 'RGBA32UI',
      minFilter: THREE.NearestFilter,
      magFilter: THREE.NearestFilter,
      depthBuffer: false,
    });
    material.uniforms['image'] = { value: image };
    material.uniforms['encoded'] = { value: colorSpace === THREE.SRGBColorSpace };
    const levels: { data: Uint8Array<ArrayBuffer>; width: number; height: number }[] = [];
    const count = Math.floor(Math.log2(Math.max(width, height))) + 1;
    for (let level = 0; level < count; level++) {
      const size = { width: Math.max(1, width >> level), height: Math.max(1, height >> level) };
      const blocks = [Math.ceil(size.width / BLOCK), Math.ceil(size.height / BLOCK)] as const;
      const data = new Uint32Array(blocks[0] * blocks[1] * 4);
      material.uniforms['level'] = { value: level };
      target.viewport.set(0, 0, ...blocks);
      renderer.setRenderTarget(target);
      renderer.render(this.sheet, this.camera);
      gl.readPixels(0, 0, ...blocks, gl.RGBA_INTEGER, gl.UNSIGNED_INT, data);
      levels.push({ data: new Uint8Array(data.buffer), ...size });
    }
    renderer.setRenderTarget(null);
    target.dispose();
    image.dispose();
    // A dropped context, or a browser that guards what pages read, leaves this empty.
    if (levels[0]?.data[0] !== BLOCK_START) {
      throw new Error('The GPU gave no packed image back.');
    }
    const packed = new THREE.CompressedTexture(levels, width, height, THREE.RGBA_ASTC_4x4_Format);
    packed.colorSpace = colorSpace;
    packed.wrapS = THREE.RepeatWrapping;
    packed.wrapT = THREE.RepeatWrapping;
    packed.magFilter = THREE.LinearFilter;
    packed.minFilter = THREE.LinearMipmapLinearFilter;
    // The GPU takes this with the upload, so it can't wait for the material that wants it.
    packed.anisotropy = 8;
    packed.needsUpdate = true;
    renderer.initTexture(packed);
    // The GPU has its own copy now.
    packed.mipmaps = [];
    return packed;
  }
}
