// Writes the files a site serves for a scene: bun art/pipeline/web.mjs <scene>
// scene.glb becomes low.glb.gz, medium.glb.gz, and high.glb.gz in
// public/scenes/<scene>/: the baked atlases go on their materials as WebP, capped
// at each preset's size, and the geometry is meshopt-compressed, which leaves
// plenty for gzip to take out. The panoramas become WebP too.
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { argv, stdout } from 'node:process';
import { fileURLToPath, URL } from 'node:url';
import { gzipSync } from 'node:zlib';

import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS, KHRMaterialsSpecular } from '@gltf-transform/extensions';
import { dedup, meshopt, prune, textureCompress, weld } from '@gltf-transform/functions';
import { MeshoptDecoder, MeshoptEncoder } from 'meshoptimizer';
import sharp from 'sharp';

const PRESETS = [
  { name: 'high', size: 4096, quality: 92 },
  { name: 'medium', size: 2048, quality: 80 },
  { name: 'low', size: 1024, quality: 72 },
];
const BAKED = 'Baked_';
/** The textures that shape reflections, by where glTF puts them. */
const SHINE = /^(?:metallicRoughness|normal|specularColor)Texture$/u;

const [scene = ''] = argv.slice(2);
const root = fileURLToPath(new URL('../..', import.meta.url));
const from = `${root}/artifacts/art/${scene}`;
const to = `${root}/public/scenes/${scene}`;
const config = JSON.parse(await readFile(`${root}/art/${scene}/scene.json`, 'utf8'));
/** The names of those textures for the atlases that keep them at full size. */
const finest = `(?:${config.finest.join('|')})_`;
await mkdir(to, { recursive: true });

function report(file, bytes) {
  stdout.write(`${file} ${Math.round(bytes / 1024)} KB\n`);
}

await Promise.all([MeshoptEncoder.ready, MeshoptDecoder.ready]);
const io = new NodeIO()
  .registerExtensions(ALL_EXTENSIONS)
  .registerDependencies({ 'meshopt.encoder': MeshoptEncoder, 'meshopt.decoder': MeshoptDecoder });

async function readTextured() {
  const doc = await io.read(`${from}/scene.glb`);
  const specular = doc.createExtension(KHRMaterialsSpecular);
  for (const material of doc.getRoot().listMaterials()) {
    const name = material.getName();
    if (!name.startsWith(BAKED)) {
      continue;
    }
    const atlas = name.slice(BAKED.length);
    const texture = async (suffix) =>
      doc
        .createTexture(`${atlas}${suffix}`)
        .setMimeType('image/png')
        .setImage(await readFile(`${from}/bake/${atlas}${suffix}.png`));
    // glTF reads roughness from the second texture's green and metalness from its
    // blue; develop.py keeps the square root of reflectance there instead.
    material
      .setBaseColorFactor([1, 1, 1, 1])
      .setBaseColorTexture(await texture(''))
      .setMetallicRoughnessTexture(await texture('_surface'));
    if (config.bumps.includes(atlas)) {
      material.setNormalTexture(await texture('_normal'));
    }
    if (config.metals.includes(atlas)) {
      material.setExtension(
        'KHR_materials_specular',
        specular.createSpecular().setSpecularColorTexture(await texture('_tint')),
      );
    }
  }
  return doc;
}

/** Drops the attributes the web scene doesn't read: only baked meshes have textures, and unlit ones need no normals. */
function dropUnread(doc) {
  for (const node of doc.getRoot().listNodes()) {
    const unlit = config.unlit.some((prefix) => node.getName().startsWith(prefix));
    for (const primitive of node.getMesh()?.listPrimitives() ?? []) {
      if (unlit) {
        primitive.setAttribute('NORMAL', null);
      }
      if (!primitive.getMaterial()?.getName().startsWith(BAKED)) {
        primitive.setAttribute('TEXCOORD_0', null);
      }
    }
  }
}

for (const { name, size, quality } of PRESETS) {
  const doc = await readTextured();
  dropUnread(doc);
  const compress = { encoder: sharp, targetFormat: 'webp', resize: [size, size] };
  await doc.transform(
    dedup(),
    weld(),
    textureCompress({ ...compress, quality, slots: /^baseColorTexture$/u }),
    // Only the light needs every pixel, except where a view lingers; half of them hold what shapes a reflection.
    textureCompress({ ...compress, quality, pattern: new RegExp(`^${finest}`, 'u'), slots: SHINE }),
    textureCompress({
      ...compress,
      quality,
      pattern: new RegExp(`^(?!${finest})`, 'u'),
      slots: SHINE,
      resize: [size / 2, size / 2],
    }),
    meshopt({ encoder: MeshoptEncoder, level: 'medium' }),
    prune(),
  );
  const data = gzipSync(await io.writeBinary(doc), { level: 9 });
  await writeFile(`${to}/${name}.glb.gz`, data);
  report(`${name}.glb.gz`, data.byteLength);
}

const panoramas = Object.keys(config.environments).map((name) => [name, name, 1024, 80]);
if ('backdrop' in config) {
  panoramas.push(['backdrop', 'backdrop-4k', 4096, 86], ['backdrop', 'backdrop-2k', 2048, 82], ['sky', 'sky', 512, 90]);
}
for (const [input, output, width, quality] of panoramas) {
  const { size } = await sharp(`${from}/panoramas/${input}.png`)
    .resize({ width, withoutEnlargement: true })
    .webp({ quality })
    .toFile(`${to}/${output}.webp`);
  report(`${output}.webp`, size);
}
