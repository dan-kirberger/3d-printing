// Three.js viewer for model bundles (GLB + meta.json parts) and loose mesh files.
// Everything is Z-up millimetres, like the CAD.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { STLLoader } from 'three/addons/loaders/STLLoader.js';
import { ThreeMFLoader } from 'three/addons/loaders/3MFLoader.js';
import { OBJLoader } from 'three/addons/loaders/OBJLoader.js';
import { PLYLoader } from 'three/addons/loaders/PLYLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { toCreasedNormals } from 'three/addons/utils/BufferGeometryUtils.js';

THREE.Object3D.DEFAULT_UP.set(0, 0, 1);

const PLATE_MM = 256; // Bambu Lab X2D build plate
const CREASE = THREE.MathUtils.degToRad(30);
const DEFAULT_RGB = [0.24, 0.72, 0.56];

export class Viewer {
  constructor(container) {
    this.container = container;
    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.localClippingEnabled = true;
    this.renderer.toneMapping = THREE.NeutralToneMapping;
    container.appendChild(this.renderer.domElement);

    this.scene = new THREE.Scene();
    const pmrem = new THREE.PMREMGenerator(this.renderer);
    this.scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    pmrem.dispose();

    this.camera = new THREE.PerspectiveCamera(35, 1, 0.5, 20000);
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.12;
    this.controls.addEventListener('start', () => { this._userMoved = true; });

    const key = new THREE.DirectionalLight(0xffffff, 1.4);
    key.position.set(1, -1.4, 2.2);
    this.scene.add(key, new THREE.HemisphereLight(0xffffff, 0x445566, 0.5));

    this.root = new THREE.Group();
    this.scene.add(this.root);
    this.bed = new THREE.Group();
    this.scene.add(this.bed);

    this.section = new THREE.Plane(new THREE.Vector3(0, 0, -1), 1e6);
    this.parts = []; // {name, group, meshes:[], edges:[], home: Vector3, center: Vector3}
    this.box = new THREE.Box3();
    this.xray = false;
    this.edgesOn = true;
    this.onHover = null;

    this.raycaster = new THREE.Raycaster();
    this.pointer = new THREE.Vector2();
    this._pickPending = false;
    this.renderer.domElement.addEventListener('pointermove', (e) => this._pointerMove(e));
    this.renderer.domElement.addEventListener('pointerleave', () => this._hover(null, null));

    this._resize = new ResizeObserver(() => this.resize());
    this._resize.observe(container);
    this.resize();
    this._loop = this._loop.bind(this);
    this._raf = requestAnimationFrame(this._loop);
  }

  // ---- loading ----------------------------------------------------------------

  async loadBundle(glbUrl, meta) {
    const gltf = await new GLTFLoader().loadAsync(glbUrl);
    const byName = new Map();
    gltf.scene.traverse((o) => { if (o.isMesh) byName.set(o.name, o); });
    (meta.parts || []).forEach((p, i) => {
      const meshes = [];
      p.nodes.forEach((node, j) => {
        const src = byName.get(node);
        if (!src) return;
        src.updateWorldMatrix(true, false);
        const geom = src.geometry.clone().applyMatrix4(src.matrixWorld);
        meshes.push({ geom, rgb: (p.colors && p.colors[j]) || DEFAULT_RGB });
      });
      this._addPart(p.name || `part ${i + 1}`, meshes, p.kind || 'printed');
    });
    this._finish();
  }

  async loadFile(url, ext) {
    ext = ext.toLowerCase();
    let obj;
    if (ext === '.stl') {
      const geom = await new STLLoader().loadAsync(url);
      this._addPart('mesh', [{ geom, rgb: DEFAULT_RGB }]);
      return this._finish();
    }
    if (ext === '.ply') {
      const geom = await new PLYLoader().loadAsync(url);
      this._addPart('mesh', [{ geom, rgb: DEFAULT_RGB }]);
      return this._finish();
    }
    if (ext === '.3mf') obj = await new ThreeMFLoader().loadAsync(url);
    else if (ext === '.obj') obj = await new OBJLoader().loadAsync(url);
    else if (ext === '.glb' || ext === '.gltf') obj = (await new GLTFLoader().loadAsync(url)).scene;
    else throw new Error(`Can't show ${ext} files in the browser.`);
    obj.updateMatrixWorld(true);
    const meshes = [];
    obj.traverse((o) => {
      if (!o.isMesh) return;
      const geom = o.geometry.clone().applyMatrix4(o.matrixWorld);
      const c = o.material && !Array.isArray(o.material) && o.material.color;
      // Loaders default to white when the file has no colour; use ours instead.
      const plain = !c || (c.r > 0.95 && c.g > 0.95 && c.b > 0.95);
      meshes.push({ geom, rgb: plain ? DEFAULT_RGB : [c.r, c.g, c.b], name: o.name });
    });
    if (meshes.length > 1 && meshes.length <= 40) {
      meshes.forEach((m, i) => this._addPart(m.name || `body ${i + 1}`, [m]));
    } else {
      this._addPart('mesh', meshes);
    }
    this._finish();
  }

  // kind: 'printed' | 'electronics' | 'cable' (from meta.json)
  _addPart(name, items, kind = 'printed') {
    const group = new THREE.Group();
    group.name = name;
    const part = { name, kind, group, meshes: [], edges: [] };
    for (const { geom, rgb } of items) {
      let g = geom;
      if (!g.attributes.position) continue;
      g.deleteAttribute('normal');
      g = toCreasedNormals(g, CREASE);
      g.computeBoundingBox();
      const mat = new THREE.MeshStandardMaterial({
        color: new THREE.Color().setRGB(rgb[0], rgb[1], rgb[2], THREE.SRGBColorSpace),
        roughness: 0.62,
        metalness: 0.02,
        side: THREE.DoubleSide,
        clippingPlanes: [this.section],
        polygonOffset: true,
        polygonOffsetFactor: 1,
        polygonOffsetUnits: 1,
      });
      const mesh = new THREE.Mesh(g, mat);
      mesh.userData.part = part;
      group.add(mesh);
      part.meshes.push(mesh);

      if (kind !== 'printed') continue; // feature edges only help on CAD parts
      const edges = new THREE.LineSegments(
        new THREE.EdgesGeometry(g, 28),
        new THREE.LineBasicMaterial({ color: 0x0b1118, transparent: true, opacity: 0.38, clippingPlanes: [this.section] }),
      );
      edges.raycast = () => {};
      group.add(edges);
      part.edges.push(edges);
    }
    if (!part.meshes.length) return;
    this.root.add(group);
    this.parts.push(part);
  }

  _finish() {
    this.box.makeEmpty();
    for (const p of this.parts) {
      const b = new THREE.Box3().setFromObject(p.group);
      p.center = b.getCenter(new THREE.Vector3());
      p.home = p.group.position.clone();
      this.box.union(b);
    }
    this.center = this.box.getCenter(new THREE.Vector3());
    this.size = this.box.getSize(new THREE.Vector3());
    this._buildBed();
    this.fit();
  }

  _buildBed() {
    this.bed.clear();
    const cx = this.center.x, cy = this.center.y, z = this.box.min.z - 0.05;
    const plate = new THREE.Mesh(
      new THREE.PlaneGeometry(PLATE_MM, PLATE_MM),
      new THREE.MeshBasicMaterial({ color: 0x8899aa, transparent: true, opacity: 0.1, depthWrite: false }),
    );
    plate.position.set(cx, cy, z);
    const grid = new THREE.GridHelper(PLATE_MM, 16, 0x7a8a9a, 0x7a8a9a);
    grid.rotation.x = Math.PI / 2;
    grid.position.set(cx, cy, z);
    grid.material.transparent = true;
    grid.material.opacity = 0.22;
    grid.material.depthWrite = false;
    const outline = new THREE.LineSegments(
      new THREE.EdgesGeometry(new THREE.PlaneGeometry(PLATE_MM, PLATE_MM)),
      new THREE.LineBasicMaterial({ color: 0x31b48a, transparent: true, opacity: 0.7 }),
    );
    outline.position.set(cx, cy, z);
    this.bed.add(plate, grid, outline);
  }

  // ---- view controls ------------------------------------------------------------

  fit() {
    this.resize();
    this._userMoved = false;
    const sphere = this.box.getBoundingSphere(new THREE.Sphere());
    const r = Math.max(sphere.radius, 5);
    const vfov = THREE.MathUtils.degToRad(this.camera.fov);
    const hfov = 2 * Math.atan(Math.tan(vfov / 2) * this.camera.aspect);
    const dist = r / Math.sin(Math.min(vfov, hfov) / 2) * 1.02;
    const dir = new THREE.Vector3(1, -1.25, 0.85).normalize();
    this.camera.position.copy(sphere.center).addScaledVector(dir, dist);
    this.camera.near = dist / 100;
    this.camera.far = dist * 20;
    this.camera.updateProjectionMatrix();
    this.controls.target.copy(sphere.center);
    this.controls.update();
  }

  setPartVisible(i, on) { this.parts[i].group.visible = on; }

  solo(i) {
    const already = this.parts.every((p, j) => p.group.visible === (j === i));
    this.parts.forEach((p, j) => { p.group.visible = already ? true : j === i; });
    return this.parts.map((p) => p.group.visible);
  }

  setExplode(t) {
    const span = this.size.length();
    this.parts.forEach((p, i) => {
      if (p.kind === 'cable') return; // routes join the boards; moving them would mislead
      const d = p.center.clone().sub(this.center);
      if (d.length() < span * 0.04) d.set(0, 0, span * 0.25 * (i + 1) / this.parts.length);
      p.group.position.copy(p.home).addScaledVector(d, t * 1.4);
    });
  }

  hasElectronics() { return this.parts.some((p) => p.kind !== 'printed'); }

  // With electronics present, X-ray only fades the printed parts so boards and cables stay solid.
  setXray(on) {
    this.xray = on;
    const fadeAll = !this.hasElectronics();
    for (const p of this.parts) for (const m of p.meshes) {
      if (!fadeAll && p.kind !== 'printed') continue;
      m.material.transparent = on;
      m.material.opacity = on ? 0.32 : 1;
      m.material.depthWrite = !on;
      m.material.needsUpdate = true;
    }
  }

  setLayer(kind, on) {
    this.parts.forEach((p) => { if (p.kind === kind) p.group.visible = on; });
    return this.parts.map((p) => p.group.visible);
  }

  setEdges(on) {
    this.edgesOn = on;
    for (const p of this.parts) for (const e of p.edges) e.visible = on;
  }

  setBed(on) { this.bed.visible = on; }

  // fraction 0..1 of the model height to keep; 1 = no cut
  setSection(fraction) {
    const z = this.box.min.z + this.size.z * fraction;
    this.section.constant = fraction >= 0.999 ? 1e6 : z;
    return z;
  }

  highlight(i) {
    this.parts.forEach((p, j) => {
      for (const m of p.meshes) m.material.emissive.setHex(j === i ? 0x1d5c48 : 0x000000);
    });
  }

  // ---- picking -----------------------------------------------------------------

  _pointerMove(e) {
    const rect = this.renderer.domElement.getBoundingClientRect();
    this.pointer.set(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1);
    this._pickAt = { x: e.clientX - rect.left, y: e.clientY - rect.top };
    this._pickPending = true;
  }

  _pick() {
    this._pickPending = false;
    if (this.parts.length < 2) return;
    this.raycaster.setFromCamera(this.pointer, this.camera);
    const meshes = this.parts.filter((p) => p.group.visible).flatMap((p) => p.meshes);
    const hits = this.raycaster.intersectObjects(meshes, false)
      .filter((h) => this.section.constant > 1e5 || h.point.z <= this.section.constant);
    const part = hits.length ? hits[0].object.userData.part : null;
    this._hover(part, this._pickAt);
  }

  _hover(part, at) {
    const idx = part ? this.parts.indexOf(part) : -1;
    if (idx === this._hot) { if (this.onHover && idx >= 0) this.onHover(idx, at); return; }
    this._hot = idx;
    this.highlight(idx);
    if (this.onHover) this.onHover(idx, at);
  }

  // ---- loop ----------------------------------------------------------------------

  resize() {
    const w = this.container.clientWidth || 1, h = this.container.clientHeight || 1;
    this.renderer.setSize(w, h, false);
    const aspect = w / h;
    if (Math.abs(aspect - this.camera.aspect) < 1e-3) return;
    this.camera.aspect = aspect;
    this.camera.updateProjectionMatrix();
    // Keep the whole model in frame (e.g. phone rotation) until the user moves the camera.
    if (this.center && !this._userMoved) this.fit();
  }

  _loop() {
    this._raf = requestAnimationFrame(this._loop);
    if (document.hidden) return;
    if (this._pickPending) this._pick();
    this.controls.update();
    this.renderer.render(this.scene, this.camera);
  }

  stats() {
    let tris = 0;
    for (const p of this.parts) for (const m of p.meshes) tris += m.geometry.attributes.position.count / 3;
    return { size: this.size, triangles: Math.round(tris), parts: this.parts.length };
  }

  dispose() {
    cancelAnimationFrame(this._raf);
    this._resize.disconnect();
    this.controls.dispose();
    this.scene.traverse((o) => {
      if (o.geometry) o.geometry.dispose();
      if (o.material) (Array.isArray(o.material) ? o.material : [o.material]).forEach((m) => m.dispose());
    });
    this.renderer.dispose();
    this.renderer.domElement.remove();
  }
}
