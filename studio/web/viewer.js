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
import { MeshBVH } from 'three-mesh-bvh';

THREE.Object3D.DEFAULT_UP.set(0, 0, 1);

const PLATE_MM = 256; // Bambu Lab X2D build plate
const CREASE = THREE.MathUtils.degToRad(30);
const DEFAULT_RGB = [0.24, 0.72, 0.56];
const _vA = new THREE.Vector3();
const _vB = new THREE.Vector3();
const _vC = new THREE.Vector3();
const _qTmp = new THREE.Quaternion();
const _mInv = new THREE.Matrix4();
const _mRel = new THREE.Matrix4();
const _boxA = new THREE.Box3();
const _boxB = new THREE.Box3();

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
    this.guide = new THREE.Group();
    this.scene.add(this.guide);

    this.section = new THREE.Plane(new THREE.Vector3(0, 0, -1), 1e6);
    this.parts = []; // {name, kind, group, meshes:[], edges:[], home: Vector3, center: Vector3, userHidden: bool}
    this._partsById = new Map();
    this.box = new THREE.Box3();
    this.xray = false;
    this.edgesOn = true;
    this.onHover = null;

    // Assembly playback & drag-to-fit state
    this.assembly = null;
    this._asmTime = 1;
    this._asmPlaying = false;
    this._lastFrameMs = 0;
    this.onAssemblyState = null;

    this.dragMode = false;
    this._dragProgress = new Map();
    this._dragSelected = null;
    this._dragActive = null; // { carrierId, pointerId, startX, startY, startU }
    this._collidingParts = new Set();
    this._detentHighlight = false;
    this.onDragState = null;

    this.raycaster = new THREE.Raycaster();
    this.pointer = new THREE.Vector2();
    this._pickPending = false;
    const dom = this.renderer.domElement;
    dom.addEventListener('pointermove', (e) => this._pointerMove(e));
    dom.addEventListener('pointerdown', (e) => this._pointerDown(e));
    dom.addEventListener('pointerup', (e) => this._pointerUp(e));
    dom.addEventListener('pointercancel', (e) => this._pointerUp(e));
    dom.addEventListener('pointerleave', () => { if (!this._dragActive) this._hover(null, null); });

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
    const part = { name, kind, group, meshes: [], edges: [], userHidden: false };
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
    this._partsById.clear();
    for (const p of this.parts) {
      const b = new THREE.Box3().setFromObject(p.group);
      p.center = b.getCenter(new THREE.Vector3());
      p.home = p.group.position.clone();
      this._partsById.set(p.name, p);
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

  setPartVisible(i, on) {
    this.parts[i].userHidden = !on;
    this.parts[i].group.visible = on;
  }

  solo(i) {
    const already = this.parts.every((p, j) => !p.userHidden === (j === i));
    this.parts.forEach((p, j) => {
      const on = already ? true : j === i;
      p.userHidden = !on;
      p.group.visible = on;
    });
    return this.parts.map((p) => p.group.visible);
  }

  setExplode(t) {
    if (this._asmPlaying) this.pauseAssembly();
    const span = this.size.length();
    this.parts.forEach((p, i) => {
      if (p.kind === 'cable') return; // routes join the boards; moving them would mislead
      p.group.quaternion.identity();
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
    this.parts.forEach((p) => {
      if (p.kind === kind) {
        p.userHidden = !on;
        p.group.visible = on;
      }
    });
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
      let hex = 0x000000;
      if (this._collidingParts.has(p.name)) hex = this._detentHighlight ? 0xb45309 : 0xb91c1c;
      else if (this.dragMode && this._dragSelected && (p.name === this._dragSelected || this._isRiderOf(p.name, this._dragSelected))) hex = 0x164e63;
      else if (j === i) hex = 0x1d5c48;
      for (const m of p.meshes) m.material.emissive.setHex(hex);
    });
  }

  // ---- assembly playback -------------------------------------------------------

  setAssembly(data) {
    this.assembly = data;
    this._asmTime = 1;
    this._asmPlaying = false;
    this._dragProgress.clear();
    if (data?.parts) {
      for (const [id, p] of Object.entries(data.parts)) {
        if (!p.rides_with && p.steps?.length) this._dragProgress.set(id, 1);
      }
    }
    this.setAssemblyTime(1);
  }

  _detentEase(u, detentFrac) {
    // Tactile click feel for expect_detent parts: slight resistance approaching the detent,
    // then a crisp snap into the seated pose.
    const d = Math.max(0.55, Math.min(0.95, detentFrac ?? 0.9));
    if (u <= 0 || u >= 1) return u;
    const pre = Math.max(0, d - 0.14);
    if (u < pre) return u;
    if (u < d) {
      const s = (u - pre) / (d - pre);
      return pre + (d - pre) * (0.72 * s + 0.28 * s * s);
    }
    const s = (u - d) / (1 - d);
    const snap = 1 - Math.pow(1 - s, 3);
    return d + (1 - d) * snap;
  }

  _evalPartPose(pspec, u) {
    const steps = pspec?.steps || [];
    if (!steps.length) return { offset: _vA.set(0, 0, 0), angleDeg: 0, rotary: null, segIdx: -1 };
    let segIdx = steps.length - 1;
    if (u <= 0) {
      segIdx = 0;
    } else if (u < 1) {
      for (let i = 0; i < steps.length; i++) {
        if (u <= steps[i].t_end + 1e-9) { segIdx = i; break; }
      }
    }
    const step = steps[segIdx];
    const span = Math.max(step.t_end - step.t_start, 1e-6);
    const tLocal = 1.0 - (u - step.t_start) / span;
    let remX = 0, remY = 0, remZ = 0, remRot = 0;
    for (let j = segIdx + 1; j < steps.length; j++) {
      remX += steps[j].delta[0];
      remY += steps[j].delta[1];
      remZ += steps[j].delta[2];
      remRot += steps[j].rotation_deg;
    }
    const offset = new THREE.Vector3(
      -(tLocal * step.delta[0] + remX),
      -(tLocal * step.delta[1] + remY),
      -(tLocal * step.delta[2] + remZ),
    );
    const angleDeg = -(tLocal * step.rotation_deg + remRot);
    const rotary = steps.find((s) => Math.abs(s.rotation_deg) > 1e-6) || null;
    return { offset, angleDeg, rotary, segIdx };
  }

  _applyPartPose(part, pspec, u, useDetentEase = false) {
    const uEff = (useDetentEase && pspec?.expect_detent && u > 0 && u < 1)
      ? this._detentEase(u, pspec.detent_fraction)
      : u;
    const { offset, angleDeg, rotary } = this._evalPartPose(pspec, uEff);
    if (rotary && Math.abs(angleDeg) > 1e-5) {
      const axis = _vB.set(...rotary.rotation_axis).normalize();
      const origin = _vC.set(...rotary.rotation_origin);
      _qTmp.setFromAxisAngle(axis, THREE.MathUtils.degToRad(angleDeg));
      part.group.quaternion.copy(_qTmp);
      part.group.position.copy(origin).sub(origin.clone().applyQuaternion(_qTmp)).add(offset);
    } else {
      part.group.quaternion.identity();
      part.group.position.copy(part.home).add(offset);
    }
  }

  setAssemblyTime(t) {
    if (!this.assembly) return;
    const T = Math.max(0, Math.min(1, t));
    this._asmTime = T;
    this._collidingParts.clear();
    this._detentHighlight = false;

    const partsMap = this.assembly.parts || {};
    const phases = this.assembly.phases || [];

    // Stationary parts (no steps) stay visible & seated
    for (const [id, pspec] of Object.entries(partsMap)) {
      if (pspec.steps?.length) continue;
      const part = this._partsById.get(id);
      if (!part) continue;
      part.group.visible = !part.userHidden;
      part.group.quaternion.identity();
      part.group.position.copy(part.home);
    }

    let activePhase = null;
    let activeSubstep = null;
    let detentActive = false;

    for (const ph of phases) {
      let u = 0;
      let vis = false;
      if (T >= ph.t_end - 1e-6) {
        u = 1;
        vis = true;
      } else if (T >= ph.t_start) {
        u = (T - ph.t_start) / Math.max(ph.t_end - ph.t_start, 1e-6);
        vis = true;
        activePhase = ph;
        activeSubstep = (ph.substeps || []).find((s) => T >= s.t_start && T <= s.t_end + 1e-6) || ph.substeps?.[0] || null;
        if (ph.expect_detent && ph.detent_t != null && T >= ph.detent_t - 0.012 && T <= Math.min(1, ph.detent_t + 0.055)) {
          detentActive = true;
        }
      }
      for (const pid of ph.part_ids) {
        const part = this._partsById.get(pid);
        const pspec = partsMap[pid];
        if (!part || !pspec) continue;
        part.group.visible = vis && !part.userHidden;
        if (vis) this._applyPartPose(part, pspec, u, true);
        if (!pspec.rides_with && pspec.steps?.length) this._dragProgress.set(pid, u);
      }
    }

    // Cables appear once both endpoint boards are seated
    for (const cab of (this.assembly.cables || [])) {
      const part = this._partsById.get(cab.id);
      if (!part) continue;
      part.group.visible = !part.userHidden && T >= cab.visible_from_t - 1e-4;
    }

    if (!activePhase && phases.length) {
      activePhase = T <= 0 ? phases[0] : phases[phases.length - 1];
    }
    this.highlight(this._hot ?? -1);
    if (this.onAssemblyState) {
      this.onAssemblyState({
        t: T,
        playing: this._asmPlaying,
        phase: activePhase,
        substep: activeSubstep,
        detentActive,
      });
    }
  }

  playAssembly() {
    if (!this.assembly) return;
    if (this.dragMode) this.setDragMode(false);
    if (this._asmTime >= 0.999) this.setAssemblyTime(0);
    this._asmPlaying = true;
    this._lastFrameMs = performance.now();
    this.setAssemblyTime(this._asmTime);
  }

  pauseAssembly(notify = true) {
    this._asmPlaying = false;
    if (notify && this.assembly) this.setAssemblyTime(this._asmTime);
  }

  // ---- drag-to-fit with live BVH collision highlighting ------------------------

  _ensureBVH() {
    for (const p of this.parts) {
      if (p.kind === 'cable') continue;
      for (const m of p.meshes) {
        if (!m.geometry.boundsTree) {
          m.geometry.boundsTree = new MeshBVH(m.geometry);
        }
      }
    }
  }

  _isRiderOf(partId, carrierId) {
    return this.assembly?.parts?.[partId]?.rides_with === carrierId;
  }

  movableCarriers() {
    if (!this.assembly?.parts) return [];
    return Object.values(this.assembly.parts)
      .filter((p) => !p.rides_with && p.steps?.length)
      .sort((a, b) => a.insertion_order - b.insertion_order);
  }

  setDragMode(on) {
    this.dragMode = Boolean(on);
    this._collidingParts.clear();
    this._detentHighlight = false;
    this.guide.clear();
    if (this.dragMode) {
      this._asmPlaying = false;
      this._ensureBVH();
      // Make all parts visible in their current drag positions (default seated)
      for (const p of this.parts) {
        p.group.visible = !p.userHidden;
      }
      for (const [id, u] of this._dragProgress.entries()) {
        this._applyCarrierAndRiders(id, u);
      }
      const carriers = this.movableCarriers();
      if (!this._dragSelected && carriers.length) {
        this.selectDragPart(carriers[0].id);
      } else if (this._dragSelected) {
        this.selectDragPart(this._dragSelected);
      }
      this.renderer.domElement.style.cursor = 'grab';
    } else {
      this._dragActive = null;
      this.controls.enabled = true;
      this.renderer.domElement.style.cursor = '';
      this.highlight(-1);
      if (this.onDragState) this.onDragState(null);
    }
  }

  selectDragPart(carrierId) {
    if (!this.assembly?.parts?.[carrierId]) return;
    const pspec = this.assembly.parts[carrierId];
    const resolved = pspec.rides_with || carrierId;
    if (!this.assembly.parts[resolved]?.steps?.length) return;
    this._dragSelected = resolved;
    const u = this._dragProgress.get(resolved) ?? 1;
    this._buildGuide(resolved);
    this._checkCollisions(resolved, u);
    this.highlight(-1);
  }

  _applyCarrierAndRiders(carrierId, u) {
    const pspec = this.assembly?.parts?.[carrierId];
    const part = this._partsById.get(carrierId);
    if (!pspec || !part) return;
    this._applyPartPose(part, pspec, u, false);
    for (const rid of (pspec.riders || [])) {
      const rpart = this._partsById.get(rid);
      const rspec = this.assembly.parts[rid];
      if (rpart && rspec) this._applyPartPose(rpart, rspec, u, false);
    }
  }

  setDragProgress(u, carrierId = this._dragSelected) {
    if (!carrierId || !this.assembly?.parts?.[carrierId]) return;
    const clamped = Math.max(-0.15, Math.min(1.15, u));
    this._dragProgress.set(carrierId, clamped);
    this._applyCarrierAndRiders(carrierId, clamped);
    this._checkCollisions(carrierId, clamped);
    this.highlight(-1);
  }

  resetDrag() {
    for (const id of this._dragProgress.keys()) {
      this._dragProgress.set(id, 1);
      this._applyCarrierAndRiders(id, 1);
    }
    this._collidingParts.clear();
    this._detentHighlight = false;
    if (this._dragSelected) this._checkCollisions(this._dragSelected, 1);
    this.highlight(-1);
  }

  _buildGuide(carrierId) {
    this.guide.clear();
    const pspec = this.assembly?.parts?.[carrierId];
    const part = this._partsById.get(carrierId);
    if (!pspec?.steps?.length || !part) return;
    const startPose = this._evalPartPose(pspec, 0);
    const pStart = part.center.clone().add(startPose.offset);
    const pEnd = part.center.clone();
    if (pStart.distanceTo(pEnd) > 0.5) {
      const pts = [pStart, pEnd];
      const geom = new THREE.BufferGeometry().setFromPoints(pts);
      const line = new THREE.Line(
        geom,
        new THREE.LineDashedMaterial({ color: 0x31b48a, dashSize: 4, gapSize: 2.5, transparent: true, opacity: 0.85 }),
      );
      line.computeLineDistances();
      this.guide.add(line);
      const dot = new THREE.Mesh(
        new THREE.SphereGeometry(1.6, 12, 12),
        new THREE.MeshBasicMaterial({ color: 0x31b48a }),
      );
      dot.position.copy(pEnd);
      this.guide.add(dot);
    }
  }

  _checkCollisions(carrierId, u) {
    const pspec = this.assembly?.parts?.[carrierId];
    if (!pspec) return;
    this.root.updateMatrixWorld(true);
    const movingIds = new Set([carrierId, ...(pspec.riders || [])]);
    const movingParts = this.parts.filter((p) => p.group.visible && movingIds.has(p.name));
    const obstacleParts = this.parts.filter((p) => p.group.visible && p.kind !== 'cable' && !movingIds.has(p.name));

    const hits = new Set();
    for (const mp of movingParts) {
      for (const mA of mp.meshes) {
        if (!mA.geometry.boundsTree) continue;
        _boxA.copy(mA.geometry.boundingBox).applyMatrix4(mA.matrixWorld);
        for (const op of obstacleParts) {
          if (hits.has(op.name)) continue;
          for (const mB of op.meshes) {
            if (!mB.geometry.boundsTree) continue;
            _boxB.copy(mB.geometry.boundingBox).applyMatrix4(mB.matrixWorld);
            if (!_boxA.intersectsBox(_boxB)) continue;
            _mInv.copy(mA.matrixWorld).invert();
            _mRel.multiplyMatrices(_mInv, mB.matrixWorld);
            if (mA.geometry.boundsTree.intersectsGeometry(mB.geometry, _mRel)) {
              hits.add(op.name);
              break;
            }
          }
        }
      }
    }

    const isDetentContact = Boolean(
      hits.size > 0
      && pspec.expect_detent
      && pspec.detent_fraction != null
      && u <= 1.02
      && Math.abs(u - pspec.detent_fraction) <= 0.16,
    );

    this._collidingParts.clear();
    this._detentHighlight = isDetentContact;
    if (hits.size > 0) {
      for (const id of movingIds) this._collidingParts.add(id);
      for (const id of hits) this._collidingParts.add(id);
    }

    const pose = this._evalPartPose(pspec, u);
    const travelMm = u * (pspec.total_travel_mm || 0);
    if (this.onDragState) {
      this.onDragState({
        partId: carrierId,
        u,
        travelMm,
        totalTravelMm: pspec.total_travel_mm || 0,
        angleDeg: pose.angleDeg,
        collisions: [...hits],
        isDetentContact,
        expectDetent: pspec.expect_detent,
      });
    }
  }

  // ---- picking & dragging ------------------------------------------------------

  _raycastPart(e) {
    const rect = this.renderer.domElement.getBoundingClientRect();
    this.pointer.set(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1);
    this._pickAt = { x: e.clientX - rect.left, y: e.clientY - rect.top };
    this.raycaster.setFromCamera(this.pointer, this.camera);
    const meshes = this.parts.filter((p) => p.group.visible && p.kind !== 'cable').flatMap((p) => p.meshes);
    const hits = this.raycaster.intersectObjects(meshes, false)
      .filter((h) => this.section.constant > 1e5 || h.point.z <= this.section.constant);
    return hits.length ? hits[0].object.userData.part : null;
  }

  _pointerDown(e) {
    if (!this.dragMode || e.button !== 0 || !this.assembly) return;
    const hit = this._raycastPart(e);
    if (!hit) return;
    const pspec = this.assembly.parts?.[hit.name];
    if (!pspec) return;
    const carrierId = pspec.rides_with || hit.name;
    if (!this.assembly.parts?.[carrierId]?.steps?.length) return;

    this.selectDragPart(carrierId);
    this.controls.enabled = false;
    this.renderer.domElement.setPointerCapture(e.pointerId);
    this.renderer.domElement.style.cursor = 'grabbing';
    this._dragActive = {
      carrierId,
      pointerId: e.pointerId,
      lastX: e.clientX,
      lastY: e.clientY,
    };
  }

  _pointerMove(e) {
    if (this._dragActive && e.pointerId === this._dragActive.pointerId) {
      const dx = e.clientX - this._dragActive.lastX;
      const dy = e.clientY - this._dragActive.lastY;
      this._dragActive.lastX = e.clientX;
      this._dragActive.lastY = e.clientY;
      const carrierId = this._dragActive.carrierId;
      const pspec = this.assembly.parts[carrierId];
      const part = this._partsById.get(carrierId);
      const uCur = this._dragProgress.get(carrierId) ?? 1;
      const { segIdx } = this._evalPartPose(pspec, Math.max(0, Math.min(1, uCur)));
      const step = pspec.steps[Math.max(0, segIdx)];
      const segSpan = Math.max(step.t_end - step.t_start, 1e-6);
      const deltaLen = Math.hypot(...step.delta);
      let du = 0;

      if (deltaLen > 0.5) {
        // Project the 3D insertion vector into screen pixels so drag follows the cursor naturally
        const rect = this.renderer.domElement.getBoundingClientRect();
        const p0 = part.center.clone().add(part.group.position).project(this.camera);
        const p1 = part.center.clone().add(part.group.position).add(new THREE.Vector3(...step.delta)).project(this.camera);
        const sx = (p1.x - p0.x) * rect.width * 0.5;
        const sy = -(p1.y - p0.y) * rect.height * 0.5;
        const sLen2 = sx * sx + sy * sy;
        if (sLen2 > 4) {
          du = ((dx * sx + dy * sy) / sLen2) * segSpan;
        }
      } else if (Math.abs(step.rotation_deg) > 1e-3) {
        // Pure rotary step (e.g. twist-lock dome): horizontal drag drives twist smoothly
        du = (dx / 120) * segSpan;
      }

      this.setDragProgress(uCur + du, carrierId);
      return;
    }
    const rect = this.renderer.domElement.getBoundingClientRect();
    this.pointer.set(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1);
    this._pickAt = { x: e.clientX - rect.left, y: e.clientY - rect.top };
    this._pickPending = true;
  }

  _pointerUp(e) {
    if (!this._dragActive || e.pointerId !== this._dragActive.pointerId) return;
    const carrierId = this._dragActive.carrierId;
    this._dragActive = null;
    this.controls.enabled = true;
    try { this.renderer.domElement.releasePointerCapture(e.pointerId); } catch { /* ignore */ }
    this.renderer.domElement.style.cursor = this.dragMode ? 'grab' : '';
    // Gently snap detent parts into seated if released right on the detent seat
    const pspec = this.assembly?.parts?.[carrierId];
    const u = this._dragProgress.get(carrierId) ?? 1;
    if (pspec?.expect_detent && u >= 0.96 && u <= 1.03) {
      this.setDragProgress(1, carrierId);
    }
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

  _loop(now = performance.now()) {
    this._raf = requestAnimationFrame(this._loop);
    if (document.hidden) { this._lastFrameMs = now; return; }
    if (this._asmPlaying && this.assembly) {
      const dt = Math.min(0.1, Math.max(0, (now - (this._lastFrameMs || now)) / 1000));
      this._lastFrameMs = now;
      const next = this._asmTime + dt / Math.max(1, this.assembly.duration_s || 6);
      if (next >= 1) {
        this._asmPlaying = false;
        this.setAssemblyTime(1);
      } else {
        this.setAssemblyTime(next);
      }
    } else {
      this._lastFrameMs = now;
    }
    if (this._pickPending && !this._dragActive) this._pick();
    this.controls.update();
    this.renderer.render(this.scene, this.camera);
  }

  stats() {
    let tris = 0;
    for (const p of this.parts) for (const m of p.meshes) tris += m.geometry.attributes.position.count / 3;
    return { size: this.size, triangles: Math.round(tris), parts: this.parts.length };
  }

  inspectState() {
    this.root.updateMatrixWorld(true);
    const parts = {};
    for (const p of this.parts) {
      const box = new THREE.Box3().setFromObject(p.group);
      const pos = p.group.position;
      parts[p.name] = {
        name: p.name,
        kind: p.kind,
        visible: p.group.visible,
        position: [pos.x, pos.y, pos.z],
        worldMin: box.isEmpty() ? null : [box.min.x, box.min.y, box.min.z],
        worldMax: box.isEmpty() ? null : [box.max.x, box.max.y, box.max.z],
        emissiveHex: p.meshes.map((m) => m.material.emissive.getHex()),
      };
    }
    return {
      asmTime: this._asmTime,
      asmPlaying: this._asmPlaying,
      dragMode: this.dragMode,
      dragSelected: this._dragSelected,
      dragProgress: Object.fromEntries(this._dragProgress),
      collidingParts: [...this._collidingParts],
      detentHighlight: this._detentHighlight,
      parts,
    };
  }

  capturePngDataUrl() {
    this.controls.update();
    this.renderer.render(this.scene, this.camera);
    return this.renderer.domElement.toDataURL('image/png');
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
