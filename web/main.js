/* world-sim 3D world.
 *
 * Every visible asset is backed by a catalog entry in data/*.json
 * (fetched live; values are PDG/IUPAC/NASA/USDA with sources - see
 * docs/RESEARCH.md). Physics mirrored from worldsim/scene.py:
 * elephant gait at catalogued speed, ballistic falls under g, impact
 * peak force W + KE/d_stop (d_stop = 0.35 m leg flex + 0.10 m soil);
 * electron qE/m with real constants (visualisation slowed + magnified,
 * declared in the inspector). Visual sizes for subatomic particles are
 * symbolic (a real electron is pointlike at <1e-18 m).
 */
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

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
  if (x < 9) return 2.0;
  if (x > 11) return 0.0;
  const t = (x - 9) / 2;
  const s = t * t * (3 - 2 * t);
  return 2.0 * (1 - s);
}

// ---------- catalogs (the real properties behind the pixels)
const CATALOGS = {};
const FALLBACK = {
  particles: {
    electron: { id: 'electron', name: 'Electron', charge_e: -1, spin: 0.5, mass_mev_c2: 0.51099895069, stable: true, antiparticle: 'positron', generation: 1, family: 'lepton' },
    proton: { id: 'proton', name: 'Proton', quark_content: 'uud', charge_e: 1, spin: 0.5, mass_mev_c2: 938.27208816, stable: true },
  },
  organisms: {
    african_elephant: { id: 'african_elephant', name: 'African bush elephant', scientific_name: 'Loxodonta africana', typical_mass_kg_range: [2700, 6000], hip_height_standing_m: 1.9, walking_speed_m_s: 1.4, foot_diameter_m: 0.35, shoulder_height_m_range: [2.6, 3.3], lifespan_years_range: [60, 70] },
    pedunculate_oak: { id: 'pedunculate_oak', name: 'Pedunculate oak', scientific_name: 'Quercus robur', lifespan_years_range: [300, 1000] },
  },
  materials: { granite: { id: 'granite', name: 'Granite', density_kg_m3: 2700 } },
  foods: { sweet_potato_raw: { id: 'sweet_potato_raw', name: 'Sweet potato, raw', per_100g: { energy_kcal: 86, protein_g: 1.57, carbohydrate_g: 20.12, water_g: 77.28 } } },
};
async function loadCatalogs() {
  for (const name of ['particles', 'organisms', 'materials', 'foods', 'fields', 'bodies']) {
    try {
      const r = await fetch(`data/${name}.json`);
      if (!r.ok) throw new Error(r.status);
      const j = await r.json();
      CATALOGS[name] = Object.fromEntries(j.entries.map((e) => [e.id, e]));
    } catch {
      CATALOGS[name] = FALLBACK[name] || {};
    }
  }
}
loadCatalogs().then(() => {
  try { if (typeof selected !== 'undefined' && selected) renderInspector(); } catch { /* module still initialising */ }
});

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
  const grass = new THREE.Color(0x5da24a), grass2 = new THREE.Color(0x6fae52), dirt = new THREE.Color(0x8a6b48);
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
const terrainMesh = new THREE.Mesh(terrainGeo, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 1 }));
terrainMesh.receiveShadow = true;
scene.add(terrainMesh);

{ // 5000 instanced grass blades (deterministic placement, pure terrain fn)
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
}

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
  electron: { catalog: 'particles', id: 'electron', label: 'Electron', ring: 0.85 },
  proton: { catalog: 'particles', id: 'proton', label: 'Proton', ring: 0.9 },
  oak: { catalog: 'organisms', id: 'pedunculate_oak', label: 'Pedunculate oak', ring: 1.6 },
  sweet_potato: { catalog: 'foods', id: 'sweet_potato_raw', label: 'Sweet potato (raw)', ring: 0.8 },
  rock: { catalog: 'materials', id: 'granite', label: 'Granite rock', ring: 0.95 },
};
function spawn(type, point) {
  const info = TYPE_INFO[type];
  const gy = terrainHeight(point.x);
  let group;
  if (type === 'elephant') {
    group = buildElephant();
    group.position.set(point.x, gy, point.z);
    registerEntity(group, type, info.catalog, info.id, info.label, info.ring);
    const sim = { vx: 1.4, vy: 0, heading: 1, supported: true, phase: rand() * 6, mass: 4800, crouch: 0, lastImpact: null, speed: 0, heightAbove: 0, dist: 0 };
    group.userData.sim = sim;
    elephants.push(group);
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
  } else {
    group = type === 'oak' ? buildOak() : type === 'rock' ? buildRock() : buildSweetPotato();
    group.position.set(point.x, gy, point.z);
    group.rotation.y = rand() * Math.PI * 2;
    registerEntity(group, type, info.catalog, info.id, info.label, info.ring);
  }
  select(group);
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
  if (Array.isArray(v)) return v.join(' – ');
  if (v && typeof v === 'object') return Object.entries(v).map(([k, x]) => `${k}: ${x}`).join('\n');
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
  return lines;
}
function renderInspector() {
  if (!selected) return;
  const { type, catalog, id, label } = selected.userData.entity;
  const entry = (CATALOGS[catalog] || {})[id];
  let html = `<h3>${label}</h3><div class="kind">${catalog}/${id}${entry ? '' : ' · catalog loading…'}</div><dl>`;
  if (entry) {
    const order = FIELD_ORDER[type] || Object.keys(entry);
    const seen = new Set();
    for (const k of order) {
      if (!(k in entry)) continue;
      seen.add(k);
      html += `<dt>${k}</dt><dd>${fmtVal(entry[k])}</dd>`;
    }
    for (const [k, v] of derivedLines(type, entry)) html += `<dt>${k}</dt><dd>${v}</dd>`;
    html += `</dl><details><summary>raw catalog entry (JSON)</summary><pre>${JSON.stringify(entry, null, 1).replace(/</g, '&lt;')}</pre></details>`;
  }
  html += `<div id="telemetry"></div>`;
  inspectorEl.innerHTML = html;
}
function select(group) {
  selected = group || null;
  if (group) {
    ring.visible = true;
    ring.scale.setScalar(group.userData.entity.ringRadius);
    renderInspector();
  } else {
    ring.visible = false;
  }
}
const logEl = document.getElementById('eventlog');
function logEvent(msg) {
  const t = performance.now() / 1000;
  logEl.innerHTML = `<div>[${t.toFixed(1)}s] ${msg}</div>` + logEl.innerHTML;
  logEl.innerHTML = logEl.innerHTML.split('\n').slice(0, 8).join('\n');
}
function telemetryText() {
  if (!selected) return '';
  const { type } = selected.userData.entity;
  const sim = selected.userData.sim;
  if (!sim) return '';
  if (type === 'elephant') {
    const ev = sim.lastImpact ? `\nlast impact: ${sim.lastImpact.speed.toFixed(2)} m/s, peak ${sim.lastImpact.force.toLocaleString(undefined, { maximumFractionDigits: 0 })} N (${sim.lastImpact.multiple.toFixed(2)}× weight)` : '';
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
let placementType = null;
let downPos = null, downTime = 0;
renderer.domElement.addEventListener('pointerdown', (ev) => { downPos = [ev.clientX, ev.clientY]; downTime = performance.now(); });
renderer.domElement.addEventListener('pointerup', (ev) => {
  if (!downPos) return;
  const moved = Math.hypot(ev.clientX - downPos[0], ev.clientY - downPos[1]);
  downPos = null;
  if (moved > 6 || performance.now() - downTime > 600) return; // was camera orbit, not a click
  if (placementType) {
    const p = pickTerrain(ev);
    if (p) spawn(placementType, p);
    placementType = null;
    document.querySelectorAll('.pal-item').forEach((el) => el.classList.remove('active'));
    return;
  }
  select(pickEntity(ev));
});
document.querySelectorAll('.pal-item').forEach((el) => {
  const type = el.dataset.type;
  el.addEventListener('click', () => {
    placementType = placementType === type ? null : type;
    document.querySelectorAll('.pal-item').forEach((x) => x.classList.toggle('active', x.dataset.type === placementType));
  });
  el.addEventListener('dragstart', (ev) => {
    ev.dataTransfer.setData('text/plain', type);
    ev.dataTransfer.effectAllowed = 'copy';
  });
});
app.addEventListener('dragover', (ev) => ev.preventDefault());
app.addEventListener('drop', (ev) => {
  ev.preventDefault();
  const type = ev.dataTransfer.getData('text/plain');
  if (!TYPE_INFO[type]) return;
  const p = pickTerrain(ev);
  if (p) spawn(type, p);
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
const LEG_OFFSETS = [0, Math.PI, Math.PI, 0];
function updateElephant(group, dt, tNow) {
  const sim = group.userData.sim;
  const parts = group.userData.parts;
  const pos = group.position;
  const groundAt = (x) => terrainHeight(x);
  if (sim.supported) {
    const targetVx = sim.heading * 1.4;
    const maxDv = 0.5 * G * dt; // friction limit mu=0.5 (grassland_turf)
    sim.vx += Math.max(-maxDv, Math.min(maxDv, targetVx - sim.vx));
    const dx = sim.vx * dt;
    pos.x += dx;
    sim.dist += Math.abs(dx);
    sim.phase += (Math.abs(dx) / 1.9) * Math.PI * 2;
    if (pos.x > 52 && sim.heading > 0) { sim.heading = -1; group.rotation.y = Math.PI; }
    if (pos.x < -52 && sim.heading < 0) { sim.heading = 1; group.rotation.y = 0; }
    const ng = groundAt(pos.x);
    if (ng < pos.y - 0.35) {
      sim.supported = false; sim.vy = 0;
      logEvent(`elephant left ground at ledge x=${pos.x.toFixed(1)} (drop ${(pos.y - ng).toFixed(1)} m) — falling`);
      if (selected === group) renderInspector();
    } else {
      sim.crouch *= Math.exp(-dt / 0.5);
      pos.y = ng - sim.crouch;
    }
    sim.speed = Math.abs(sim.vx);
  } else {
    sim.vy -= G * dt;
    pos.x += sim.vx * dt;
    pos.y += sim.vy * dt;
    const ng = groundAt(pos.x);
    sim.speed = Math.hypot(sim.vx, sim.vy);
    if (pos.y <= ng) {
      const v = Math.abs(sim.vy);
      const weight = sim.mass * G;
      const peak = weight + (sim.mass * v * v) / (2 * 0.45); // leg flex 0.35 m + soil 0.10 m (declared)
      sim.lastImpact = { speed: v, force: peak, multiple: peak / weight };
      sim.crouch = Math.min(0.4, (peak / 0.385) / 800000);
      pos.y = ng - sim.crouch;
      sim.vy = 0; sim.vx *= 0.4; sim.supported = true;
      logEvent(`elephant IMPACT ${v.toFixed(2)} m/s — peak force ${Math.round(peak).toLocaleString()} N (${(peak / weight).toFixed(2)}× weight)`);
      if (selected === group) renderInspector();
    }
  }
  sim.heightAbove = Math.max(0, pos.y - groundAt(pos.x));
  const swing = sim.supported ? Math.min(1, sim.speed / 1.4) : 0;
  parts.legs.forEach((leg, i) => { leg.rotation.z = Math.sin(sim.phase + LEG_OFFSETS[i]) * 0.45 * swing; });
  parts.inner.position.y = sim.supported ? Math.abs(Math.sin(sim.phase)) * 0.05 : 0;
  parts.inner.rotation.z = sim.supported ? 0 : -0.06;
  parts.tail.rotation.z = Math.sin(tNow * 2.1) * 0.35;
  parts.head.rotation.z = Math.sin(tNow * 0.9) * 0.05;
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

// ---------- initial world population
spawn('oak', new THREE.Vector3(-14, 0, -9));
spawn('oak', new THREE.Vector3(18, 0, -12));
spawn('oak', new THREE.Vector3(26, 0, 7));
spawn('rock', new THREE.Vector3(4, 0, 6));
spawn('rock', new THREE.Vector3(16, 0, 3));
spawn('sweet_potato', new THREE.Vector3(-6, 0, 7));
spawn('proton', new THREE.Vector3(-3, 0, -6));
spawn('electron', new THREE.Vector3(0, 0, -4));
const demoElephant = spawn('elephant', new THREE.Vector3(-10, 0, 1));
select(demoElephant);
logEvent('demo elephant walking toward the ledge (x=10)… click it to inspect');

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
animate();

window.addEventListener('resize', () => {
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(window.innerWidth, window.innerHeight);
});
