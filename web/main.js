/* world-sim 3D world.
 *
 * Every visible asset is backed by a catalog entry in data/*.json
 * (fetched live; values are PDG/IUPAC/NASA/USDA with sources - see
 * docs/RESEARCH.md). Physics mirrored from worldsim/scene.py:
 * elephant gait at catalogued speed, ballistic falls under g, impact
 * mean stopping force W + KE/d_stop (d_stop = 0.35 m leg flex + 0.10 m soil);
 * electron qE/m with real constants (visualisation slowed + magnified,
 * declared in the inspector). Visual sizes for subatomic particles are
 * symbolic (a real electron is pointlike at <1e-18 m).
 */
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

const G = 9.80665;
const ELECTRON_A_AT_1000VM = 1.7588e14; // m/s^2, e*1000/m_e (worldsim physics)
let fieldOn = false;

// deterministic RNG (mulberry32) so the world layout is reproducible
function mulberry32(seed) {
  return function () {
    seed |= 0; seed = (seed + 0x6D2B79F5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const rand = mulberry32(20261209);

// ---------- terrain height: grass plateau y=2 for x<9, smooth ledge to pit y=0 for x>11
function terrainHeight(x) {
  // steep ledge face over x in [9.8, 10.2]: a cliff, not a walkable ramp
  if (x < 9.8) return 2.0;
  if (x > 10.2) return 0.0;
  const t = (x - 9.8) / 0.4;
  const s = t * t * (3 - 2 * t);
  return 2.0 * (1 - s);
}

// ---------- catalogs (the real properties behind the pixels)
const CATALOGS = Object.create(null);
const catalogNames = new Set(Array.from(document.querySelectorAll('#catSelect option'), (option) => option.value));
const serviceOnlyCatalogs = new Set(['compounds', 'materials-phases', 'species-full']);
const catalogRequests = new Map();
const availableEntries = new Map();
let staticHost = false;

async function requestCatalogAPI(endpoint, parameters) {
  if (staticHost) return null;
  const response = await fetch(`api/${endpoint}?${new URLSearchParams(parameters)}`, { headers: { Accept: 'application/json' } });
  if (response.status === 404 && !response.headers.get('content-type')?.includes('application/json')) {
    staticHost = true;
    return null;
  }
  const result = await response.json();
  if (response.status === 404 && result.code === 'catalog_not_indexed') return null;
  if (!response.ok) throw new Error(result.error || `Catalog request failed (${response.status})`);
  return result;
}

async function loadStaticCatalog(name) {
  if (!catalogNames.has(name)) throw new Error(`Unknown catalog: ${name}`);
  if (serviceOnlyCatalogs.has(name)) throw new Error('This catalog requires a World Sim service index that includes it.');
  if (!catalogRequests.has(name)) {
    const load = fetch(`data/${name}.json`).then(async (response) => {
      if (!response.ok) throw new Error(`Catalog could not load (${response.status})`);
      const snapshot = await response.json();
      CATALOGS[name] = Object.fromEntries(snapshot.entries.map((entry) => [entry.id, entry]));
      return snapshot;
    }).catch((error) => {
      catalogRequests.delete(name);
      throw error;
    });
    catalogRequests.set(name, load);
  }
  return catalogRequests.get(name);
}

async function fetchCatalog(name) {
  await loadStaticCatalog(name);
  return CATALOGS[name];
}

async function getEntry(catalog, id) {
  if (!catalogNames.has(catalog)) throw new Error(`Unknown catalog: ${catalog}`);
  const key = JSON.stringify([catalog, id]);
  if (!availableEntries.has(key)) {
    const load = requestCatalogAPI('entry', { catalog, id }).then(async (result) => {
      if (result) return result;
      const snapshot = await loadStaticCatalog(catalog);
      const entry = Object.hasOwn(CATALOGS[catalog], id) ? CATALOGS[catalog][id] : null;
      if (!entry) throw new Error(`Unknown entry: ${catalog}/${id}`);
      return { entry, meta: snapshot.meta };
    }).catch((error) => {
      availableEntries.delete(key);
      throw error;
    });
    availableEntries.set(key, load);
  }
  return availableEntries.get(key);
}

async function searchCatalog(catalog, query) {
  if (!catalogNames.has(catalog)) throw new Error(`Unknown catalog: ${catalog}`);
  const q = query.trim().toLowerCase();
  if (!q) return [];
  const result = await requestCatalogAPI('search', { catalog, q, limit: 20 });
  if (result) return result.entries;
  const { entries } = await loadStaticCatalog(catalog);
  const hits = [];
  for (const entry of entries) {
    const searchable = [
      entry.id, entry.name, entry.symbol, entry.scientific_name, entry.canonical_name,
      entry.formula, entry.molecular_formula, entry.chemical_formula_reduced,
    ].filter(Boolean).join(' ').toLowerCase();
    if (searchable.includes(q)) hits.push(entry);
    if (hits.length === 20) break;
  }
  return hits;
}

// ---------- renderer / scene / camera
const app = document.getElementById('app');
const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
app.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x9fc6e8);
scene.fog = new THREE.Fog(0x9fc6e8, 90, 220);

const camera = new THREE.PerspectiveCamera(58, window.innerWidth / window.innerHeight, 0.1, 500);
const CAM_HOME = new THREE.Vector3(-4, 7.5, 24);
const TARGET_HOME = new THREE.Vector3(2, 1.2, 0);
camera.position.copy(CAM_HOME);

const controls = new OrbitControls(camera, renderer.domElement);
controls.target.copy(TARGET_HOME);
controls.enableDamping = true;
controls.maxPolarAngle = Math.PI * 0.495;
controls.minDistance = 2;
controls.maxDistance = 160;

scene.add(new THREE.HemisphereLight(0xcfe5ff, 0x5d7a44, 0.95));
const sun = new THREE.DirectionalLight(0xfff2d8, 2.0);
sun.position.set(30, 45, 18);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
sun.shadow.camera.left = -45; sun.shadow.camera.right = 45;
sun.shadow.camera.top = 35; sun.shadow.camera.bottom = -35;
sun.shadow.camera.far = 140;
scene.add(sun);

// ---------- terrain + grass
const terrainGeo = new THREE.PlaneGeometry(150, 90, 150, 90);
terrainGeo.rotateX(-Math.PI / 2);
{
  const pos = terrainGeo.attributes.position;
  const colors = new Float32Array(pos.count * 3);
  const grass = new THREE.Color(0xdfe8d8), grass2 = new THREE.Color(0xffffff), dirt = new THREE.Color(0xa8845e);
  const c = new THREE.Color();
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i), z = pos.getZ(i);
    const y = terrainHeight(x) + 0.03 * Math.sin(x * 0.7 + z * 1.3) * Math.cos(z * 0.5 - x * 0.3);
    pos.setY(i, y);
    c.copy(grass).lerp(grass2, rand());
    if (y < 0.6) c.lerp(dirt, 0.65);
    colors[i * 3] = c.r; colors[i * 3 + 1] = c.g; colors[i * 3 + 2] = c.b;
  }
  terrainGeo.setAttribute('color', new THREE.BufferAttribute(colors, 3));
  terrainGeo.computeVertexNormals();
}
const terrainMat = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 1 });
{ // CC0 Poly Haven grass_ground PBR (1k) tiled over the heightfield
  const tl = new THREE.TextureLoader();
  tl.load('assets/textures/grass_ground/grass_ground_diff_1k.jpg', (tex) => {
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
    tex.repeat.set(36, 22);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = 4;
    terrainMat.map = tex; terrainMat.needsUpdate = true;
  });
  tl.load('assets/textures/grass_ground/grass_ground_nor_gl_1k.jpg', (tex) => {
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
    tex.repeat.set(36, 22);
    terrainMat.normalMap = tex; terrainMat.normalScale.set(0.7, 0.7); terrainMat.needsUpdate = true;
  });
}
const terrainMesh = new THREE.Mesh(terrainGeo, terrainMat);
terrainMesh.receiveShadow = true;
scene.add(terrainMesh);

let grassFallbackMesh = null;
{ // fallback instanced cones until the real grass-clump GLB loads (then swapped out)
  const blade = new THREE.ConeGeometry(0.045, 0.38, 4);
  blade.translate(0, 0.19, 0);
  const grassMat = new THREE.MeshStandardMaterial({ roughness: 1 });
  const inst = new THREE.InstancedMesh(blade, grassMat, 5000);
  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler(), v = new THREE.Vector3(), s = new THREE.Vector3();
  const col = new THREE.Color();
  for (let i = 0; i < 5000; i++) {
    const x = -70 + rand() * 140, z = -42 + rand() * 84;
    e.set((rand() - 0.5) * 0.5, rand() * Math.PI, (rand() - 0.5) * 0.5);
    q.setFromEuler(e);
    v.set(x, terrainHeight(x), z);
    const sc = 0.7 + rand() * 1.1;
    s.set(sc, sc, sc);
    m.compose(v, q, s);
    inst.setMatrixAt(i, m);
    col.setHSL(0.29 + rand() * 0.05, 0.55, 0.36 + rand() * 0.2);
    inst.setColorAt(i, col);
  }
  inst.instanceMatrix.needsUpdate = true;
  if (inst.instanceColor) inst.instanceColor.needsUpdate = true;
  scene.add(inst);
  grassFallbackMesh = inst;
}

// Real grass: instanced CC0 ornamental grass clumps (Innerscene), seeded placement.
async function loadGrassClumps() {
  const gltf = await gltfLoader.loadAsync('assets/models/grass-clump.glb');
  const model = gltf.scene;
  model.updateMatrixWorld(true);
  const parts = [];
  model.traverse((o) => { if (o.isMesh) parts.push(o); });
  if (!parts.length) return;
  const box = new THREE.Box3().setFromObject(model);
  const size = box.getSize(new THREE.Vector3());
  const baseScale = 0.42 / Math.max(size.y, 0.001); // lawn-tuft height ~0.42 m from the 1.2 m ornamental clump
  const rng = mulberry32(777);
  const COUNT = 1400;
  const placements = [];
  for (let i = 0; i < COUNT; i++) {
    const x = -70 + rng() * 140, z = -42 + rng() * 84;
    const sc = baseScale * (0.7 + rng() * 0.7);
    const m = new THREE.Matrix4().compose(
      new THREE.Vector3(x, terrainHeight(x) - box.min.y * sc, z),
      new THREE.Quaternion().setFromEuler(new THREE.Euler(0, rng() * Math.PI * 2, 0)),
      new THREE.Vector3(sc, sc, sc));
    placements.push(m);
  }
  for (const part of parts) {
    const inst = new THREE.InstancedMesh(part.geometry, part.material, COUNT);
    placements.forEach((pm, i) => inst.setMatrixAt(i, pm.clone().multiply(part.matrixWorld)));
    inst.instanceMatrix.needsUpdate = true;
    inst.receiveShadow = true;
    scene.add(inst);
  }
  if (grassFallbackMesh) {
    scene.remove(grassFallbackMesh);
    grassFallbackMesh.dispose?.();
    grassFallbackMesh = null;
  }
  logEvent('real grass clumps loaded (1400 instanced CC0 clumps)');
}
queueMicrotask(() => loadGrassClumps().catch((e) => console.warn('grass clump GLB fallback to cones', e)));

// Higgs field vev visualisation: gold points filling space (toggle)
const higgsPoints = (() => {
  const n = 900, arr = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) {
    arr[i * 3] = -40 + rand() * 80;
    arr[i * 3 + 1] = rand() * 22;
    arr[i * 3 + 2] = -30 + rand() * 60;
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(arr, 3));
  const p = new THREE.Points(g, new THREE.PointsMaterial({ color: 0xf5c542, size: 0.14, transparent: true, opacity: 0.55 }));
  p.visible = false;
  scene.add(p);
  return p;
})();

// ---------- entity registry / selection
const entitiesRoot = new THREE.Group();
scene.add(entitiesRoot);
const elephants = [], electrons = [], protons = [];
let selected = null;

const ring = new THREE.Mesh(
  new THREE.RingGeometry(0.92, 1.0, 48),
  new THREE.MeshBasicMaterial({ color: 0xf5b942, transparent: true, opacity: 0.9, side: THREE.DoubleSide })
);
ring.rotation.x = -Math.PI / 2;
ring.visible = false;
scene.add(ring);

function registerEntity(group, type, catalog, id, label, ringRadius) {
  group.userData.entity = { type, catalog, id, label, ringRadius };
  group.traverse((o) => { o.userData.entityRoot = group; });
  entitiesRoot.add(group);
  return group;
}
function shadowify(group) {
  group.traverse((o) => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
}

// ---------- real CC0 assets: elephant GLB (Innerscene) segmented into articulated legs
const gltfLoader = new GLTFLoader();
let elephantTemplate = null; // {root, legLength, hipOffsets:[[x,z]FL,FR,HL,HR], height}
const LEG_NAMES = ['legFL', 'legFR', 'legHL', 'legHR'];
async function loadElephantTemplate() {
  const gltf = await gltfLoader.loadAsync('assets/models/african-elephant.glb');
  const model = gltf.scene;
  model.updateMatrixWorld(true);
  let skin = null, maxTris = 0;
  model.traverse((o) => {
    if (!o.isMesh) return;
    const tris = ((o.geometry.index ? o.geometry.index.count : o.geometry.attributes.position.count) / 3);
    if (tris > maxTris) { maxTris = tris; skin = o; }
  });
  const bbox = new THREE.Box3().setFromObject(skin);
  const size = bbox.getSize(new THREE.Vector3());
  const center = bbox.getCenter(new THREE.Vector3());
  const TARGET_H = 3.4; // metres, inside catalogued shoulder-height range top end (model height)
  const s = TARGET_H / size.y;
  const M = new THREE.Matrix4().makeTranslation(-center.x, -bbox.min.y, -center.z)
    .premultiply(new THREE.Matrix4().makeScale(s, s, s));
  const normGeo = (mesh) => {
    let g = mesh.geometry.clone();
    if (g.index) g = g.toNonIndexed();
    g.applyMatrix4(mesh.matrixWorld);
    g.applyMatrix4(M);
    return g;
  };
  // foot centres from the model's own toenail nodes (quadrant averages, normalised space)
  const feet = { FL: [], FR: [], HL: [], HR: [] };
  model.traverse((o) => {
    if (o.isMesh && /toenail/i.test(o.name)) {
      const p = o.getWorldPosition(new THREE.Vector3()).applyMatrix4(M);
      const key = `${p.x >= 0 ? 'F' : 'H'}${p.z >= 0 ? 'L' : 'R'}`;
      feet[key].push(p);
    }
  });
  const avg = (arr) => arr.reduce((a, p) => a.add(p), new THREE.Vector3()).divideScalar(arr.length || 1);
  const footC = { FL: avg(feet.FL), FR: avg(feet.FR), HL: avg(feet.HL), HR: avg(feet.HR) };
  const hipY = TARGET_H * 0.52, legRadius = 0.32;
  const hipOf = (k) => new THREE.Vector3(footC[k].x, hipY, footC[k].z);
  // classify skin triangles into body / legs (centroid test, leg region extended into torso)
  const sg = normGeo(skin);
  const pos = sg.attributes.position, nor = sg.attributes.normal, uv = sg.attributes.uv;
  const buckets = { body: [], FL: [], FR: [], HL: [], HR: [] };
  const vA = new THREE.Vector3(), vB = new THREE.Vector3(), vC = new THREE.Vector3(), cen = new THREE.Vector3();
  const corner = (i, out) => {
    const o = { p: [pos.getX(i), pos.getY(i), pos.getZ(i)], n: [nor.getX(i), nor.getY(i), nor.getZ(i)], u: uv ? [uv.getX(i), uv.getY(i)] : [0, 0] };
    out.push(o);
  };
  for (let t = 0; t < pos.count; t += 3) {
    vA.set(pos.getX(t), pos.getY(t), pos.getZ(t));
    vB.set(pos.getX(t + 1), pos.getY(t + 1), pos.getZ(t + 1));
    vC.set(pos.getX(t + 2), pos.getY(t + 2), pos.getZ(t + 2));
    cen.copy(vA).add(vB).add(vC).divideScalar(3);
    let bucket = 'body';
    if (cen.y < hipY + 0.18) {
      let best = 1e9, bk = null;
      for (const k of ['FL', 'FR', 'HL', 'HR']) {
        const dx = cen.x - footC[k].x, dz = cen.z - footC[k].z;
        const d = dx * dx + dz * dz;
        if (d < best) { best = d; bk = k; }
      }
      if (best < legRadius * legRadius) bucket = bk;
    }
    corner(t, buckets[bucket]); corner(t + 1, buckets[bucket]); corner(t + 2, buckets[bucket]);
  }
  const buildGeo = (verts, offset) => {
    const g = new THREE.BufferGeometry();
    const P = [], N = [], U = [];
    for (const v of verts) {
      P.push(v.p[0] - offset.x, v.p[1] - offset.y, v.p[2] - offset.z);
      N.push(...v.n); U.push(...v.u);
    }
    g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3));
    g.setAttribute('normal', new THREE.Float32BufferAttribute(N, 3));
    g.setAttribute('uv', new THREE.Float32BufferAttribute(U, 2));
    return g;
  };
  const root = new THREE.Group();
  const bodyGroup = new THREE.Group(); root.add(bodyGroup);
  const skinMat = skin.material;
  const bodyMesh = new THREE.Mesh(buildGeo(buckets.body, new THREE.Vector3()), skinMat);
  bodyMesh.name = 'elephantBody'; bodyGroup.add(bodyMesh);
  // non-skin parts (eyes, tusks, tail) into body; toenails onto their legs
  const legPivots = {};
  for (const k of ['FL', 'FR', 'HL', 'HR']) {
    const pivot = new THREE.Group();
    pivot.name = `leg${k}`;
    pivot.position.copy(hipOf(k));
    const legMesh = new THREE.Mesh(buildGeo(buckets[k], hipOf(k)), skinMat);
    legMesh.name = `legMesh${k}`;
    pivot.add(legMesh);
    root.add(pivot);
    legPivots[k] = pivot;
  }
  model.traverse((o) => {
    if (!o.isMesh || o === skin) return;
    const isToenail = /toenail/i.test(o.name);
    const g = normGeo(o);
    g.computeBoundingBox();
    const c = g.boundingBox.getCenter(new THREE.Vector3());
    const m = new THREE.Mesh(g, o.material);
    if (isToenail) {
      const k = `${c.x >= 0 ? 'F' : 'H'}${c.z >= 0 ? 'L' : 'R'}`;
      m.position.copy(hipOf(k)).negate();
      legPivots[k].add(m);
    } else {
      bodyGroup.add(m);
    }
  });
  shadowify(root);
  elephantTemplate = {
    root, legLength: hipY, height: TARGET_H,
    hipOffsets: [['FL'], ['FR'], ['HL'], ['HR']].map(([k]) => [footC[k].x, footC[k].z]),
  };
  return elephantTemplate;
}

// CC0 Poly Haven boulder (template clone on spawn; procedural fallback until ready)
let boulderTemplate = null;
async function loadBoulderTemplate() {
  const gltf = await gltfLoader.loadAsync('assets/models/boulder_01/boulder_01_1k.gltf');
  const model = gltf.scene;
  const box = new THREE.Box3().setFromObject(model);
  const size = box.getSize(new THREE.Vector3());
  const scale = 1.5 / Math.max(size.x, size.z, 0.001);
  model.scale.setScalar(scale);
  const box2 = new THREE.Box3().setFromObject(model);
  model.position.y -= box2.min.y;
  shadowify(model);
  boulderTemplate = model;
  return model;
}

// Generic real-GLB animals/tree (Innerscene CC0): load once, normalize to
// catalogued height, ground at y=0, clone per spawn. Procedural fallback
// exists only for oak; animals have no fake fallback (honest failure logged).
const MODEL_TYPES = {
  oak: { url: 'assets/models/oak-tree.glb', height: 8.6 },
  horse: { url: 'assets/models/horse.glb', height: 2.15 },
  giraffe: { url: 'assets/models/giraffe.glb', height: 5.1 },
  lion: { url: 'assets/models/lion.glb', height: 1.43 },
  sweet_potato: { url: 'assets/models/sweet_potato/sweet_potato_1k.gltf', height: 0.09 },
  cow: { url: 'assets/models/cow.glb', height: 1.5 },
  dog: { url: 'assets/models/dog.glb', height: 0.68 },
  sheep: { url: 'assets/models/sheep.glb', height: 0.86 },
  apple: { url: 'assets/models/food_apple_01/food_apple_01_1k.gltf', height: 0.085 },
  banana: { url: 'assets/models/bananas/bananas_1k.gltf', height: 0.25 },
  stone: { url: 'assets/models/stone_01/stone_01_1k.gltf', height: 0.6 },
  pig: { url: 'assets/models/pig.glb', height: 0.85 },
  cat: { url: 'assets/models/cat.glb', height: 0.4 },
  chicken: { url: 'assets/models/chicken.glb', height: 0.42 },
  duck: { url: 'assets/models/duck.glb', height: 0.35 },
  deer: { url: 'assets/models/deer.glb', height: 1.64 },
  bear: { url: 'assets/models/bear.glb', height: 1.5 },
  wolf: { url: 'assets/models/wolf.glb', height: 1.0 },
  fox: { url: 'assets/models/fox.glb', height: 0.5 },
  rabbit: { url: 'assets/models/rabbit.glb', height: 0.34 },
  turtle: { url: 'assets/models/turtle.glb', height: 0.3 },
  monkey: { url: 'assets/models/monkey.glb', height: 0.3 },
  kangaroo: { url: 'assets/models/kangaroo.glb', height: 1.5 },
  camel: { url: 'assets/models/camel.glb', height: 2.3 },
  donkey: { url: 'assets/models/donkey.glb', height: 1.4 },
  pine: { url: 'assets/models/pine-tree.glb', height: 18 },
  maple: { url: 'assets/models/maple-tree.glb', height: 5 },
  palm: { url: 'assets/models/palm-tree.glb', height: 2.7 },
  apple_tree: { url: 'assets/models/apple-tree.glb', height: 5 },
  orange: { url: 'assets/models/orange.glb', height: 0.078 },
  carrot: { url: 'assets/models/carrot.glb', height: 0.25 },
  tomato: { url: 'assets/models/tomato.glb', height: 0.075 },
  pumpkin: { url: 'assets/models/pumpkin.glb', height: 0.236 },
  bread: { url: 'assets/models/bread.glb', height: 0.12 },
  cheese: { url: 'assets/models/cheese.glb', height: 0.12 },
  egg: { url: 'assets/models/egg.glb', height: 0.058 },
};
const modelTemplates = {};
const modelQueues = {};
async function loadModelTemplate(type) {
  const def = MODEL_TYPES[type];
  const gltf = await gltfLoader.loadAsync(def.url);
  const model = gltf.scene;
  const box = new THREE.Box3().setFromObject(model);
  const size = box.getSize(new THREE.Vector3());
  model.scale.setScalar(def.height / Math.max(size.y, 0.001));
  const box2 = new THREE.Box3().setFromObject(model);
  const c = box2.getCenter(new THREE.Vector3());
  model.position.set(-c.x, -box2.min.y, -c.z);
  const wrap = new THREE.Group();
  wrap.add(model);
  shadowify(wrap);
  modelTemplates[type] = wrap;
  return wrap;
}
function spawnModelType(type, point, selectAfterPlacement) {
  const info = TYPE_INFO[type];
  const gy = terrainHeight(point.x);
  if (modelTemplates[type]) {
    let group = modelTemplates[type].clone(true);
    if (type === 'sweet_potato') {
      // one tuber model -> harvested cluster of three
      const wrap = new THREE.Group();
      [[0, 0, 0, 0], [0.17, 0, 0.06, 1.2], [-0.15, 0, 0.09, 2.4]].forEach(([ox, oy, oz, rot], i) => {
        const t = i === 0 ? group : modelTemplates[type].clone(true);
        t.position.set(ox, oy, oz);
        t.rotation.y = rot;
        wrap.add(t);
      });
      group = wrap;
    }
    group.position.set(point.x, gy, point.z);
    group.rotation.y = rand() * Math.PI * 2;
    registerEntity(group, type, info.catalog, info.id, info.label, info.ring);
    makeBody(group, type);
    if (selectAfterPlacement) select(group);
    logEvent(`added ${info.label} (real model) at (${point.x.toFixed(1)}, ${gy.toFixed(1)}, ${point.z.toFixed(1)})`);
    return group;
  }
  (modelQueues[type] = modelQueues[type] || []).push({ point: point.clone(), selectAfterPlacement });
  if (!modelLoading[type]) {
    modelLoading[type] = true;
    loadModelTemplate(type)
      .then(() => {
        const q = modelQueues[type] || [];
        modelQueues[type] = [];
        for (const queued of q) spawnModelType(type, queued.point, queued.selectAfterPlacement);
      })
      .catch((e) => {
        console.warn(`${type} GLB failed, procedural fallback`, e);
        logEvent(`${type} model failed to load (${e.message})`);
        const q = modelQueues[type] || [];
        modelQueues[type] = [];
        if (type === 'oak') for (const queued of q) spawnProceduralOak(queued.point, queued.selectAfterPlacement);
        if (type === 'sweet_potato') for (const queued of q) spawnProceduralSweet(queued.point, queued.selectAfterPlacement);
      });
  }
  return null;
}
const modelLoading = {};
function spawnProceduralSweet(point, selectAfterPlacement) {
  const info = TYPE_INFO.sweet_potato;
  const group = buildSweetPotato();
  group.position.set(point.x, terrainHeight(point.x), point.z);
  registerEntity(group, 'sweet_potato', info.catalog, info.id, info.label, info.ring);
  if (selectAfterPlacement) select(group);
}
function spawnProceduralOak(point, selectAfterPlacement) {
  const info = TYPE_INFO.oak;
  const group = buildOak();
  group.position.set(point.x, terrainHeight(point.x), point.z);
  group.rotation.y = rand() * Math.PI * 2;
  registerEntity(group, 'oak', info.catalog, info.id, info.label, info.ring);
  if (selectAfterPlacement) select(group);
}

// ---------- builders (procedural assets; electron/proton sizes symbolic)
const MAT = {
  elephant: new THREE.MeshStandardMaterial({ color: 0x9aa0a6, roughness: 0.95 }),
  elephantDark: new THREE.MeshStandardMaterial({ color: 0x82868c, roughness: 0.95 }),
  ivory: new THREE.MeshStandardMaterial({ color: 0xf2ead2, roughness: 0.6 }),
  bark: new THREE.MeshStandardMaterial({ color: 0x6b4a2f, roughness: 1 }),
  leaf: new THREE.MeshStandardMaterial({ color: 0x3f7d34, roughness: 1 }),
  leaf2: new THREE.MeshStandardMaterial({ color: 0x558c3e, roughness: 1 }),
  granite: new THREE.MeshStandardMaterial({ color: 0x9a958c, roughness: 0.95, flatShading: true }),
  sweetLeaf: new THREE.MeshStandardMaterial({ color: 0x4d8f3a, roughness: 1 }),
  sweetRoot: new THREE.MeshStandardMaterial({ color: 0xd97c2b, roughness: 0.8 }),
};
function sph(r, mat, sx = 1, sy = 1, sz = 1) {
  const m = new THREE.Mesh(new THREE.SphereGeometry(r, 24, 18), mat);
  m.scale.set(sx, sy, sz);
  return m;
}
function textSprite(text, color = '#fff', scale = 0.55) {
  const cv = document.createElement('canvas'); cv.width = 128; cv.height = 64;
  const ctx = cv.getContext('2d');
  ctx.font = 'bold 40px system-ui'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  ctx.fillStyle = color; ctx.fillText(text, 64, 32);
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(cv), transparent: true, depthTest: false }));
  sp.scale.set(scale * 2, scale, 1);
  return sp;
}

function buildElephant() {
  const g = new THREE.Group();          // origin at feet (y=0 ground)
  const inner = new THREE.Group(); g.add(inner);
  const body = sph(1.0, MAT.elephant, 1.85, 1.02, 0.95); body.position.set(0, 2.3, 0); inner.add(body);
  const shoulder = sph(0.82, MAT.elephant, 1.15, 0.95, 0.9); shoulder.position.set(0.95, 2.62, 0); inner.add(shoulder);
  const head = new THREE.Group(); head.position.set(1.95, 2.5, 0); inner.add(head);
  head.add(sph(0.62, MAT.elephant, 1.05, 1.05, 0.92));
  const trunkCurve = new THREE.CatmullRomCurve3([
    new THREE.Vector3(0.5, -0.05, 0), new THREE.Vector3(0.95, -0.7, 0),
    new THREE.Vector3(0.95, -1.4, 0), new THREE.Vector3(0.7, -1.85, 0),
  ]);
  head.add(new THREE.Mesh(new THREE.TubeGeometry(trunkCurve, 16, 0.13, 8), MAT.elephantDark));
  for (const s of [-1, 1]) {
    const tusk = new THREE.Mesh(new THREE.ConeGeometry(0.055, 0.85, 8), MAT.ivory);
    tusk.position.set(0.72, -0.55, 0.3 * s); tusk.rotation.z = 2.25; head.add(tusk);
    const ear = sph(0.52, MAT.elephantDark, 0.55, 1.15, 0.16);
    ear.position.set(-0.25, 0.12, 0.55 * s); ear.rotation.x = 0.25 * s; head.add(ear);
    const eye = sph(0.045, new THREE.MeshStandardMaterial({ color: 0x14161a }));
    eye.position.set(0.5, 0.18, 0.42 * s); head.add(eye);
  }
  const tail = new THREE.Group(); tail.position.set(-1.8, 2.55, 0); inner.add(tail);
  const tailMesh = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.02, 1.15, 6), MAT.elephantDark);
  tailMesh.position.y = -0.55; tail.add(tailMesh);
  const legs = [];
  const legGeo = new THREE.CylinderGeometry(0.17, 0.21, 1.78, 10); legGeo.translate(0, -0.89, 0);
  const footGeo = new THREE.CylinderGeometry(0.24, 0.26, 0.2, 12); footGeo.translate(0, -1.72, 0);
  for (const [lx, lz] of [[1.02, 0.44], [1.02, -0.44], [-1.08, 0.44], [-1.08, -0.44]]) {
    const leg = new THREE.Group(); leg.position.set(lx, 1.92, lz);
    leg.add(new THREE.Mesh(legGeo, MAT.elephant));
    leg.add(new THREE.Mesh(footGeo, MAT.elephantDark));
    inner.add(leg); legs.push(leg);
  }
  shadowify(g);
  g.userData.parts = { inner, legs, head, tail };
  return g;
}

function glowSprite(color, scale) {
  const cv = document.createElement('canvas'); cv.width = cv.height = 128;
  const ctx = cv.getContext('2d');
  const grad = ctx.createRadialGradient(64, 64, 2, 64, 64, 62);
  grad.addColorStop(0, color); grad.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = grad; ctx.fillRect(0, 0, 128, 128);
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(cv), transparent: true, blending: THREE.AdditiveBlending, depthWrite: false }));
  sp.scale.set(scale, scale, 1);
  return sp;
}
function buildElectron() {
  const g = new THREE.Group();
  const core = sph(0.17, new THREE.MeshStandardMaterial({ color: 0x66d9ff, emissive: 0x2299dd, emissiveIntensity: 2.2 }));
  g.add(core);
  const halo = new THREE.Mesh(new THREE.SphereGeometry(0.48, 24, 18),
    new THREE.MeshBasicMaterial({ color: 0x66d9ff, transparent: true, opacity: 0.2 }));
  g.add(halo);
  const ringMesh = new THREE.Mesh(new THREE.TorusGeometry(0.62, 0.018, 8, 48),
    new THREE.MeshBasicMaterial({ color: 0xaee6ff, transparent: true, opacity: 0.7 }));
  ringMesh.rotation.x = Math.PI / 2.6; g.add(ringMesh);
  g.add(glowSprite('rgba(110,210,255,0.9)', 2.0));
  const lbl = textSprite('e⁻', '#bfe9ff', 0.4); lbl.position.y = 0.95; g.add(lbl);
  g.userData.parts = { core, halo, ringMesh };
  return g;
}
function buildProton() {
  const g = new THREE.Group();
  const shell = new THREE.Mesh(new THREE.SphereGeometry(0.62, 24, 18),
    new THREE.MeshBasicMaterial({ color: 0xff8899, transparent: true, opacity: 0.14 }));
  g.add(shell);
  const quarks = [];
  const defs = [['u', 0xe74c3c], ['u', 0xe74c3c], ['d', 0x4a90d9]];
  for (const [txt, col] of defs) {
    const q = new THREE.Group();
    q.add(sph(0.21, new THREE.MeshStandardMaterial({ color: col, roughness: 0.5 })));
    const l = textSprite(txt, '#ffffff', 0.3); l.position.y = 0.38; q.add(l);
    g.add(q); quarks.push(q);
  }
  const lbl = textSprite('proton uud', '#ffc2cc', 0.42); lbl.position.y = 1.05; g.add(lbl);
  g.userData.parts = { quarks, shell };
  return g;
}
function buildOak() {
  const g = new THREE.Group();
  const trunk = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.3, 3.1, 8), MAT.bark);
  trunk.position.y = 1.55; g.add(trunk);
  for (let i = 0; i < 3; i++) {
    const br = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.1, 1.6, 6), MAT.bark);
    br.position.set(Math.cos(i * 2.1) * 0.55, 3.4, Math.sin(i * 2.1) * 0.55);
    br.rotation.z = Math.cos(i * 2.1) * 0.7; br.rotation.x = -Math.sin(i * 2.1) * 0.7;
    g.add(br);
  }
  const blobs = [[0, 4.5, 0, 1.7], [1.1, 3.9, 0.4, 1.15], [-1.0, 4.1, -0.5, 1.25], [0.3, 5.2, -0.6, 1.2]];
  blobs.forEach(([x, y, z, r], i) => {
    const b = sph(r, i % 2 ? MAT.leaf2 : MAT.leaf, 1, 0.82, 1);
    b.position.set(x, y, z); g.add(b);
  });
  shadowify(g);
  return g;
}
function buildRock() {
  const g = new THREE.Group();
  const rock = new THREE.Mesh(new THREE.DodecahedronGeometry(0.72, 0), MAT.granite);
  rock.scale.y = 0.68; rock.position.y = 0.42;
  rock.rotation.set(rand() * 0.4, rand() * Math.PI, rand() * 0.3);
  g.add(rock);
  shadowify(g);
  return g;
}
function buildSweetPotato() {
  const g = new THREE.Group();
  for (let i = 0; i < 14; i++) {
    const leaf = sph(0.16, MAT.sweetLeaf, 1.3, 0.35, 1.0);
    const a = (i / 14) * Math.PI * 2;
    leaf.position.set(Math.cos(a) * 0.35, 0.18 + rand() * 0.12, Math.sin(a) * 0.35);
    leaf.rotation.y = -a; g.add(leaf);
  }
  const root = sph(0.22, MAT.sweetRoot, 1.5, 0.7, 0.9);
  root.position.set(0.48, 0.1, 0.15); g.add(root);
  shadowify(g);
  return g;
}

// ---------- spawning
const TYPE_INFO = {
  elephant: { catalog: 'organisms', id: 'african_elephant', label: 'African bush elephant', ring: 2.6 },
  horse: { catalog: 'organisms', id: 'horse', label: 'Domestic horse', ring: 1.6 },
  giraffe: { catalog: 'organisms', id: 'giraffe', label: 'Giraffe', ring: 1.8 },
  lion: { catalog: 'organisms', id: 'lion', label: 'Lion (male)', ring: 1.5 },
  cow: { catalog: 'organisms', id: 'cow', label: 'Domestic cow', ring: 1.5 },
  dog: { catalog: 'organisms', id: 'dog', label: 'Domestic dog', ring: 0.6 },
  sheep: { catalog: 'organisms', id: 'sheep', label: 'Domestic sheep', ring: 0.85 },
  apple: { catalog: 'foods', id: 'fdc_1750339', label: 'Apple (raw)', ring: 0.35 },
  banana: { catalog: 'foods', id: 'fdc_1105314', label: 'Banana (raw)', ring: 0.45 },
  stone: { catalog: 'materials', id: 'stone', label: 'Stone', ring: 0.7 },
  pig: { catalog: 'organisms', id: 'pig', label: 'Domestic pig', ring: 1.3 },
  cat: { catalog: 'organisms', id: 'cat', label: 'Domestic cat', ring: 0.55 },
  chicken: { catalog: 'organisms', id: 'chicken', label: 'Farm hen', ring: 0.5 },
  duck: { catalog: 'organisms', id: 'duck', label: 'Mallard duck', ring: 0.5 },
  deer: { catalog: 'organisms', id: 'deer', label: 'Deer', ring: 1.4 },
  bear: { catalog: 'organisms', id: 'polar_bear', label: 'Polar bear', ring: 1.8 },
  wolf: { catalog: 'organisms', id: 'wolf', label: 'Grey wolf', ring: 1.1 },
  fox: { catalog: 'organisms', id: 'fox', label: 'Red fox', ring: 0.7 },
  rabbit: { catalog: 'organisms', id: 'rabbit', label: 'Domestic rabbit', ring: 0.5 },
  turtle: { catalog: 'organisms', id: 'sea_turtle', label: 'Sea turtle', ring: 0.8 },
  monkey: { catalog: 'organisms', id: 'squirrel_monkey', label: 'Squirrel monkey', ring: 0.5 },
  kangaroo: { catalog: 'organisms', id: 'red_kangaroo', label: 'Red kangaroo', ring: 1.2 },
  camel: { catalog: 'organisms', id: 'camel', label: 'Dromedary camel', ring: 1.9 },
  donkey: { catalog: 'organisms', id: 'donkey', label: 'Donkey', ring: 1.3 },
  pine: { catalog: 'organisms', id: 'scots_pine', label: 'Scots pine', ring: 2.2 },
  maple: { catalog: 'organisms', id: 'japanese_maple', label: 'Japanese maple', ring: 1.8 },
  palm: { catalog: 'organisms', id: 'oil_palm', label: 'Oil palm (young)', ring: 1.6 },
  apple_tree: { catalog: 'organisms', id: 'crabapple_tree', label: 'Crabapple tree', ring: 1.8 },
  orange: { catalog: 'foods', id: 'fdc_746771', label: 'Orange (raw)', ring: 0.3 },
  carrot: { catalog: 'foods', id: 'fdc_2258586', label: 'Carrot (raw)', ring: 0.35 },
  tomato: { catalog: 'foods-sr-legacy', id: 'fdc_170457', label: 'Tomato (raw)', ring: 0.3 },
  pumpkin: { catalog: 'foods', id: 'fdc_2727578', label: 'Pumpkin (raw)', ring: 0.5 },
  bread: { catalog: 'foods', id: 'fdc_2758993', label: 'Bread (white)', ring: 0.45 },
  cheese: { catalog: 'foods', id: 'fdc_328637', label: 'Cheese (cheddar)', ring: 0.45 },
  egg: { catalog: 'foods-sr-legacy', id: 'fdc_171287', label: 'Egg (whole, raw, fresh)', ring: 0.25 },
  electron: { catalog: 'particles', id: 'electron', label: 'Electron', ring: 0.85 },
  proton: { catalog: 'particles', id: 'proton', label: 'Proton', ring: 0.9 },
  oak: { catalog: 'organisms', id: 'pedunculate_oak', label: 'Pedunculate oak', ring: 1.6 },
  sweet_potato: { catalog: 'foods', id: 'fdc_2346404', label: 'Sweet potato (raw)', ring: 0.8 },
  rock: { catalog: 'materials', id: 'granite', label: 'Granite rock', ring: 0.95 },
};
// Collision physics: sphere bodies with catalogued-instance masses.
// Elephants are kinematic (gait drives them; they push others with real
// momentum flux but are not pushed back). Trees are static. Everything
// else dynamic: gravity, ground bounce (per-type restitution), ground
// friction, pairwise momentum-exchange collisions.
const physicsBodies = [];
const BODY_SPECS = {
  elephant: { r: 1.9, half: 1.7, mass: 4800, kinematic: true, rest: 0.1 },
  horse: { r: 1.1, half: 1.05, mass: 500, rest: 0.1 },
  giraffe: { r: 1.5, half: 2.4, mass: 900, rest: 0.1 },
  lion: { r: 0.85, half: 0.7, mass: 180, rest: 0.15 },
  cow: { r: 1.15, half: 0.95, mass: 600, rest: 0.1 },
  dog: { r: 0.34, half: 0.32, mass: 20, rest: 0.2 },
  sheep: { r: 0.55, half: 0.5, mass: 60, rest: 0.15 },
  oak: { r: 0.6, half: 3.0, mass: Infinity, rest: 0.2 },
  rock: { r: 0.55, half: 0.5, mass: 900, rest: 0.25 },
  stone: { r: 0.45, half: 0.4, mass: 500, rest: 0.25 },
  apple: { r: 0.06, half: 0.05, mass: 0.18, rest: 0.3 },
  banana: { r: 0.14, half: 0.1, mass: 0.12, rest: 0.2 },
  sweet_potato: { r: 0.16, half: 0.08, mass: 0.2, rest: 0.2 },
  pig: { r: 1.0, half: 0.65, mass: 180, rest: 0.1 },
  cat: { r: 0.34, half: 0.3, mass: 5, rest: 0.2 },
  chicken: { r: 0.3, half: 0.32, mass: 2, rest: 0.2 },
  duck: { r: 0.3, half: 0.26, mass: 1.2, rest: 0.2 },
  deer: { r: 1.3, half: 1.25, mass: 150, rest: 0.1 },
  bear: { r: 1.6, half: 1.1, mass: 500, rest: 0.1 },
  wolf: { r: 0.75, half: 0.7, mass: 40, rest: 0.15 },
  fox: { r: 0.42, half: 0.38, mass: 7, rest: 0.2 },
  rabbit: { r: 0.3, half: 0.24, mass: 2, rest: 0.2 },
  turtle: { r: 0.7, half: 0.22, mass: 180, rest: 0.15 },
  monkey: { r: 0.26, half: 0.24, mass: 0.8, rest: 0.3 },
  kangaroo: { r: 0.8, half: 1.0, mass: 55, rest: 0.15 },
  camel: { r: 1.7, half: 1.6, mass: 450, rest: 0.1 },
  donkey: { r: 1.1, half: 1.0, mass: 200, rest: 0.1 },
  pine: { r: 0.8, half: 9, mass: Infinity, rest: 0.2 },
  maple: { r: 0.5, half: 2.5, mass: Infinity, rest: 0.2 },
  palm: { r: 0.4, half: 1.4, mass: Infinity, rest: 0.2 },
  apple_tree: { r: 0.5, half: 2.5, mass: Infinity, rest: 0.2 },
  orange: { r: 0.05, half: 0.04, mass: 0.18, rest: 0.3 },
  carrot: { r: 0.08, half: 0.1, mass: 0.06, rest: 0.2 },
  tomato: { r: 0.05, half: 0.04, mass: 0.15, rest: 0.25 },
  pumpkin: { r: 0.2, half: 0.15, mass: 4, rest: 0.2 },
  bread: { r: 0.22, half: 0.09, mass: 0.5, rest: 0.15 },
  cheese: { r: 0.25, half: 0.08, mass: 0.5, rest: 0.15 },
  egg: { r: 0.04, half: 0.03, mass: 0.06, rest: 0.2 },
};
function makeBody(group, type) {
  const spec = BODY_SPECS[type];
  if (!spec) return null;
  const body = {
    group, type, r: spec.r, centerOff: spec.half, mass: spec.mass,
    invMass: (spec.kinematic || !isFinite(spec.mass)) ? 0 : 1 / spec.mass,
    kinematic: !!spec.kinematic, rest: spec.rest,
    vel: { x: 0, y: 0, z: 0 }, bounces: 0,
  };
  group.userData.body = body;
  physicsBodies.push(body);
  return body;
}
function spawn(type, point, selectAfterPlacement = true) {
  if (!Object.hasOwn(TYPE_INFO, type)) throw new Error(`Unknown palette item: ${type}`);
  const info = TYPE_INFO[type];
  if (MODEL_TYPES[type]) return spawnModelType(type, point, selectAfterPlacement);
  const gy = terrainHeight(point.x);
  let group;
  if (type === 'elephant') {
    const outer = new THREE.Group();
    const inner = new THREE.Group();
    outer.add(inner);
    let legs, legLength, hipOffsets;
    if (elephantTemplate) {
      const clone = elephantTemplate.root.clone(true);
      inner.add(clone);
      legs = LEG_NAMES.map((n) => clone.getObjectByName(n));
      legLength = elephantTemplate.legLength;
      hipOffsets = elephantTemplate.hipOffsets;
    } else {
      const proc = buildElephant();
      inner.add(proc);
      outer.userData.procParts = proc.userData.parts;
      legs = proc.userData.parts.legs;
      legLength = 1.82;
      hipOffsets = [[1.02, 0.44], [1.02, -0.44], [-1.08, 0.44], [-1.08, -0.44]];
    }
    group = outer;
    group.position.set(point.x, gy, point.z);
    registerEntity(group, type, info.catalog, info.id, info.label, info.ring);
    const sim = {
      vx: 1.4, vy: 0, heading: 1, supported: true, cycle: rand(),
      mass: 4800, crouch: 0, lastImpact: null, speed: 0, heightAbove: 0, dist: 0,
      legLength, hipOffsets, pitch: 0, pitchVel: 0, bodyY: gy, realModel: !!elephantTemplate,
    };
    group.userData.sim = sim;
    group.userData.parts = { inner, legs, head: null, tail: null };
    elephants.push(group);
    makeBody(group, 'elephant'); // kinematic body for collision response
  } else if (type === 'electron') {
    group = buildElectron();
    group.position.set(point.x, gy + 1.4, point.z);
    registerEntity(group, type, info.catalog, info.id, info.label, info.ring);
    group.userData.sim = { base: group.position.clone(), t: rand() * 6, speed: 0, disp: 0 };
    electrons.push(group);
  } else if (type === 'proton') {
    group = buildProton();
    group.position.set(point.x, gy + 1.0, point.z);
    registerEntity(group, type, info.catalog, info.id, info.label, info.ring);
    group.userData.sim = { base: group.position.clone() };
    protons.push(group);
  } else if (type === 'rock' && boulderTemplate) {
    group = boulderTemplate.clone(true);
    group.position.set(point.x, gy, point.z);
    group.rotation.y = rand() * Math.PI * 2;
    registerEntity(group, type, info.catalog, info.id, info.label, info.ring);
  } else {
    group = type === 'oak' ? buildOak() : type === 'rock' ? buildRock() : buildSweetPotato();
    group.position.set(point.x, gy, point.z);
    group.rotation.y = rand() * Math.PI * 2;
    registerEntity(group, type, info.catalog, info.id, info.label, info.ring);
  }
  if (type === 'rock') {
    // dropped rocks: gravity fall + bounce via the shared physics bodies
    group.position.y += 1.2;
    group.userData.sim = { vy: 0, bounces: 0, settled: false };
    makeBody(group, 'rock');
  }
  if (selectAfterPlacement) select(group);
  logEvent(`added ${info.label} at (${point.x.toFixed(1)}, ${gy.toFixed(1)}, ${point.z.toFixed(1)})`);
  return group;
}

// ---------- inspector
const inspectorEl = document.getElementById('inspector');
const FIELD_ORDER = {
  electron: ['name', 'symbol', 'charge_e', 'spin', 'mass_mev_c2', 'stable', 'lifetime_s', 'generation', 'family', 'antiparticle'],
  proton: ['name', 'quark_content', 'charge_e', 'spin', 'mass_mev_c2', 'stable', 'lifetime_note', 'antiparticle', 'family'],
  elephant: ['name', 'scientific_name', 'typical_mass_kg_range', 'shoulder_height_m_range', 'hip_height_standing_m', 'walking_speed_m_s', 'foot_diameter_m', 'lifespan_years_range', 'notes'],
  oak: ['name', 'scientific_name', 'typical_mass_kg_range', 'lifespan_years_range', 'notes'],
  rock: ['name', 'density_kg_m3', 'specific_heat_j_kg_k', 'thermal_conductivity_w_m_k', 'notes'],
  sweet_potato: ['name', 'per_100g', 'notes'],
};
function fmtVal(v) {
  if (v && typeof v === 'object' && !Array.isArray(v)) return JSON.stringify(v).slice(0, 400);
  if (Array.isArray(v) && v.length && typeof v[0] === 'object') return JSON.stringify(v).slice(0, 400);
  if (Array.isArray(v)) return v.join(' – ');
  return String(v);
}
function derivedLines(type, e) {
  const lines = [];
  if (type === 'electron' && e.mass_mev_c2 != null) {
    const kg = e.mass_mev_c2 * 1e6 * 1.602176634e-19 / (299792458 ** 2);
    lines.push(['derived mass', `${kg.toExponential(4)} kg`]);
    lines.push(['visual size', 'enlarged ~10^15× (real electron is pointlike)']);
  }
  if (type === 'elephant') {
    lines.push(['instance mass', '4800 kg (inside catalogued range)']);
    lines.push(['weight', `${(4800 * G).toLocaleString(undefined, { maximumFractionDigits: 0 })} N`]);
    lines.push(['hoof pressure (standing)', '≈122 kPa over 4 × Ø0.35 m feet']);
  }
  if (type === 'proton' && e.mass_mev_c2 != null) {
    lines.push(['charge check', '2×(+2/3) + (−1/3) = +1 ✓']);
    lines.push(['mass note', '938 MeV is mostly QCD field energy, not current-quark masses']);
  }
  if (['isotopes', 'elements', 'compounds', 'exoplanets', 'species-skeleton', 'materials-phases', 'materials', 'cells', 'proteins'].includes(type)) {
    lines.push(['visual', 'data-driven representation generated from this catalog entry (real GLB where available); visual scale enlarged — trust the catalog values above for real size/mass']);
  }
  return lines;
}
function appendProperty(list, label, value, unit) {
  const name = document.createElement('dt');
  name.textContent = label;
  const detail = document.createElement('dd');
  detail.textContent = unit && value != null ? `${fmtVal(value)} ${unit}` : fmtVal(value);
  list.append(name, detail);
}

function visualControls(group) {
  const controls = document.createElement('div');
  controls.className = 'visual-controls';
  controls.innerHTML = `
    <label for="visualScale">Visual scale</label>
    <input id="visualScale" type="number" min="0.1" max="10" step="any">
    <label for="visualColor">Tint</label>
    <input id="visualColor" type="color">
    <button class="secondary" type="button">Reset</button>`;
  const scale = controls.querySelector('#visualScale');
  const color = controls.querySelector('#visualColor');
  const appearance = group.userData.appearance;
  scale.value = appearance.scale;
  color.value = appearance.color || '#ffffff';
  scale.addEventListener('change', () => {
    if (scale.value && scale.checkValidity()) setAppearance(group, { ...appearance, scale: scale.valueAsNumber });
    scale.value = appearance.scale;
  });
  color.addEventListener('input', () => setAppearance(group, { ...appearance, color: color.value }));
  controls.querySelector('button').addEventListener('click', () => {
    setAppearance(group, { scale: 1, color: null });
    scale.value = 1;
    color.value = '#ffffff';
  });
  return controls;
}

function relatedCatalogEntries(catalog, entry) {
  const links = [];
  if (catalog === 'species-full' && /^[1-9]\d*$/.test(entry.parent_id)) {
    links.push({ catalog, id: `gbif_${entry.parent_id}`, action: 'Inspect parent taxon' });
  }
  if (catalog === 'fields' && entry.quanta_id) {
    links.push({ catalog: 'particles', id: entry.quanta_id, action: 'Inspect field quantum' });
  }
  if (catalog === 'particles' && entry.antiparticle_id && entry.antiparticle_id !== entry.id) {
    links.push({ catalog, id: entry.antiparticle_id, action: 'Inspect antiparticle' });
  }
  if (catalog === 'cell-types') {
    for (const parent of entry.parents || []) {
      if (parent.catalog === catalog && parent.relation === 'is_a') {
        links.push({ catalog, id: parent.id, action: `Inspect parent type ${parent.id}` });
      }
    }
  }
  const symbol = catalog === 'isotopes' ? ELEMENT_SYMBOLS[entry.Z - 1] : null;
  if (symbol === entry.element && symbol) {
    links.push({ catalog: 'elements', id: symbol.toLowerCase(), action: 'Inspect element' });
  }
  return links;
}

function inspectorButton(label, action) {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'secondary';
  button.textContent = label;
  button.addEventListener('click', action);
  return button;
}

async function renderInspector(reference) {
  const group = reference ? null : selected;
  if (!group && !reference) {
    const heading = document.createElement('h3');
    heading.textContent = 'Nothing selected';
    inspectorEl.replaceChildren(heading);
    return;
  }
  const { type, catalog, id, label } = reference || group.userData.entity;
  const heading = document.createElement('h3');
  heading.textContent = label || id;
  const kind = document.createElement('div');
  kind.className = 'kind';
  kind.textContent = `${catalog}/${id}`;
  const list = document.createElement('dl');
  const footer = document.createElement('div');
  if (group) footer.id = 'telemetry';
  const status = document.createElement('div');
  status.className = 'status';
  status.setAttribute('role', 'status');
  inspectorEl.replaceChildren(heading, kind, status, list, footer);
  if (reference) {
    footer.className = 'visual-controls';
    footer.append(inspectorButton('Back to selected asset', () => renderInspector()));
  } else if (group.userData.appearance) {
    appendProperty(list, 'Mode', 'Display only. Visual edits leave catalog properties unchanged.');
    appendProperty(list, 'Asset', group.userData.visualDescription);
    inspectorEl.insertBefore(visualControls(group), footer);
  }
  status.textContent = 'Loading catalog entry…';
  let record;
  try {
    record = group?.userData.catalogRecord || await getEntry(catalog, id);
  } catch (error) {
    if (status.isConnected) status.textContent = error.message;
    return;
  }
  if (!status.isConnected) return;
  status.textContent = '';
  const { entry, meta } = record;
  if (reference) {
    heading.textContent = entryName(entry);
    footer.prepend(inspectorButton('Place this entry', () => {
      armPlacement({ catalog, id });
      status.textContent = 'Click the ground to place this entry.';
    }));
  }
  for (const key of FIELD_ORDER[type] || Object.keys(entry)) {
    if (Object.hasOwn(entry, key)) appendProperty(list, key, entry[key], meta?.units?.[key]);
  }
  if (group && !group.userData.appearance) {
    for (const [key, value] of derivedLines(type, entry)) appendProperty(list, key, value);
  }
  if (meta?.source) appendProperty(list, 'Catalog source', meta.source);
  if (meta?.retrieved) appendProperty(list, 'Snapshot retrieved', meta.retrieved);
  if (meta?.license) appendProperty(list, 'License', meta.license);

  const links = relatedCatalogEntries(catalog, entry);
  if (links.length) {
    const navigation = document.createElement('div');
    navigation.className = 'visual-controls';
    for (const link of links) navigation.append(inspectorButton(link.action, () => renderInspector(link)));
    inspectorEl.insertBefore(navigation, footer);
  }
  const details = document.createElement('details');
  const summary = document.createElement('summary');
  summary.textContent = 'Raw catalog entry';
  const raw = document.createElement('pre');
  raw.textContent = JSON.stringify(entry, null, 2);
  details.append(summary, raw);
  inspectorEl.insertBefore(details, footer);
}

function select(group) {
  selected = group || null;
  ring.visible = !!group;
  if (group) ring.scale.setScalar(group.userData.entity.ringRadius * group.scale.x);
  renderInspector();
}
const logEl = document.getElementById('eventlog');
function logEvent(message) {
  const time = (performance.now() / 1000).toFixed(1);
  const event = document.createElement('div');
  event.textContent = `[${time}s] ${message}`;
  logEl.prepend(event);
  while (logEl.childElementCount > 8) logEl.lastElementChild.remove();
}
function telemetryText() {
  if (!selected) return '';
  const { type } = selected.userData.entity;
  const sim = selected.userData.sim;
  if (!sim) return '';
  if (type === 'elephant') {
    const ev = sim.lastImpact ? `\nlast impact: ${sim.lastImpact.speed.toFixed(2)} m/s, mean stopping force ${sim.lastImpact.force.toLocaleString(undefined, { maximumFractionDigits: 0 })} N (${sim.lastImpact.multiple.toFixed(2)}× weight)` : '';
    return `LIVE TELEMETRY\nstate: ${sim.supported ? 'supported (walking)' : 'AIRBORNE (falling)'}\nspeed: ${sim.speed.toFixed(2)} m/s\nhip height above ground: ${sim.heightAbove.toFixed(2)} m\ndistance travelled: ${sim.dist.toFixed(1)} m${ev}`;
  }
  if (type === 'electron') {
    return fieldOn
      ? `LIVE (E-field ON, slow-motion ×~5e7, visual ×30)\nreal elapsed: ${sim.realTns.toFixed(1)} ns\nreal displacement: ${sim.disp.toFixed(4)} m\nreal speed: ${sim.speed.toExponential(2)} m/s`
      : 'LIVE\nE-field off — electron drifting\n(toggle E-field in the top bar)';
  }
  return '';
}

// ---------- interaction: orbit vs click-select, click/drag placement
const raycaster = new THREE.Raycaster();
const pointer = new THREE.Vector2();
function ndcFromEvent(ev) {
  const r = renderer.domElement.getBoundingClientRect();
  pointer.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
  raycaster.setFromCamera(pointer, camera);
}
function pickEntity(ev) {
  ndcFromEvent(ev);
  const hits = raycaster.intersectObjects(entitiesRoot.children, true);
  for (const h of hits) {
    let o = h.object;
    while (o && !o.userData.entity) o = o.parent;
    if (o) return o;
  }
  return null;
}
function pickTerrain(ev) {
  ndcFromEvent(ev);
  const hits = raycaster.intersectObject(terrainMesh);
  return hits.length ? hits[0].point : null;
}
const catalogDragType = 'application/x-worldsim-catalog-entry';
const catalogStatus = document.getElementById('catStatus');
let placement = null;
let downPos = null, downTime = 0;

function armPlacement(next) {
  placement = next;
  document.querySelectorAll('.pal-item').forEach((item) => item.classList.toggle('active', item.dataset.type === next?.type));
  document.querySelectorAll('#catResults button').forEach((item) => item.setAttribute('aria-pressed', String(item === next?.button)));
  catalogStatus.textContent = next?.catalog ? 'Click the ground to place this result.' : '';
}

async function placeCatalogResult(catalog, id, point) {
  catalogStatus.textContent = 'Preparing asset…';
  try {
    await spawnGeneric(catalog, id, point);
    catalogStatus.textContent = 'Placed in scene.';
  } catch (error) {
    catalogStatus.textContent = error.message;
  }
}

renderer.domElement.addEventListener('pointerdown', (ev) => { downPos = [ev.clientX, ev.clientY]; downTime = performance.now(); });
renderer.domElement.addEventListener('pointerup', (ev) => {
  if (!downPos) return;
  const moved = Math.hypot(ev.clientX - downPos[0], ev.clientY - downPos[1]);
  downPos = null;
  if (moved > 6 || performance.now() - downTime > 600) return;
  if (placement) {
    const point = pickTerrain(ev);
    if (!point) return;
    const { type, catalog, id } = placement;
    armPlacement(null);
    if (catalog) placeCatalogResult(catalog, id, point);
    else spawn(type, point);
    return;
  }
  select(pickEntity(ev));
});
document.querySelectorAll('.pal-item').forEach((el) => {
  const type = el.dataset.type;
  el.addEventListener('click', () => armPlacement(placement?.type === type ? null : { type }));
  el.addEventListener('dragstart', (ev) => {
    ev.dataTransfer.setData('text/plain', type);
    ev.dataTransfer.effectAllowed = 'copy';
  });
});
app.addEventListener('dragover', (ev) => ev.preventDefault());
app.addEventListener('drop', (ev) => {
  ev.preventDefault();
  const point = pickTerrain(ev);
  if (!point) return;
  const catalogEntry = ev.dataTransfer.getData(catalogDragType);
  if (catalogEntry) {
    try {
      const { catalog, id } = JSON.parse(catalogEntry);
      armPlacement(null);
      placeCatalogResult(catalog, id, point);
    } catch (error) {
      catalogStatus.textContent = error.message;
    }
    return;
  }
  const type = ev.dataTransfer.getData('text/plain');
  if (Object.hasOwn(TYPE_INFO, type)) {
    armPlacement(null);
    spawn(type, point);
  }
});
document.getElementById('demoBtn').addEventListener('click', () => {
  const g = spawn('elephant', new THREE.Vector3(-8, 0, 0));
  logEvent('demo elephant walking toward the ledge (x=10)…');
});
document.getElementById('fieldToggle').addEventListener('change', (ev) => {
  fieldOn = ev.target.checked;
  logEvent(fieldOn ? 'electric field ON (1000 V/m): electrons accelerate at a=qE/m=1.76e14 m/s² (shown slowed)' : 'electric field off');
  renderInspector();
});
document.getElementById('higgsToggle').addEventListener('change', (ev) => {
  higgsPoints.visible = ev.target.checked;
});
document.getElementById('resetCam').addEventListener('click', () => {
  camera.position.copy(CAM_HOME);
  controls.target.copy(TARGET_HOME);
});

// ---------- physics agents (mirror worldsim/scene.py)
// Planted-foot gait: stance feet are stationary on the terrain (zero-slip by
// construction: theta = asin(sin(A)*(1-2s)) gives linear foot travel relative
// to the body at body speed), swing legs compress (knee-lift illusion), body
// height/pitch are derived from the supporting legs, and losing all support
// (ledge) transitions to ballistic flight with pitch dynamics. This replaces
// the v0.3 sliding leg-swing animation. Lateral-sequence footfalls (elephant
// walk): HL -> FL -> HR -> FR, duty factor 0.72.
const GAIT = { A: 0.30, duty: 0.72, offsets: [0.25, 0.75, 0.0, 0.5] }; // FL FR HL HR
const fract = (x) => x - Math.floor(x);
function updateElephant(group, dt, tNow) {
  const sim = group.userData.sim;
  const parts = group.userData.parts;
  const pos = group.position; // outer group origin: ground level under body centre
  const L = sim.legLength, A = GAIT.A, duty = GAIT.duty;
  const legs = parts.legs;
  const thetas = [0, 0, 0, 0], scales = [1, 1, 1, 1];

  if (sim.supported) {
    const targetVx = sim.heading * 1.4;
    const maxDv = 0.5 * G * dt; // friction limit mu=0.5 (grassland_turf)
    sim.vx += Math.max(-maxDv, Math.min(maxDv, targetVx - sim.vx));
    const dx = sim.vx * dt;
    pos.x += dx;
    sim.dist += Math.abs(dx);
    if (pos.x > 52 && sim.heading > 0) { sim.heading = -1; group.rotation.y = Math.PI; }
    if (pos.x < -52 && sim.heading < 0) { sim.heading = 1; group.rotation.y = 0; }
    const stride = 2 * L * Math.sin(A);
    sim.cycle = fract(sim.cycle + (Math.abs(sim.vx) * duty / stride) * dt);

    // per-leg gait angles
    for (let i = 0; i < 4; i++) {
      const u = fract(sim.cycle + GAIT.offsets[i]);
      if (u < duty) {
        const s = u / duty;
        thetas[i] = Math.asin(Math.sin(A) * (1 - 2 * s)); // linear, zero-slip stance
        scales[i] = 1;
      } else {
        const s = (u - duty) / (1 - duty);
        const smooth = s * s * (3 - 2 * s);
        thetas[i] = Math.asin(Math.sin(A) * (-1 + 2 * smooth));
        scales[i] = 1 - 0.18 * Math.sin(Math.PI * s); // knee lift
      }
    }
    // support analysis: which stance legs still reach terrain (within 0.35 m extension)?
    const hipY = pos.y + L;
    const supported = [];
    for (let i = 0; i < 4; i++) {
      const u = fract(sim.cycle + GAIT.offsets[i]);
      if (u >= duty) continue; // swing legs carry no load
      const [hx] = sim.hipOffsets[i];
      const footX = pos.x + sim.heading * (hx + L * Math.sin(thetas[i]));
      const needHipY = terrainHeight(footX) + L * Math.cos(thetas[i]);
      // supported if terrain is no more than 0.35 m below the nominal foot reach
      if (needHipY >= hipY - 0.35) supported.push({ i, needHipY, front: hx > 0 });
    }
    if (supported.length === 0) {
      sim.supported = false;
      sim.vy = 0;
      sim.pitchVel = -0.45; // nose drops as front support is lost
      logEvent(`elephant left ground at ledge x=${pos.x.toFixed(1)} — falling`);
      if (selected === group) renderInspector();
    } else {
      const targetHipY = supported.reduce((a, s2) => a + s2.needHipY, 0) / supported.length;
      const targetY = targetHipY - L - sim.crouch * 0.4;
      pos.y += (targetY - pos.y) * (1 - Math.exp(-dt * 10));
      const front = supported.filter((s2) => s2.front), back = supported.filter((s2) => !s2.front);
      let pitchT = sim.pitch;
      if (front.length && back.length) {
        const fY = front.reduce((a, s2) => a + s2.needHipY, 0) / front.length;
        const bY = back.reduce((a, s2) => a + s2.needHipY, 0) / back.length;
        const wb = Math.abs(sim.hipOffsets[0][0] - sim.hipOffsets[2][0]) || 2;
        pitchT = Math.atan2(fY - bY, wb) * sim.heading;
      } else if (!front.length) pitchT = -0.30 * sim.heading;
      else if (!back.length) pitchT = 0.15 * sim.heading;
      sim.pitch += (pitchT - sim.pitch) * (1 - Math.exp(-dt * 6));
      sim.crouch *= Math.exp(-dt / 0.5);
    }
    sim.speed = Math.abs(sim.vx);
  }

  if (!sim.supported) {
    sim.vy -= G * dt;
    pos.x += sim.vx * dt;
    pos.y += sim.vy * dt;
    sim.pitch += sim.pitchVel * dt;
    sim.pitchVel *= Math.exp(-dt * 0.4);
    sim.speed = Math.hypot(sim.vx, sim.vy);
    const tuck = [0.18, 0.18, -0.12, -0.12];
    for (let i = 0; i < 4; i++) { thetas[i] += (tuck[i] - thetas[i]) * Math.min(1, dt * 6); scales[i] = 0.88; }
    const ng = terrainHeight(pos.x);
    if (pos.y <= ng) {
      const v = Math.abs(sim.vy);
      const weight = sim.mass * G;
      const meanForce = weight + (sim.mass * v * v) / (2 * 0.45); // leg flex 0.35 m + soil 0.10 m (declared)
      sim.lastImpact = { speed: v, force: meanForce, multiple: meanForce / weight };
      sim.crouch = Math.min(0.4, (meanForce / 0.385) / 800000);
      pos.y = ng;
      sim.vy = 0; sim.vx *= 0.4; sim.supported = true;
      sim.pitchVel = (sim.pitchVel || 0) * 0.2 - 0.3 * sim.heading;
      logEvent(`elephant IMPACT ${v.toFixed(2)} m/s — mean stopping force ${Math.round(meanForce).toLocaleString()} N (${(meanForce / weight).toFixed(2)}× weight)`);
      if (selected === group) renderInspector();
    }
  }

  sim.heightAbove = Math.max(0, pos.y - terrainHeight(pos.x));
  for (let i = 0; i < 4; i++) {
    if (!legs[i]) continue;
    legs[i].rotation.z = thetas[i];
    legs[i].scale.y = scales[i] * (1 - (sim.supported ? sim.crouch / (2 * L) : 0));
  }
  parts.inner.rotation.z = sim.pitch;
  parts.inner.position.y = sim.supported ? Math.abs(Math.sin(sim.cycle * Math.PI * 2)) * 0.03 : 0;
  const proc = group.userData.procParts;
  if (proc?.tail) proc.tail.rotation.z = Math.sin(tNow * 2.1) * 0.35;
  if (proc?.head) proc.head.rotation.z = Math.sin(tNow * 0.9) * 0.05;
}

function updateElectron(group, dt, tNow) {
  const sim = group.userData.sim;
  const parts = group.userData.parts;
  sim.t += dt;
  parts.halo.rotation.y += dt * 0.8;
  parts.ringMesh.rotation.z += dt * 1.7;
  parts.ringMesh.rotation.x += dt * 0.9;
  const s = 1 + 0.15 * Math.sin(tNow * 6);
  parts.core.scale.setScalar(s);
  if (fieldOn) {
    const cycle = (sim.t % 1.2) / 1.2;             // visual loop
    const realT = cycle * 20e-9;                    // 0..20 ns of real time
    const realDisp = 0.5 * ELECTRON_A_AT_1000VM * realT * realT;
    sim.realTns = realT * 1e9;
    sim.disp = realDisp;
    sim.speed = ELECTRON_A_AT_1000VM * realT;
    group.position.y = sim.base.y - realDisp * 30;  // visual ×30, declared
    group.position.x = sim.base.x;
  } else {
    sim.speed = 0; sim.disp = 0; sim.realTns = 0;
    group.position.y = sim.base.y + 0.12 * Math.sin(tNow * 1.3);
  }
}
function bodyCenter(b) {
  const p = b.group.position;
  return { x: p.x, y: p.y + b.centerOff, z: p.z };
}
function stepPhysics(dt) {
  // sync kinematic (elephant) velocities from the gait sim
  for (const b of physicsBodies) {
    if (b.kinematic) {
      const s = b.group.userData.sim;
      b.vel.x = s ? s.vx : 0;
      b.vel.y = s && !s.supported ? (s.vy || 0) : 0;
      b.vel.z = 0;
    }
  }
  // integrate dynamic bodies: gravity, ground contact, bounce, friction
  for (const b of physicsBodies) {
    if (b.kinematic || b.invMass === 0) continue;
    const pos = b.group.position;
    b.vel.y -= G * dt;
    pos.x += b.vel.x * dt;
    pos.y += b.vel.y * dt;
    pos.z += b.vel.z * dt;
    const ground = terrainHeight(pos.x);
    if (pos.y < ground) {
      pos.y = ground;
      if (b.vel.y < 0) {
        const impact = -b.vel.y;
        if (impact > 1.2) {
          b.vel.y = impact * b.rest;
          b.bounces++;
          if (b.type === 'rock' && b.bounces === 1) {
            logEvent(`rock impact ${impact.toFixed(2)} m/s (restitution ${b.rest} declared)`);
            if (b.group.userData.sim) b.group.userData.sim.bounces = b.bounces;
          }
        } else {
          b.vel.y = 0;
        }
      }
      const fr = Math.exp(-4 * dt); // ground friction damping
      b.vel.x *= fr; b.vel.z *= fr;
      if (Math.abs(b.vel.x) < 0.02) b.vel.x = 0;
      if (Math.abs(b.vel.z) < 0.02) b.vel.z = 0;
    }
  }
  // pairwise sphere collisions: positional separation + momentum impulse
  for (let i = 0; i < physicsBodies.length; i++) {
    for (let j = i + 1; j < physicsBodies.length; j++) {
      const a = physicsBodies[i], b = physicsBodies[j];
      const totalInv = a.invMass + b.invMass;
      if (totalInv === 0) continue;
      const ca = bodyCenter(a), cb = bodyCenter(b);
      const dx = cb.x - ca.x, dy = cb.y - ca.y, dz = cb.z - ca.z;
      const minDist = a.r + b.r;
      const dist2 = dx * dx + dy * dy + dz * dz;
      if (dist2 >= minDist * minDist || dist2 < 1e-12) continue;
      const dist = Math.sqrt(dist2);
      const nx = dx / dist, ny = dy / dist, nz = dz / dist;
      const pen = Math.min(minDist - dist, 0.08); // capped: overlapping spawns separate gradually, never explosively
      for (const [body, sign] of [[a, -1], [b, 1]]) {
        const p = body.group.position;
        const w = body.invMass / totalInv;
        p.x += sign * nx * pen * w;
        p.y += sign * ny * pen * w;
        p.z += sign * nz * pen * w;
      }
      const relVel = (b.vel.x - a.vel.x) * nx + (b.vel.y - a.vel.y) * ny + (b.vel.z - a.vel.z) * nz;
      if (relVel < 0) {
        const e = Math.min(a.rest, b.rest);
        const impulse = -(1 + e) * relVel / totalInv;
        a.vel.x -= nx * impulse * a.invMass; a.vel.y -= ny * impulse * a.invMass; a.vel.z -= nz * impulse * a.invMass;
        b.vel.x += nx * impulse * b.invMass; b.vel.y += ny * impulse * b.invMass; b.vel.z += nz * impulse * b.invMass;
        if ((a.type === 'rock' || b.type === 'rock') && -relVel > 0.5) {
          logEvent(`collision ${a.type} x ${b.type} (closing speed ${(-relVel).toFixed(2)} m/s)`);
        }
      }
    }
  }
  // post-collision ground clamp for dynamic bodies
  for (const b of physicsBodies) {
    if (b.kinematic || b.invMass === 0) continue;
    const p = b.group.position;
    const g = terrainHeight(p.x);
    if (p.y < g) {
      p.y = g;
      if (b.vel.y < 0) b.vel.y = 0;
    }
  }
}
function updateProton(group, dt, tNow) {
  const sim = group.userData.sim;
  const { quarks } = group.userData.parts;
  quarks.forEach((q, i) => {
    const a = tNow * 1.8 + (i * Math.PI * 2) / 3;
    q.position.set(Math.cos(a) * 0.3, Math.sin(a * 1.3) * 0.14, Math.sin(a) * 0.3);
  });
  group.position.y = sim.base.y + 0.1 * Math.sin(tNow * 1.6);
  group.rotation.y += dt * 0.4;
}

// ---------- generic catalog spawner: every catalogued thing gets a
// data-driven visual generated from its real catalog entry (real GLB
// assets above take precedence for their types). Visual sizes are
// enlarged representations -- the inspector always shows real values.
const ELEMENT_SYMBOLS = ("H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn " +
  "Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy " +
  "Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr " +
  "Rf Db Sg Bh Hs Mt Ds Rg Cn Nh Fl Mc Lv Ts Og").split(' ');
const ELEMENT_COLORS = { H: 0xffffff, C: 0x666666, N: 0x3050f8, O: 0xff0d0d, S: 0xffff30, P: 0xff8000,
  F: 0x90e050, Cl: 0x1ff01f, Br: 0xa62929, I: 0x940094, Fe: 0xe06633, Zn: 0x7d80b0, Cu: 0xc88062,
  Na: 0xab5cf2, K: 0x8f4cf2, Ca: 0x3dff00, Mg: 0x8dff00, Al: 0xbfc2c7, Si: 0xf0c8a0 };
function elColor(sym) { return new THREE.Color(ELEMENT_COLORS[sym] ?? 0xcccccc); }
function fibPoints(n, R) {
  const pts = [];
  const golden = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < n; i++) {
    const y = 1 - (i / Math.max(1, n - 1)) * 2;
    const rad = Math.sqrt(Math.max(0, 1 - y * y));
    const th = golden * i;
    const rr = R * Math.cbrt((i + 0.5) / n);
    pts.push(new THREE.Vector3(Math.cos(th) * rad * rr, y * rr, Math.sin(th) * rad * rr));
  }
  return pts;
}
function buildNucleus(entry) {
  const g = new THREE.Group();
  const total = entry.Z + entry.N;
  const R = 0.45, rEach = Math.max(0.03, R * Math.cbrt(2 / total));
  const pts = fibPoints(total, R);
  const pMat = new THREE.MeshStandardMaterial({ color: 0xe74c3c, roughness: 0.5 });
  const nMat = new THREE.MeshStandardMaterial({ color: 0xb8bec4, roughness: 0.6 });
  for (let i = 0; i < total; i++) {
    const m = new THREE.Mesh(new THREE.SphereGeometry(rEach, 10, 8), i < entry.Z ? pMat : nMat);
    m.position.copy(pts[i]);
    g.add(m);
  }
  return g;
}
function buildElementAtom(entry) {
  const g = new THREE.Group();
  g.add(sph(0.35, new THREE.MeshStandardMaterial({ color: 0x9ea9bb, roughness: 0.6 })));
  const shells = entry.shells || [];
  shells.forEach((count, sIdx) => {
    const R = 0.65 + sIdx * 0.3;
    const ringMesh = new THREE.Mesh(new THREE.TorusGeometry(R, 0.012, 6, 64),
      new THREE.MeshBasicMaterial({ color: 0x88bbff, transparent: true, opacity: 0.55 }));
    ringMesh.rotation.x = Math.PI / 2;
    g.add(ringMesh);
    const eMat = new THREE.MeshStandardMaterial({ color: 0x66d9ff, emissive: 0x2266aa, emissiveIntensity: 1.2 });
    for (let i = 0; i < count; i++) {
      const a = (i / count) * Math.PI * 2;
      const e = new THREE.Mesh(new THREE.SphereGeometry(0.045, 8, 6), eMat);
      e.position.set(Math.cos(a) * R, 0, Math.sin(a) * R);
      g.add(e);
    }
  });
  return g;
}
async function buildCompound(entry) {
  const g = new THREE.Group();
  const scale = 0.22; // Angstrom -> metres (declared visual scale)
  try {
    const r = await fetch(`https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/${entry.cid}/JSON?record_type=3d`, { signal: AbortSignal.timeout(6000) });
    if (!r.ok) throw new Error('3d fetch ' + r.status);
    const pc = (await r.json()).PC_Compounds[0];
    const elems = pc.atoms.element;
    const conf = pc.coords[0].conformers[0];
    const bonds = pc.bonds || { aid1: [], aid2: [], order: [] };
    const pos = elems.map((_, i) => new THREE.Vector3(conf.x[i] * scale, conf.y[i] * scale, conf.z[i] * scale));
    const cen = new THREE.Vector3();
    pos.forEach((p) => cen.add(p)); cen.multiplyScalar(1 / pos.length);
    const radii = { 1: 0.07, 6: 0.1, 7: 0.1, 8: 0.09 };
    elems.forEach((zNum, i) => {
      const sym = ELEMENT_SYMBOLS[Math.min(118, Math.max(1, zNum)) - 1];
      const m = new THREE.Mesh(new THREE.SphereGeometry(radii[zNum] || 0.11, 14, 10),
        new THREE.MeshStandardMaterial({ color: elColor(sym), roughness: 0.45 }));
      m.position.copy(pos[i]).sub(cen);
      g.add(m);
    });
    const aids = pc.atoms.aid;
    const idxByAid = new Map(aids.map((a, i) => [a, i]));
    const bondMat = new THREE.MeshStandardMaterial({ color: 0x999999, roughness: 0.6 });
    (bonds.aid1 || []).forEach((a1, bi) => {
      const p1 = pos[idxByAid.get(a1)].clone().sub(cen);
      const p2 = pos[idxByAid.get(bonds.aid2[bi])].clone().sub(cen);
      const dir = p2.clone().sub(p1);
      const len = dir.length();
      if (!len) return;
      const cyl = new THREE.Mesh(new THREE.CylinderGeometry(0.022, 0.022, len, 6), bondMat);
      cyl.position.copy(p1).add(p2).multiplyScalar(0.5);
      cyl.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.normalize());
      g.add(cyl);
    });
    g.userData.visualDescription = 'Computed PubChem 3D conformer, enlarged.';
    return g;
  } catch {
    const glyph = compositionGlyph(entry.molecular_formula);
    glyph.userData.visualDescription = 'Composition glyph. PubChem 3D conformer unavailable.';
    return glyph;
  }
}
function buildExoplanet(entry) {
  const g = new THREE.Group();
  const rE = entry.radius_earth || 1;
  const visR = Math.max(0.3, Math.min(2.2, 0.22 * rE));
  const t = Math.max(0, Math.min(1, ((entry.equilibrium_temp_k || 250) - 100) / 1600));
  const col = new THREE.Color(0x4a90d9).lerp(new THREE.Color(0xff8830), t);
  const planet = new THREE.Mesh(new THREE.SphereGeometry(visR, 28, 20),
    new THREE.MeshStandardMaterial({ color: col, roughness: 0.85 }));
  g.add(planet);
  const halo = new THREE.Mesh(new THREE.SphereGeometry(visR * 1.12, 24, 16),
    new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: 0.18 }));
  g.add(halo);
  if (entry.id === 'saturn') {
    const ringMesh = new THREE.Mesh(new THREE.TorusGeometry(visR * 1.7, visR * 0.08, 8, 48),
      new THREE.MeshBasicMaterial({ color: 0xd8c9a3, transparent: true, opacity: 0.7 }));
    ringMesh.rotation.x = Math.PI / 2.4;
    g.add(ringMesh);
  }
  return g;
}
function buildCrystal(entry) {
  const g = new THREE.Group();
  const lat = entry.lattice_vectors_angstrom || [[1, 0, 0], [0, 1, 0], [0, 0, 1]];
  const vecs = lat.map((r) => new THREE.Vector3(r[0], r[1], r[2]));
  const maxLen = Math.max(...vecs.map((v) => v.length()), 0.001);
  const s = 1.6 / maxLen;
  const scaled = vecs.map((v) => v.clone().multiplyScalar(s));
  const corners = [new THREE.Vector3()];
  for (let i = 0; i < 3; i++) corners.push(scaled[i].clone());
  corners.push(scaled[0].clone().add(scaled[1]));
  corners.push(scaled[0].clone().add(scaled[2]));
  corners.push(scaled[1].clone().add(scaled[2]));
  corners.push(scaled[0].clone().add(scaled[1]).add(scaled[2]));
  const edges = [[0, 1], [0, 2], [0, 3], [1, 4], [1, 5], [2, 4], [2, 6], [3, 5], [3, 6], [4, 7], [5, 7], [6, 7]];
  const linePts = [];
  for (const [a, b] of edges) { linePts.push(corners[a], corners[b]); }
  const lineGeo = new THREE.BufferGeometry().setFromPoints(linePts);
  g.add(new THREE.LineSegments(lineGeo, new THREE.LineBasicMaterial({ color: 0xaaaaaa })));
  const sites = entry.cartesian_site_positions_angstrom || [];
  const species = entry.species_at_sites || [];
  sites.forEach((p, i) => {
    const sym = (species[i] || '').replace(/[^A-Za-z]/g, '').slice(0, 2);
    const m = new THREE.Mesh(new THREE.SphereGeometry(0.07, 10, 8),
      new THREE.MeshStandardMaterial({ color: elColor(sym), roughness: 0.5 }));
    m.position.set(p[0] * s, p[1] * s, p[2] * s);
    g.add(m);
  });
  g.position.y = 0.2;
  return g;
}
function buildMaterialGeneric(entry) {
  const g = new THREE.Group();
  const id = (entry.id || '') + ' ' + (entry.name || '').toLowerCase();
  if (/wood|bamboo|balsa|mahogany|walnut|pine/.test(id)) {
    const log = new THREE.Mesh(new THREE.CylinderGeometry(0.32, 0.36, 1.7, 14),
      new THREE.MeshStandardMaterial({ color: 0x8a5a33, roughness: 0.95 }));
    log.rotation.z = Math.PI / 2;
    log.position.y = 0.36;
    g.add(log);
    for (const sx of [-0.86, 0.86]) {
      const end = new THREE.Mesh(new THREE.CircleGeometry(0.3, 20),
        new THREE.MeshStandardMaterial({ color: 0xd9b380, roughness: 0.9 }));
      end.position.set(sx, 0.36, 0);
      end.rotation.y = sx > 0 ? Math.PI / 2 : -Math.PI / 2;
      g.add(end);
    }
  } else if (/plastic|poly|pvc|pet_|nylon|ptfe|silicone|polystyrene|polycarbonate/.test(id)) {
    const hue = (id.split('').reduce((a, c) => a + c.charCodeAt(0), 0) % 360) / 360;
    const slab = new THREE.Mesh(new THREE.BoxGeometry(1.25, 0.45, 0.85),
      new THREE.MeshStandardMaterial({ color: new THREE.Color().setHSL(hue, 0.55, 0.5), roughness: 0.35 }));
    slab.position.y = 0.24;
    g.add(slab);
  } else if (entry.thermal_conductivity_w_m_k > 50 || /steel|titanium|zinc|lead|nickel|chromium|silver|gold|platinum|tungsten|iron|copper|aluminium/.test(id)) {
    const colHex = /gold/.test(id) ? 0xd4af37 : /copper/.test(id) ? 0xb87333 : /silver|aluminium/.test(id) ? 0xd8dce2 : 0x9aa0a6;
    const ingot = new THREE.Mesh(new THREE.BoxGeometry(1.35, 0.42, 0.65),
      new THREE.MeshStandardMaterial({ color: colHex, metalness: 0.95, roughness: 0.32 }));
    ingot.position.y = 0.22;
    g.add(ingot);
  } else {
    const rock = new THREE.Mesh(new THREE.DodecahedronGeometry(0.55, 0),
      new THREE.MeshStandardMaterial({ color: 0x9a958c, roughness: 0.95, flatShading: true }));
    rock.scale.y = 0.7;
    rock.position.y = 0.35;
    g.add(rock);
  }
  return g;
}
function buildCell(entry) {
  const g = new THREE.Group();
  const maxD = (entry.diameter_um_range || [20, 20])[1];
  const R = Math.max(0.28, Math.min(1.1, maxD * 0.02));
  const membrane = new THREE.Mesh(new THREE.SphereGeometry(R, 24, 18),
    new THREE.MeshStandardMaterial({ color: entry.cell_wall ? 0x7fae5a : 0xe8a0a0, transparent: true, opacity: 0.35, roughness: 0.4 }));
  membrane.position.y = R;
  g.add(membrane);
  if (entry.cell_wall) {
    const wall = new THREE.Mesh(new THREE.SphereGeometry(R * 1.07, 18, 12),
      new THREE.MeshBasicMaterial({ color: 0x5d8a3c, wireframe: true, transparent: true, opacity: 0.5 }));
    wall.position.y = R;
    g.add(wall);
  }
  if (entry.id === 'red_blood_cell') {
    membrane.material.opacity = 0.95;
    membrane.material.color.set(0xc0392b);
    membrane.scale.y = 0.35;
    membrane.position.y = R * 0.35;
    return g;
  }
  if (entry.nucleus) {
    const nuc = new THREE.Mesh(new THREE.SphereGeometry(R * 0.34, 16, 12),
      new THREE.MeshStandardMaterial({ color: 0x7d4fa6, roughness: 0.5 }));
    nuc.position.set(R * 0.15, R * 1.05, 0);
    g.add(nuc);
  }
  const organelles = (entry.organelles || []).filter((o) =>
    !['nucleus', 'plasma_membrane', 'cell_wall'].includes(o));
  const pts = fibPoints(Math.max(1, organelles.length), R * 0.72);
  organelles.forEach((name, i) => {
    let col = 0xd98a9a, r = R * 0.17, sy = 1;
    if (/mitochondria/.test(name)) { col = 0xe67e22; sy = 0.65; }
    else if (/chloroplast/.test(name)) { col = 0x2ecc71; sy = 0.5; }
    else if (/ribosome/.test(name)) { col = 0x88aaff; r = R * 0.06; }
    else if (/vacuole/.test(name)) { col = 0xcfe8ff; r = R * 0.4; }
    else if (/golgi/.test(name)) { col = 0xf39c6a; }
    else if (/lysosome|peroxisome|granule/.test(name)) { col = 0xf1c40f; r = R * 0.1; }
    else if (/nucleoid/.test(name)) { col = 0x7d4fa6; r = R * 0.3; }
    const m = new THREE.Mesh(new THREE.SphereGeometry(r, 12, 10),
      new THREE.MeshStandardMaterial({ color: col, roughness: 0.6, transparent: /vacuole/.test(name), opacity: /vacuole/.test(name) ? 0.5 : 1 }));
    m.position.copy(pts[i]); m.position.y += R;
    m.scale.set(1.4, sy, 1);
    g.add(m);
  });
  return g;
}
function buildProtein(entry) {
  const g = new THREE.Group();
  const aa = entry.amino_acid_count || 100;
  const structure = (entry.structure || '').toLowerCase();
  if (/fibrous|triple helix|helix|filament|network/.test(structure) || /collagen|elastin|keratin/.test(entry.id || '')) {
    const pts = [];
    const turns = Math.max(4, Math.min(40, aa / 25));
    for (let i = 0; i <= 120; i++) {
      const t = i / 120;
      const a = t * turns * Math.PI * 2;
      pts.push(new THREE.Vector3((t - 0.5) * 2.2, Math.cos(a) * 0.16, Math.sin(a) * 0.16));
    }
    const tube = new THREE.Mesh(
      new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 160, 0.055, 8),
      new THREE.MeshStandardMaterial({ color: 0xd98a4a, roughness: 0.6 }));
    tube.position.y = 0.3;
    g.add(tube);
    return g;
  }
  const beads = Math.min(220, Math.max(12, aa));
  const R = Math.max(0.3, Math.min(1.1, 0.35 * Math.cbrt(entry.mass_kda || 50)));
  const pts = fibPoints(beads, R);
  const cA = new THREE.Color(0x2a9d8f), cB = new THREE.Color(0xe76f51);
  for (let i = 0; i < beads; i++) {
    const m = new THREE.Mesh(new THREE.SphereGeometry(0.055, 8, 6),
      new THREE.MeshStandardMaterial({ color: i % 7 < 3 ? cA : cB, roughness: 0.55 }));
    m.position.copy(pts[i]); m.position.y += R;
    g.add(m);
  }
  return g;
}
function entryName(entry) {
  return entry.name || entry.common_name || entry.canonical_name || entry.scientific_name ||
    entry.chemical_formula_reduced || entry.molecular_formula || entry.id;
}

function compositionGlyph(formula) {
  const group = new THREE.Group();
  const atoms = [];
  for (const [, symbol, count] of (formula || '').matchAll(/([A-Z][a-z]?)(\d*)/g)) {
    if (!ELEMENT_SYMBOLS.includes(symbol)) continue;
    const displayedCount = Math.min(Number(count || 1), 128 - atoms.length);
    for (let i = 0; i < displayedCount; i++) atoms.push(symbol);
  }
  const points = fibPoints(atoms.length, 0.4);
  atoms.forEach((symbol, i) => {
    const mesh = new THREE.Mesh(new THREE.SphereGeometry(0.09, 10, 8),
      new THREE.MeshStandardMaterial({ color: elColor(symbol), roughness: 0.5 }));
    mesh.position.copy(points[i]);
    group.add(mesh);
  });
  return group.children.length ? group : buildCatalogGlyph('molecules', formula || 'Compound');
}

function buildCatalogGlyph(catalog, label) {
  const colors = {
    fields: 0xb18df1, particles: 0x7dc7ff, foods: 0xe9a46c, 'foods-sr-legacy': 0xe9a46c,
    compounds: 0x8db4e9, molecules: 0x8db4e9, organisms: 0x7eb89c, 'cell-types': 0x87bfbe,
    Animalia: 0xddae75, Plantae: 0x7eb89c, Fungi: 0xe59a69,
    Bacteria: 0x80b8a5, Archaea: 0xaf8dcf, Chromista: 0x8ec0d1,
  };
  const color = colors[catalog] || 0xa2adce;
  const group = new THREE.Group();
  group.add(new THREE.Mesh(new THREE.IcosahedronGeometry(0.42, 1),
    new THREE.MeshStandardMaterial({ color, roughness: 0.55, wireframe: catalog === 'fields' })));
  const text = textSprite(String(label).slice(0, 60), '#ffffff', 0.6);
  text.position.y = 0.75;
  group.add(text);
  return group;
}

const modelLoads = new Map();
async function catalogVisual(catalog, entry) {
  const featuredType = Object.keys(TYPE_INFO).find((type) => {
    const info = TYPE_INFO[type];
    return info.catalog === catalog && info.id === entry.id;
  });
  if (featuredType === 'elephant' && elephantTemplate) {
    return [elephantTemplate.root.clone(true), 'African elephant GLB, see asset credits.'];
  }
  if (MODEL_TYPES[featuredType]) {
    try {
      if (!modelTemplates[featuredType] && !modelLoads.has(featuredType)) {
        const load = loadModelTemplate(featuredType).finally(() => modelLoads.delete(featuredType));
        modelLoads.set(featuredType, load);
      }
      const model = modelTemplates[featuredType] || await modelLoads.get(featuredType);
      return [model.clone(true), 'Modeled asset, see asset credits.'];
    } catch (error) {
      console.warn('Using catalog visualization after model load failed', featuredType, error);
    }
  }

  if (catalog === 'particles' && entry.id === 'electron') return [buildElectron(), 'Symbolic electron glyph.'];
  if (catalog === 'particles' && entry.id === 'proton') {
    const group = buildProton();
    group.userData.parts.quarks.forEach((quark, index) => {
      const angle = index * Math.PI * 2 / 3;
      quark.position.set(0.3 * Math.cos(angle), 0, 0.3 * Math.sin(angle));
    });
    return [group, 'Illustrative valence-quark composition.'];
  }
  if (catalog === 'isotopes') return [buildNucleus(entry), 'Illustrative proton and neutron counts.'];
  if (catalog === 'elements') return [buildElementAtom(entry), 'Symbolic nucleus and catalog electron shell counts.'];
  if (catalog === 'compounds') {
    const group = await buildCompound(entry);
    return [group, group.userData.visualDescription];
  }
  if (catalog === 'molecules') return [compositionGlyph(entry.formula), 'Composition glyph. Atom positions and bonds are unspecified.'];
  if (catalog === 'exoplanets' || catalog === 'bodies') {
    const radiusEarth = catalog === 'bodies' ? entry.radius_m / 6371000 : entry.radius_earth;
    const group = buildExoplanet({ ...entry, radius_earth: radiusEarth,
      equilibrium_temp_k: entry.equilibrium_temp_k ?? entry.mean_temperature_k });
    return [group, 'Illustrative sphere with compressed size and temperature-based color.'];
  }
  if (catalog === 'materials-phases') return [buildCrystal(entry), 'Computed crystal unit cell, enlarged.'];
  if (catalog === 'materials') return [buildMaterialGeneric(entry), 'Representative material sample.'];
  if (catalog === 'cells') return [buildCell(entry), 'Cell type schematic.'];
  if (catalog === 'cell-types') return [buildCatalogGlyph(catalog, entryName(entry)), 'Cell ontology glyph.'];
  if (catalog === 'proteins') return [buildProtein(entry), 'Protein schematic.'];
  if (['species-full', 'species-skeleton', 'organisms'].includes(catalog)) {
    const kingdom = entry.kingdom || entry.taxonomy?.kingdom || entry.taxonomy?.domain;
    const glyph = buildCatalogGlyph(kingdom || 'organisms', entryName(entry));
    return [glyph, kingdom ? `Taxonomic glyph for ${kingdom}.` : 'Taxonomic glyph.'];
  }
  return [buildCatalogGlyph(catalog, entry.symbol || entryName(entry)), 'Catalog symbol.'];
}

function setAppearance(group, { scale, color }) {
  const appearance = group.userData.appearance;
  appearance.scale = scale;
  appearance.color = color || null;
  group.scale.setScalar(scale);
  if (group === selected) ring.scale.setScalar(group.userData.entity.ringRadius * scale);
  group.traverse((object) => {
    if (!object.material) return;
    if (color && !object.userData.originalMaterial) {
      object.userData.originalMaterial = object.material;
      object.material = Array.isArray(object.material)
        ? object.material.map((material) => material.clone())
        : object.material.clone();
    }
    const original = object.userData.originalMaterial;
    if (!original) return;
    if (Array.isArray(object.material)) {
      object.material.forEach((material, index) => {
        if (color) material.color?.set(color);
        else if (original[index].color) material.color?.copy(original[index].color);
      });
    } else if (color) object.material.color?.set(color);
    else if (original.color) object.material.color?.copy(original.color);
  });
}

async function prepareCatalogEntity(catalog, id) {
  const record = await getEntry(catalog, id);
  const [visual, description] = await catalogVisual(catalog, record.entry);
  const group = new THREE.Group();
  group.add(visual);
  shadowify(group);
  group.userData.catalogRecord = record;
  group.userData.visualDescription = description;
  group.userData.appearance = { scale: 1, color: null };
  return group;
}

function placeCatalogEntity(group, catalog, id, point, appearance) {
  group.position.copy(point);
  registerEntity(group, catalog, catalog, id, entryName(group.userData.catalogRecord.entry), 0.9);
  setAppearance(group, appearance);
  return group;
}

async function spawnGeneric(catalog, id, point) {
  const group = await prepareCatalogEntity(catalog, id);
  const bounds = new THREE.Box3().setFromObject(group);
  const lift = bounds.isEmpty() ? 0 : -Math.min(0, bounds.min.y);
  const placementPoint = new THREE.Vector3(point.x, terrainHeight(point.x) + lift, point.z);
  placeCatalogEntity(group, catalog, id, placementPoint, { scale: 1, color: null });
  select(group);
  logEvent(`Placed ${catalog}/${id}`);
  return group;
}

function validateRecipe(recipe) {
  if (recipe?.version !== 1 || !Array.isArray(recipe.entities)) {
    throw new Error('Use a version 1 recipe with an entities array.');
  }
  return recipe.entities.map((entity) => {
    const { catalog, id, position_m: position, appearance } = entity || {};
    const { scale = 1, color = null } = appearance ?? {};
    if (!catalogNames.has(catalog) || typeof id !== 'string' || !id || id.length > 256) {
      throw new Error('Each entity needs a catalog name and entry ID.');
    }
    if (!Array.isArray(position) || position.length !== 3 || !position.every(Number.isFinite)) {
      throw new Error('Each position_m must contain three finite numbers.');
    }
    if (!Number.isFinite(scale) || scale < 0.1 || scale > 10 ||
        (color !== null && (typeof color !== 'string' || !/^#[0-9a-f]{6}$/i.test(color)))) {
      throw new Error('Use a visual scale between 0.1 and 10 and a six-digit hex color.');
    }
    return { catalog, id, position: new THREE.Vector3(...position), appearance: { scale, color } };
  });
}

async function applyRecipe(recipe) {
  const entries = validateRecipe(recipe);
  const groups = [];
  for (const { catalog, id } of entries) groups.push(await prepareCatalogEntity(catalog, id));
  entries.forEach(({ catalog, id, position, appearance }, index) => {
    placeCatalogEntity(groups[index], catalog, id, position, appearance);
  });
  if (groups.length) select(groups.at(-1));
  return groups;
}

function exportRecipe() {
  const entities = entitiesRoot.children.filter((group) => group.userData.appearance).map((group) => {
    const { catalog, id } = group.userData.entity;
    const { scale, color } = group.userData.appearance;
    return { catalog, id, position_m: group.position.toArray(), appearance: color ? { scale, color } : { scale } };
  });
  return { version: 1, entities };
}

{
  const catalogSelect = document.getElementById('catSelect');
  const searchInput = document.getElementById('catSearch');
  const results = document.getElementById('catResults');
  let sequence = 0;
  const runSearch = async () => {
    const request = ++sequence;
    const catalog = catalogSelect.value;
    const query = searchInput.value.trim();
    armPlacement(null);
    results.replaceChildren();
    if (!query) {
      catalogStatus.textContent = 'Enter a name, formula, or catalog ID.';
      return;
    }
    catalogStatus.textContent = 'Searching…';
    try {
      const entries = await searchCatalog(catalog, query);
      if (request !== sequence) return;
      catalogStatus.textContent = entries.length ? 'Drag a result or click it to place.' : 'No matches.';
      for (const entry of entries) {
        const button = document.createElement('button');
        const id = String(entry.id);
        button.textContent = `${entryName(entry)} · ${id}`;
        button.draggable = true;
        button.setAttribute('aria-pressed', 'false');
        button.addEventListener('click', () =>
          armPlacement(placement?.button === button ? null : { catalog, id, button }));
        button.addEventListener('dragstart', (event) => {
          event.dataTransfer.setData(catalogDragType, JSON.stringify({ catalog, id }));
          event.dataTransfer.effectAllowed = 'copy';
        });
        results.append(button);
      }
    } catch (error) {
      if (request === sequence) catalogStatus.textContent = error.message;
    }
  };
  document.getElementById('catGo').addEventListener('click', runSearch);
  searchInput.addEventListener('keydown', (event) => { if (event.key === 'Enter') runSearch(); });
  catalogSelect.addEventListener('change', () => {
    ++sequence;
    armPlacement(null);
    results.replaceChildren();
  });
}

const recipeInput = document.getElementById('recipeText');
const recipeStatus = document.getElementById('recipeStatus');
const applyButton = document.getElementById('recipeApply');
applyButton.addEventListener('click', async () => {
  applyButton.disabled = true;
  recipeStatus.textContent = 'Preparing scene assets…';
  try {
    const added = await applyRecipe(JSON.parse(recipeInput.value));
    recipeStatus.textContent = `Added ${added.length} catalog entities.`;
  } catch (error) {
    recipeStatus.textContent = error.message;
  } finally {
    applyButton.disabled = false;
  }
});
document.getElementById('recipeExport').addEventListener('click', () => {
  recipeInput.value = JSON.stringify(exportRecipe(), null, 2);
  recipeInput.select();
  recipeStatus.textContent = 'Catalog placements exported to the text field.';
});

// ---------- initial world population
spawn('oak', new THREE.Vector3(-14, 0, -9), false);
spawn('oak', new THREE.Vector3(18, 0, -12), false);
spawn('oak', new THREE.Vector3(26, 0, 7), false);
spawn('rock', new THREE.Vector3(4, 0, 6), false);
spawn('rock', new THREE.Vector3(16, 0, 3), false);
spawn('sweet_potato', new THREE.Vector3(-6, 0, 7), false);
spawn('horse', new THREE.Vector3(-15, 0, -6), false);
spawn('giraffe', new THREE.Vector3(23, 0, 9), false);
spawn('lion', new THREE.Vector3(27, 0, -7), false);
spawn('proton', new THREE.Vector3(-3, 0, -6), false);
spawn('electron', new THREE.Vector3(0, 0, -4), false);
loadBoulderTemplate().catch((e) => console.warn('boulder asset fallback', e));
logEvent('loading real elephant model (CC0 GLB)…');
loadElephantTemplate()
  .then(() => {
    spawn('elephant', new THREE.Vector3(-3, 0, 1), selected === null);
    logEvent('REAL elephant model walking toward the ledge (x=10)… click it to inspect');
  })
  .catch((e) => {
    console.warn('elephant GLB fallback to procedural', e);
    spawn('elephant', new THREE.Vector3(-3, 0, 1), selected === null);
    logEvent('elephant model failed to load — procedural fallback walking to the ledge');
  });

// ---------- main loop
const clock = new THREE.Clock();
let teleAcc = 0;
function animate() {
  requestAnimationFrame(animate);
  const dt = Math.min(clock.getDelta(), 0.05);
  const t = clock.elapsedTime;
  for (const g of elephants) updateElephant(g, dt, t);
  for (const g of electrons) updateElectron(g, dt, t);
  for (const g of protons) updateProton(g, dt, t);
  stepPhysics(dt);
  if (selected) {
    const p = selected.position;
    const gy = selected.userData.entity.type === 'electron' || selected.userData.entity.type === 'proton'
      ? Math.max(0, p.y - 0.8) : terrainHeight(p.x);
    ring.position.set(p.x, Math.max(terrainHeight(p.x), p.y - 1.0) + 0.06, p.z);
    ring.material.opacity = 0.65 + 0.3 * Math.sin(t * 5);
    teleAcc += dt;
    if (teleAcc > 0.15) {
      teleAcc = 0;
      const el = document.getElementById('telemetry');
      if (el) el.textContent = telemetryText();
    }
  }
  controls.update();
  renderer.render(scene, camera);
}
// Agent/test hook: drive the world programmatically (spawn, inspect, step physics).
window.__worldsim = {
  THREE, scene, camera, entitiesRoot, elephants, electrons, protons, physicsBodies,
  spawn, spawnGeneric, fetchCatalog, search: searchCatalog, getEntry, applyRecipe, exportRecipe, select, terrainHeight,
  stepElephant: (group, dt) => updateElephant(group, dt, performance.now() / 1000),
  stepWorld: (seconds, dt = 0.02) => {
    const n = Math.round(seconds / dt);
    for (let i = 0; i < n; i++) {
      for (const g of elephants) updateElephant(g, dt, performance.now() / 1000);
      stepPhysics(dt);
    }
  },
  catalogs: CATALOGS,
};
animate();

window.addEventListener('resize', () => {
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(window.innerWidth, window.innerHeight);
});
