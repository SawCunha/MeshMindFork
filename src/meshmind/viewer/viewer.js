// Source of viewer.bundle.js. To build it again:
//   npm i three@0.188.0 esbuild && npx esbuild viewer.js --bundle --minify --format=iife --legal-comments=eof --outfile=viewer.bundle.js
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";

const data = JSON.parse(document.getElementById("data").textContent);
const say = data.text;
const $ = (id) => document.getElementById(id);
const stage = $("stage");

const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.toneMapping = THREE.ACESFilmicToneMapping;
stage.prepend(renderer.domElement);
const scene = new THREE.Scene();
scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture;
const sun = new THREE.DirectionalLight(0xffffff, 1.6);
sun.position.set(2, 4, 3);
scene.add(sun);
const camera = new THREE.PerspectiveCamera(35, 1, 0.01, 100);
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;

const clay = new THREE.MeshStandardMaterial({ color: 0xb9b4ab, roughness: 0.85, side: THREE.DoubleSide });
const wire = new THREE.LineBasicMaterial({ color: 0x1c2733, transparent: true, opacity: 0.55 });
let shown = null;
let mode = "real";
let first = true;
let grid = null;

function person() {
  const group = new THREE.Group();
  const skin = new THREE.MeshStandardMaterial({ color: 0x7d93a8, transparent: true, opacity: 0.45, roughness: 1 });
  const add = (shape, x, y) => { const m = new THREE.Mesh(shape, skin); m.position.set(x, y, 0); group.add(m); };
  add(new THREE.SphereGeometry(0.11, 20, 16), 0, 1.64);
  add(new THREE.CapsuleGeometry(0.17, 0.36, 6, 18), 0, 1.16);
  for (const side of [-1, 1]) {
    add(new THREE.CapsuleGeometry(0.075, 0.72, 6, 12), side * 0.1, 0.435);
    add(new THREE.CapsuleGeometry(0.05, 0.56, 6, 12), side * 0.26, 1.09);
  }
  return group;
}

// Copies for the distance and collision shapes would cover the asset.
const isHelper = (name) => /^(UCX|UBX|USP|UCP)_/i.test(name) || /_LOD[1-9]\d*$/i.test(name);

async function load(model) {
  if (model.ready) return model.ready;
  const bytes = Uint8Array.from(atob($(model.id).textContent.trim()), (c) => c.charCodeAt(0));
  const gltf = await new GLTFLoader().parseAsync(bytes.buffer, "");
  const root = new THREE.Group();
  root.add(gltf.scene);
  root.updateMatrixWorld(true);
  const parts = new Map();
  gltf.scene.traverse((mesh) => {
    if (!mesh.isMesh) return;
    // One object with several materials arrives as several meshes under one node.
    const node = mesh.parent !== gltf.scene && !mesh.parent.isMesh && mesh.parent.name && mesh.parent.children.every((c) => c.isMesh) ? mesh.parent : mesh;
    if (!parts.has(node.uuid)) parts.set(node.uuid, { node, name: node.name || say.part, meshes: [] });
    parts.get(node.uuid).meshes.push(mesh);
    mesh.userData.own = mesh.material;
    for (const material of [mesh.material].flat()) {
      for (const map of [material.map, material.normalMap, material.roughnessMap]) if (map) map.anisotropy = 8;
    }
  });
  const list = [...parts.values()];
  for (const part of list) {
    part.on = !isHelper(part.name);
    part.triangles = part.meshes.reduce((n, m) => n + (m.geometry.index ? m.geometry.index.count : m.geometry.attributes.position.count) / 3, 0);
    part.box = new THREE.Box3();
    for (const mesh of part.meshes) part.box.expandByObject(mesh, true);
    part.home = part.node.position.clone();
  }
  const box = new THREE.Box3();
  for (const part of list) if (part.on) box.union(part.box);
  if (box.isEmpty()) for (const part of list) { part.on = true; box.union(part.box); }
  const center = box.getCenter(new THREE.Vector3());
  for (const part of list) {
    const away = part.box.getCenter(new THREE.Vector3()).sub(center);
    // The lid of a box goes up: along the axis where the part is farthest from the middle, for its size.
    const size = box.getSize(new THREE.Vector3());
    const axis = ["x", "y", "z"].sort((a, b) => Math.abs(away[b]) / (size[b] || 1) - Math.abs(away[a]) / (size[a] || 1))[0];
    part.away = new THREE.Vector3();
    part.away[axis] = Math.sign(away[axis]) * Math.max(Math.abs(away[axis]) / (size[axis] || 1) > 0.02 ? size[axis] * 0.6 : 0, 0);
  }
  model.ready = { root, parts: list, box };
  return model.ready;
}

function paint() {
  for (const part of shown.parts) {
    for (const mesh of part.meshes) {
      mesh.visible = part.on;
      mesh.material = mode === "real" ? mesh.userData.own : clay;
      if (mode === "wire" && !mesh.userData.lines) {
        mesh.userData.lines = new THREE.LineSegments(new THREE.WireframeGeometry(mesh.geometry), wire);
        mesh.add(mesh.userData.lines);
      }
      if (mesh.userData.lines) mesh.userData.lines.visible = mode === "wire";
    }
  }
  const spread = Number($("apart").value) / 100;
  for (const part of shown.parts) {
    const inverse = new THREE.Matrix3().setFromMatrix4(part.node.parent.matrixWorld).invert();
    part.node.position.copy(part.home).add(part.away.clone().multiplyScalar(spread).applyMatrix3(inverse));
  }
  numbers();
}

function numbers() {
  const size = shown.box.getSize(new THREE.Vector3());
  const large = Math.max(size.x, size.y, size.z) >= 1;
  const written = [size.x, size.z, size.y].map((v) => (large ? v : v * 100).toLocaleString(data.language, { maximumFractionDigits: large ? 2 : 1 }));
  $("size").textContent = `${written.join(" × ")} ${large ? "m" : "cm"}`;
  const triangles = shown.parts.filter((p) => p.on).reduce((n, p) => n + p.triangles, 0);
  $("triangles").textContent = triangles.toLocaleString(data.language);
}

const DIRECTIONS = { angle: [1, 0.55, 1.35], front: [0, 0, 1], side: [1, 0, 0], back: [0, 0, -1], top: [0, 1, 0.0001] };

function look(name) {
  const box = shown.box.clone();
  const spread = Number($("apart").value) / 100;
  for (const part of shown.parts) if (part.on) box.union(part.box.clone().translate(part.away.clone().multiplyScalar(spread)));
  if (helper && helper.visible) box.expandByObject(helper);
  const ball = box.getBoundingSphere(new THREE.Sphere());
  const narrow = Math.min(1, camera.aspect);
  const far = ball.radius / Math.sin(THREE.MathUtils.degToRad(camera.fov / 2)) / narrow * 1.02;
  camera.position.copy(ball.center).add(new THREE.Vector3(...DIRECTIONS[name]).normalize().multiplyScalar(far));
  camera.near = far / 200;
  camera.far = far * 20;
  camera.updateProjectionMatrix();
  controls.target.copy(ball.center);
  controls.minDistance = ball.radius * 0.15;
  controls.maxDistance = far * 5;
  controls.update();
}

let helper = null;
function placePerson() {
  if (!helper) { helper = person(); helper.visible = false; scene.add(helper); }
  helper.position.set(shown.box.min.x - 0.45, shown.box.min.y, (shown.box.min.z + shown.box.max.z) / 2);
}

async function show(index) {
  const model = data.models[index];
  const next = await load(model);
  if (shown) scene.remove(shown.root);
  shown = next;
  scene.add(shown.root);
  document.querySelectorAll("#rounds button").forEach((b, i) => b.setAttribute("aria-pressed", i === index));
  const list = $("parts");
  list.replaceChildren();
  for (const part of shown.parts) {
    const label = document.createElement("label");
    const box = Object.assign(document.createElement("input"), { type: "checkbox", checked: part.on });
    box.addEventListener("change", () => { part.on = box.checked; paint(); });
    const name = Object.assign(document.createElement("span"), { textContent: part.name });
    label.append(box, name);
    list.append(label);
  }
  const several = shown.parts.length > 1;
  $("partsBox").hidden = !several;
  if (grid) scene.remove(grid);
  const size = shown.box.getSize(new THREE.Vector3());
  const step = 10 ** Math.ceil(Math.log10(Math.max(size.x, size.z) / 10));
  const cells = Math.ceil(Math.max(size.x, size.z) * 2.4 / step / 2) * 2;
  grid = new THREE.GridHelper(cells * step, cells, 0x808890, 0x808890);
  grid.material.transparent = true;
  grid.material.opacity = 0.4;
  const middle = shown.box.getCenter(new THREE.Vector3());
  grid.position.set(middle.x, shown.box.min.y - size.y * 0.001, middle.z);
  scene.add(grid);
  placePerson();
  paint();
  if (first) { look("angle"); first = false; }
}

function fit() {
  const { clientWidth: width, clientHeight: height } = stage;
  if (!width || !height) return;
  renderer.setSize(width, height);
  camera.aspect = width / height;
  camera.updateProjectionMatrix();
}

const rounds = $("rounds");
rounds.hidden = data.models.length < 2;
data.models.forEach((model, i) => {
  const button = Object.assign(document.createElement("button"), { type: "button", textContent: model.label });
  button.addEventListener("click", () => show(i));
  rounds.append(button);
});
document.querySelectorAll("#views button").forEach((b) => b.addEventListener("click", () => look(b.dataset.view)));
document.querySelectorAll("#modes button").forEach((b) => b.addEventListener("click", () => {
  mode = b.dataset.mode;
  document.querySelectorAll("#modes button").forEach((o) => o.setAttribute("aria-pressed", o === b));
  paint();
}));
$("apart").addEventListener("input", paint);
$("apart").addEventListener("change", () => look("angle"));
$("person").addEventListener("change", () => { helper.visible = $("person").checked; look("angle"); });
new ResizeObserver(fit).observe(stage);
fit();
const dark = matchMedia("(prefers-color-scheme: dark)");
const backdrop = () => { scene.background = new THREE.Color(dark.matches ? 0x23282d : 0xe9ebed); };
dark.addEventListener("change", backdrop);
backdrop();
renderer.setAnimationLoop(() => { controls.update(); renderer.render(scene, camera); });
show(data.models.length - 1).catch((error) => { $("error").hidden = false; $("error").textContent = `${say.failed} ${error.message}`; });
