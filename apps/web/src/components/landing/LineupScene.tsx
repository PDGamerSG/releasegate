"use client";

import { Suspense, useEffect, useMemo, useRef, useState, type RefObject } from "react";
import * as THREE from "three";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import {
  AccumulativeShadows,
  Environment,
  Grid,
  Lightformer,
  PerformanceMonitor,
  RandomizedLight,
  useGLTF,
} from "@react-three/drei";
import { Bloom, EffectComposer, N8AO, Noise, SMAA, ToneMapping, Vignette } from "@react-three/postprocessing";
import { ToneMappingMode } from "postprocessing";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

/*
  The SWGR-A lineup from submittal 26 23 00-003 Rev B (synthetic), modelled in Blender by
  scripts/blender/switchgear.py and loaded as a meshopt-compressed GLB. On load a scan
  sweeps the lineup from the auxiliary section to the main and each breaker lamp comes on
  green as it is checked. At the main the scan stops: the main breaker's trip unit shows
  3200 A against the 4000 A on PO Rev 3, the red lamp lights and the main bus behind the
  open auxiliary door glows red.

  It is drawn as a scale model on a drafting floor: warm white clay with ink edge lines,
  dark breakers and trim, a grid underfoot and a baseline naming each section, so the hero
  reads as the drawing the reviewer checked rather than as a product shot.
*/

const MODEL_URL = "/models/swgr-a.glb";
const BG = "#0f0e0c";

const GREEN = new THREE.Color("#3fcf8e");
const RED = new THREE.Color("#ff4a43");
const AMBER = new THREE.Color("#f2a93b");
const LENS_OFF = new THREE.Color("#2a2620");
const INK = "#17150f";

// Lineup geometry in scene units (metres), from the Blender script.
const HALF_WIDTH = 1.956; // the lineup spans x = -1.956 .. 1.956, main at +x
const FRONT_Z = 0.762;
const IN = 0.0254;
/** Sections left to right with their widths, as in scripts/blender/switchgear.py. */
const SECTIONS: [string, number][] = [
  ["AUX", 22 * IN],
  ["F4", 22 * IN],
  ["F3", 22 * IN],
  ["F2", 22 * IN],
  ["F1", 22 * IN],
  ["MAIN", 44 * IN],
];
/** The baseline in front of the lineup that names each section. */
const BASELINE_Z = FRONT_Z + 0.42;

const CAMERA_START = new THREE.Vector3(5.5, 2.05, 7.5);
const CAMERA_END = new THREE.Vector3(3.0, 1.5, 3.6);
const LOOK_START = new THREE.Vector3(-0.15, 1.05, 0);
const LOOK_END = new THREE.Vector3(1.05, 1.2, 0.35);
const FOV = 30;
/** Half the horizontal view, in tangent terms: the lineup keeps the same share of the width at any wide aspect. */
const HALF_TAN_H = Math.tan(THREE.MathUtils.degToRad(FOV / 2)) * 2.0;

const scratch = {
  v: new THREE.Vector3(),
  look: new THREE.Vector3(),
  cam: new THREE.Vector3(),
  c: new THREE.Color(),
};

export interface SceneProps {
  /** Scroll progress through the hero, 0 to 1. */
  progress: RefObject<number>;
  reduced: boolean;
  /**
   * Places the DOM callout each frame, in canvas pixels: the leader starts at the main
   * breaker and ends just below the lineup's base.
   */
  placeCallout: (x: number, y: number, baseY: number, visible: boolean) => void;
  /** Fraction of the canvas width to push the lineup right, so it clears the copy. */
  shift: number;
  onReady?: () => void;
}

function smooth(t: number) {
  const c = Math.min(1, Math.max(0, t));
  return c * c * (3 - 2 * c);
}

/** Copies an attribute into a plain Float32 one, undoing glTF quantization. */
function floatAttribute(a: THREE.BufferAttribute | THREE.InterleavedBufferAttribute, size: number) {
  const out = new Float32Array(a.count * size);
  for (let i = 0; i < a.count; i++) {
    out[i * size] = a.getX(i);
    out[i * size + 1] = a.getY(i);
    if (size > 2) out[i * size + 2] = a.getZ(i);
  }
  return new THREE.BufferAttribute(out, size);
}

/** A soft radial glow for lamp halos. */
function makeGlowTexture(): THREE.CanvasTexture {
  const c = document.createElement("canvas");
  c.width = c.height = 64;
  const g = c.getContext("2d");
  if (g) {
    const grd = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    grd.addColorStop(0, "rgba(255,255,255,1)");
    grd.addColorStop(0.18, "rgba(255,255,255,0.55)");
    grd.addColorStop(0.5, "rgba(255,255,255,0.12)");
    grd.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = grd;
    g.fillRect(0, 0, 64, 64);
  }
  return new THREE.CanvasTexture(c);
}

interface Lamp {
  mat: THREE.MeshStandardMaterial;
  halo: THREE.SpriteMaterial;
  section: number;
  color: THREE.Color;
  clearOnFault: boolean;
}

interface Rig {
  root: THREE.Group;
  lamps: Lamp[];
  mainRed: Lamp[];
  mainAmber: Lamp | null;
  bus: THREE.MeshStandardMaterial;
  door: THREE.Object3D | null;
  trip: TripDisplay;
  anchor: THREE.Vector3;
}

/** Section index along the scan, 0 for the auxiliary section at the far left. */
const SECTION_ORDER = ["AUX", "F4", "F3", "F2", "F1", "MAIN"];

/**
 * Turns the loaded glTF into a light rig: static parts are merged into one mesh per
 * material (about 25 draw calls instead of nearly 700), and the parts the story animates
 * keep their own materials.
 */
function buildRig(scene: THREE.Group, trip: TripDisplay, meter: THREE.Texture): Rig {
  const src = scene.clone(true);
  src.updateMatrixWorld(true);
  const door = src.getObjectByName("AuxDoor") ?? null;
  const root = new THREE.Group();

  const isUnder = (o: THREE.Object3D, ancestor: THREE.Object3D | null) => {
    for (let p: THREE.Object3D | null = o; p; p = p.parent) if (p === ancestor) return true;
    return false;
  };

  const groups = new Map<THREE.Material, THREE.BufferGeometry[]>();
  const live: THREE.Mesh[] = [];
  src.traverse((o) => {
    if (!(o instanceof THREE.Mesh)) return;
    const n = o.name;
    const animated =
      (n.startsWith("Lamp_") && !n.endsWith("_bezel")) || n.startsWith("MainBus_") || n === "MainTripDisplay" || n === "MeterScreen" || isUnder(o, door);
    if (animated) {
      live.push(o);
      return;
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", floatAttribute(o.geometry.getAttribute("position"), 3));
    const normal = o.geometry.getAttribute("normal");
    if (normal) g.setAttribute("normal", floatAttribute(normal, 3));
    else g.computeVertexNormals();
    if (o.geometry.index) g.setIndex(new THREE.BufferAttribute(new Uint32Array(o.geometry.index.array), 1));
    g.applyMatrix4(o.matrixWorld);
    const mat = o.material as THREE.Material;
    groups.set(mat, [...(groups.get(mat) ?? []), g]);
  });

  for (const [mat, geos] of groups) {
    const merged = mergeGeometries(geos, false);
    if (!merged) continue;
    const m = new THREE.Mesh(merged, tuneMaterial(mat as THREE.MeshStandardMaterial));
    m.castShadow = true;
    m.receiveShadow = true;
    root.add(m);
    if (INKED.has(mat.name)) root.add(inkEdges(merged));
  }

  // The auxiliary door keeps its hierarchy so the page can swing it on its hinge.
  if (door) {
    door.removeFromParent();
    const inked: THREE.Mesh[] = [];
    door.traverse((o) => {
      if (o instanceof THREE.Mesh) {
        if (INKED.has((o.material as THREE.Material).name)) inked.push(o);
        o.material = tuneMaterial(o.material as THREE.MeshStandardMaterial);
        o.castShadow = true;
      }
    });
    for (const o of inked) o.add(inkEdges(o.geometry));
    root.add(door);
  }

  const lamps: Rig["lamps"] = [];
  const mainRed: Lamp[] = [];
  const glow = makeGlowTexture();
  let mainAmber: Lamp | null = null;
  const bus = new THREE.MeshStandardMaterial({ color: "#d2d6d9", metalness: 1, roughness: 0.22, emissive: RED, emissiveIntensity: 0 });

  for (const o of live) {
    if (isUnder(o, door)) continue;
    o.removeFromParent();
    o.applyMatrix4(o.matrixWorld.clone().multiply(new THREE.Matrix4().copy(o.matrix).invert()));
    root.add(o);
    const n = o.name;
    if (n.startsWith("Lamp_")) {
      const mat = new THREE.MeshStandardMaterial({ color: LENS_OFF, emissive: LENS_OFF, emissiveIntensity: 0, roughness: 0.15, toneMapped: false });
      o.material = mat;
      const [, section, which] = n.split("_");
      const isMain = section === "MAIN";
      const halo = new THREE.SpriteMaterial({ map: glow, color: GREEN, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false });
      const sprite = new THREE.Sprite(halo);
      sprite.position.copy(o.getWorldPosition(new THREE.Vector3())).add(new THREE.Vector3(0, 0, 0.02));
      const big = isMain && (which === "Red" || which === "Cell");
      sprite.scale.setScalar(big ? 0.26 : 0.12);
      root.add(sprite);
      const lamp: Lamp = { mat, halo, section: SECTION_ORDER.indexOf(isMain ? "MAIN" : section), color: GREEN, clearOnFault: isMain };
      if (isMain && (which === "Red" || which === "Cell")) mainRed.push({ ...lamp, color: RED });
      else if (isMain && which === "Amber") mainAmber = { ...lamp, color: AMBER };
      else lamps.push(lamp);
    } else if (n.startsWith("MainBus_")) {
      o.material = bus;
    } else if (n === "MainTripDisplay") {
      o.material = new THREE.MeshBasicMaterial({ map: trip.texture, toneMapped: false });
    } else if (n === "MeterScreen") {
      o.material = new THREE.MeshBasicMaterial({ map: meter, toneMapped: false, color: new THREE.Color(1.2, 1.2, 1.2) });
    }
  }

  const a = src.getObjectByName("Anchor_MainBreaker");
  const anchor = a ? a.getWorldPosition(new THREE.Vector3()) : new THREE.Vector3(1.5, 1.2, FRONT_Z);
  return { root, lamps, mainRed, mainAmber, bus, door, trip, anchor };
}

/** Materials whose creases are drawn as ink lines, like a line drawing laid over the model. */
const INKED = new Set(["PaintANSI61", "BaseChannel"]);
const inkLine = new THREE.LineBasicMaterial({ color: INK, transparent: true, opacity: 0.7 });

function inkEdges(geometry: THREE.BufferGeometry): THREE.LineSegments {
  const lines = new THREE.LineSegments(new THREE.EdgesGeometry(geometry, 40), inkLine);
  lines.renderOrder = 1;
  return lines;
}

const tuned = new Map<THREE.Material, THREE.Material>();

/** Adjusts the exported materials for the studio lighting, once per material. */
function tuneMaterial(mat: THREE.MeshStandardMaterial): THREE.Material {
  const hit = tuned.get(mat);
  if (hit) return hit;
  let out: THREE.Material = mat;
  switch (mat.name) {
    case "PaintANSI61": {
      // Model clay: warm white, matte, with a faint sheen so the doors still read.
      out = new THREE.MeshPhysicalMaterial({
        name: mat.name,
        color: "#ece5d6",
        roughness: 0.72,
        metalness: 0,
        clearcoat: 0.12,
        clearcoatRoughness: 0.6,
        envMapIntensity: 0.9,
      });
      break;
    }
    case "PaintInterior":
      mat.color.set("#a69d8c");
      break;
    case "BaseChannel":
      mat.color.set("#1c1a16");
      mat.metalness = 0;
      break;
    case "WarningOrange":
    case "FloorTape":
      mat.color.set("#e8592a");
      break;
    case "Zinc":
      mat.color.set("#8f877a");
      break;
    case "Display":
      mat.emissiveIntensity = 1.4;
      mat.toneMapped = false;
      break;
    case "Chrome":
      mat.roughness = 0.12;
      mat.envMapIntensity = 1.4;
      break;
    case "BusSilver":
      mat.roughness = 0.2;
      break;
  }
  tuned.set(mat, out);
  return out;
}

interface TripDisplay {
  texture: THREE.CanvasTexture;
  draw: (fault: number, blink: boolean) => void;
}

/** The main breaker's trip unit screen, drawn on a canvas. */
function makeTripDisplay(): TripDisplay {
  const c = document.createElement("canvas");
  c.width = 256;
  c.height = 136;
  const g = c.getContext("2d");
  const texture = new THREE.CanvasTexture(c);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 4;
  let last = "";
  const draw = (fault: number, blink: boolean) => {
    const key = `${fault > 0.5}-${blink}`;
    if (!g || key === last) return;
    last = key;
    g.fillStyle = "#061310";
    g.fillRect(0, 0, c.width, c.height);
    const faulted = fault > 0.5;
    g.font = "600 22px ui-monospace, Menlo, monospace";
    g.fillStyle = faulted ? "#ff8a80" : "#8ef0c4";
    g.fillText(faulted ? "CONFIG MISMATCH" : "LT PICKUP", 14, 34);
    g.font = "700 54px ui-monospace, Menlo, monospace";
    g.fillStyle = faulted ? "#ffd0cc" : "#d8fff0";
    g.fillText("3200A", 14, 92);
    g.font = "600 20px ui-monospace, Menlo, monospace";
    g.fillStyle = faulted ? (blink ? "#ff5a52" : "#7a2a27") : "#4fa784";
    g.fillText(faulted ? "PO REV 3: 4000A" : "3200AF  65kA", 14, 124);
    texture.needsUpdate = true;
  };
  draw(0, false);
  return { texture, draw };
}

/** The multifunction meter screen. */
function makeMeterTexture(): THREE.CanvasTexture {
  const c = document.createElement("canvas");
  c.width = 224;
  c.height = 168;
  const g = c.getContext("2d");
  if (g) {
    g.fillStyle = "#07140f";
    g.fillRect(0, 0, c.width, c.height);
    g.fillStyle = "#9df5cf";
    g.font = "600 18px ui-monospace, Menlo, monospace";
    const rows = [
      ["V L-L", "480.6"],
      ["I AVG", "1,904"],
      ["kW", "1,412"],
      ["PF", "0.97"],
    ];
    rows.forEach(([k, v], i) => {
      g.globalAlpha = 0.6;
      g.fillText(k, 12, 34 + i * 38);
      g.globalAlpha = 1;
      g.textAlign = "right";
      g.fillText(v, 212, 34 + i * 38);
      g.textAlign = "left";
    });
  }
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

function setLamp(l: Lamp, on: number, strength: number) {
  l.mat.color.copy(LENS_OFF).lerp(l.color, Math.min(1, on) * 0.6);
  l.mat.emissive.copy(l.color);
  l.mat.emissiveIntensity = on * strength;
  l.halo.color.copy(l.color);
  l.halo.opacity = Math.min(1, on) * 0.9;
}

function Lineup({ progress, reduced, placeCallout, shift, onReady }: SceneProps) {
  const { scene } = useGLTF(MODEL_URL, false, true);
  const trip = useMemo(() => makeTripDisplay(), []);
  const meter = useMemo(() => makeMeterTexture(), []);
  const rig = useMemo(() => buildRig(scene as THREE.Group, trip, meter), [scene, trip, meter]);
  // The frame loop animates the rig's objects in place, so it reads them through a ref.
  const live = useRef(rig);
  const redLight = useRef<THREE.PointLight>(null);
  const busLight = useRef<THREE.PointLight>(null);
  const scan = useRef<THREE.Mesh>(null);
  const scanMat = useRef<THREE.MeshBasicMaterial>(null);
  const start = useRef<number | null>(null);
  const labels = useRef<HTMLSpanElement[]>([]);
  const baseline = useMemo(() => baselineGeometry(), []);
  const size = useThree((s) => s.size);
  const get = useThree((s) => s.get);

  useEffect(() => {
    onReady?.();
  }, [onReady]);

  // Section names are plain DOM over the canvas, placed each frame, so they stay crisp text.
  useEffect(() => {
    const host = get().gl.domElement.parentElement;
    if (!host) return;
    const els = SECTION_MARKS.labels.map((m) => {
      const el = document.createElement("span");
      el.className = "scene-label";
      el.textContent = m.name;
      el.dataset.state = "idle";
      el.setAttribute("aria-hidden", "true");
      host.appendChild(el);
      return el;
    });
    labels.current = els;
    return () => {
      els.forEach((el) => el.remove());
      labels.current = [];
    };
  }, [get]);

  // Push the lineup into the right-hand part of the frame on wide screens, and hold the
  // horizontal field of view so the lineup takes the same share of the width at any aspect.
  useEffect(() => {
    const cam = get().camera as THREE.PerspectiveCamera;
    const aspect = size.width / size.height;
    cam.fov = aspect < 1.05 ? FOV : THREE.MathUtils.clamp(THREE.MathUtils.radToDeg(2 * Math.atan(HALF_TAN_H / aspect)), 26, 40);
    if (shift > 0) cam.setViewOffset(size.width, size.height, -size.width * shift, 0, size.width, size.height);
    else cam.clearViewOffset();
    cam.updateProjectionMatrix();
  }, [get, size, shift]);

  useEffect(() => {
    live.current = rig;
  }, [rig]);

  useFrame((state) => {
    const rig = live.current;
    const now = state.clock.elapsedTime;
    if (start.current === null) start.current = now;
    const t = reduced ? 99 : now - start.current;
    const p = smooth(progress.current ?? 0);

    // The scan sweeps from the auxiliary end to the main, 0.6 s to 2.6 s.
    const sweep = smooth((t - 0.6) / 2.0);
    if (scan.current && scanMat.current) {
      scan.current.position.x = THREE.MathUtils.lerp(-HALF_WIDTH - 0.2, HALF_WIDTH - 0.45, sweep);
      scanMat.current.opacity = sweep > 0.001 && sweep < 0.999 ? 0.55 * Math.sin(sweep * Math.PI) : 0;
    }

    // At the main the configuration check fails.
    const fault = smooth((t - 2.8) / 0.35);
    const pulse = reduced ? 1 : 0.78 + 0.22 * Math.sin(now * 2.4);

    // Each section's lamps come on green as the scan passes it.
    for (const l of rig.lamps) {
      const passAt = 0.6 + (l.section / (SECTION_ORDER.length - 1)) * 2.0;
      setLamp(l, smooth((t - passAt) / 0.3) * (l.clearOnFault ? 1 - fault : 1), 4);
    }
    for (const l of rig.mainRed) setLamp(l, fault * pulse, 7);
    if (rig.mainAmber) setLamp(rig.mainAmber, smooth((t - 2.5) / 0.3) * (1 - fault), 5);

    // The baseline labels follow the scan: checked sections turn green, the failed main red.
    SECTION_MARKS.labels.forEach((m, i) => {
      const el = labels.current[i];
      if (!el) return;
      const passAt = 0.6 + (i / (SECTIONS.length - 1)) * 2.0;
      const next = m.name === "MAIN" ? (fault > 0.5 ? "fault" : "idle") : t > passAt ? "pass" : "idle";
      if (el.dataset.state !== next) el.dataset.state = next;
      const q = scratch.v.set(m.x, 0.004, BASELINE_Z + 0.2).project(state.camera);
      el.style.transform = `translate3d(${((q.x * 0.5 + 0.5) * state.size.width).toFixed(1)}px, ${((-q.y * 0.5 + 0.5) * state.size.height).toFixed(1)}px, 0) translate(-50%, -50%)`;
    });
    rig.bus.emissiveIntensity = fault * 0.35 * pulse;
    rig.trip.draw(fault, Math.floor(now * 1.6) % 2 === 0 || reduced);
    if (redLight.current) redLight.current.intensity = fault * 0.9 * pulse;
    if (busLight.current) busLight.current.intensity = fault * 0.6 * pulse;

    // The auxiliary door swings wider as the page scrolls.
    if (rig.door) rig.door.rotation.y = THREE.MathUtils.lerp(-1.15, -1.7, p);

    const a = scratch.v.copy(rig.anchor).project(state.camera);
    const ax = (a.x * 0.5 + 0.5) * state.size.width;
    const ay = (-a.y * 0.5 + 0.5) * state.size.height;
    const b = scratch.v.set(rig.anchor.x, 0, rig.anchor.z + 0.95).project(state.camera);
    placeCallout(ax, ay, (-b.y * 0.5 + 0.5) * state.size.height, t > 3.2 && p < 0.5);

    // Camera: a slow idle drift and pointer parallax at rest, closer to the main on scroll.
    const narrow = state.size.width < state.size.height * 1.05;
    const drift = reduced ? 0 : Math.sin(now * 0.12) * 0.25;
    const px = reduced ? 0 : state.pointer.x * 0.35;
    const py = reduced ? 0 : state.pointer.y * 0.18;
    const target = scratch.cam.lerpVectors(CAMERA_START, CAMERA_END, p);
    if (narrow) target.multiplyScalar(1.55);
    target.x += px + drift;
    target.y += py;
    state.camera.position.lerp(target, reduced ? 1 : 0.045);
    const look = scratch.look.lerpVectors(LOOK_START, LOOK_END, p);
    if (narrow) look.set(0.2, 1.0, 0);
    state.camera.lookAt(look);
  });

  return (
    <group>
      <primitive object={rig.root} />
      {/* Red spill from the failed main, and from the bus behind the open door. */}
      <pointLight ref={redLight} position={[1.2, 1.55, FRONT_Z + 0.25]} color="#ff3b30" intensity={0} distance={1.1} decay={2} />
      <pointLight ref={busLight} position={[-1.7, 1.65, 0.1]} color="#ff3b30" intensity={0} distance={0.9} decay={2} />
      {/* The baseline under the lineup; the section names are DOM labels placed on it. */}
      <lineSegments geometry={baseline}>
        <lineBasicMaterial color="#8a8274" transparent opacity={0.65} />
      </lineSegments>
      {/* The scan: a thin sheet of signal-orange light. */}
      <mesh ref={scan} position={[0, 1.2, 0.2]} rotation={[0, Math.PI / 2, 0]}>
        <planeGeometry args={[1.9, 2.7]} />
        <meshBasicMaterial ref={scanMat} color="#ff7a45" transparent opacity={0} blending={THREE.AdditiveBlending} depthWrite={false} side={THREE.DoubleSide} toneMapped={false} />
      </mesh>
    </group>
  );
}

/** Warm key from high on the right, falling off along the lineup toward the auxiliary end. */
function KeyLight() {
  const target = useMemo(() => {
    const o = new THREE.Object3D();
    o.position.set(1.5, 0.95, 0.5);
    return o;
  }, []);
  return (
    <>
      <primitive object={target} />
      <spotLight position={[4.8, 6.2, 5.6]} angle={0.3} penumbra={1} intensity={190} decay={2} color="#fff1df" target={target} />
    </>
  );
}

/** A matte drafting floor with a fine grid that fades into the dark. */
function Floor() {
  return (
    <group>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.002, 0]} receiveShadow>
        <planeGeometry args={[60, 60]} />
        <meshStandardMaterial color="#14120f" roughness={0.95} metalness={0} />
      </mesh>
      <Grid
        position={[0, 0.001, 0]}
        args={[40, 40]}
        cellSize={0.25}
        cellThickness={0.6}
        cellColor="#2c2821"
        sectionSize={1}
        sectionThickness={1}
        sectionColor="#4a4336"
        fadeDistance={16}
        fadeStrength={1.6}
        infiniteGrid
      />
    </group>
  );
}

/** Where each section's label sits, and where the ticks between sections fall. */
const SECTION_MARKS = (() => {
  let x = -HALF_WIDTH;
  const labels: { name: string; x: number }[] = [];
  const ticks: number[] = [x];
  for (const [name, w] of SECTIONS) {
    labels.push({ name, x: x + w / 2 });
    x += w;
    ticks.push(x);
  }
  return { labels, ticks };
})();

/** The baseline under the lineup: a ruled line with a tick at each section joint. */
function baselineGeometry(): THREE.BufferGeometry {
  const y = 0.004;
  const pts: number[] = [-HALF_WIDTH - 0.25, y, BASELINE_Z, HALF_WIDTH + 0.25, y, BASELINE_Z];
  for (const x of SECTION_MARKS.ticks) pts.push(x, y, BASELINE_Z - 0.07, x, y, BASELINE_Z + 0.07);
  // Leaders from the baseline back to the front of the base at each end.
  for (const x of [-HALF_WIDTH, HALF_WIDTH]) pts.push(x, y, FRONT_Z + 0.05, x, y, BASELINE_Z - 0.07);
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
  return g;
}

function Studio() {
  return (
    <Environment resolution={256} frames={1} background={false} environmentIntensity={0.42}>
      {/* Overhead softbox, a warm key from the right, a cool rim from the left. */}
      <Lightformer form="rect" intensity={2.2} position={[0, 6, 3]} scale={[12, 3, 1]} target={[0, 0, 0]} />
      <Lightformer form="rect" intensity={3} position={[7, 2.5, 5]} scale={[2.5, 7, 1]} color="#fff4e6" target={[0, 1, 0]} />
      <Lightformer form="rect" intensity={1.6} position={[-7, 2.5, 2]} scale={[2, 7, 1]} color="#ffd2b0" target={[0, 1, 0]} />
      <Lightformer form="rect" intensity={0.5} position={[0, 2, -8]} scale={[14, 4, 1]} color="#f3e4cf" target={[0, 1, 0]} />
      <Lightformer form="ring" intensity={1.2} position={[3, 4, 7]} scale={2.5} target={[0, 1, 0]} />
    </Environment>
  );
}

function Shadows() {
  return (
    <AccumulativeShadows temporal frames={90} alphaTest={0.82} opacity={0.9} scale={14} color="#000000" colorBlend={2} position={[0, 0.002, 0]}>
      <RandomizedLight amount={8} radius={4} ambient={0.55} intensity={1.1} position={[3.5, 7, 4.5]} bias={0.0005} mapSize={1024} />
    </AccumulativeShadows>
  );
}

export default function LineupScene({ active, ...props }: SceneProps & { active: boolean }) {
  const [quality, setQuality] = useState<"high" | "low">("high");
  return (
    <Canvas
      frameloop={active ? "always" : "never"}
      dpr={quality === "high" ? [1, 1.6] : 1}
      shadows
      camera={{ position: CAMERA_START.toArray(), fov: FOV, near: 0.1, far: 60 }}
      gl={{ antialias: false, powerPreference: "high-performance", stencil: false }}
      // Read the pointer from the whole page, so parallax works under the overlaid copy.
      eventSource={typeof document === "undefined" ? undefined : document.body}
      eventPrefix="client"
      aria-hidden
    >
      <color attach="background" args={[BG]} />
      <fog attach="fog" args={[BG, 9, 21]} />
      <PerformanceMonitor onDecline={() => setQuality("low")} flipflops={2} onFallback={() => setQuality("low")} />
      <ambientLight intensity={0.05} />
      <directionalLight position={[4, 7, 5]} intensity={0.35} color="#f6f1e8" />
      <KeyLight />
      <Studio />
      <Suspense fallback={null}>
        <Lineup {...props} />
        <Shadows />
      </Suspense>
      <Floor />
      <EffectComposer multisampling={0} enableNormalPass={false}>
        {quality === "high" ? <N8AO aoRadius={0.45} distanceFalloff={0.6} intensity={2.4} quality="medium" halfRes /> : <></>}
        <Bloom mipmapBlur intensity={0.9} luminanceThreshold={1} luminanceSmoothing={0.2} radius={0.6} />
        <ToneMapping mode={ToneMappingMode.AGX} />
        <Vignette offset={0.28} darkness={0.55} />
        <Noise opacity={0.025} />
        <SMAA />
      </EffectComposer>
    </Canvas>
  );
}

useGLTF.preload(MODEL_URL, false, true);
