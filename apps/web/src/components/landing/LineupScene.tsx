"use client";

import { useCallback, useMemo, useRef, type RefObject } from "react";
import * as THREE from "three";
import { Canvas, useFrame } from "@react-three/fiber";
import { ContactShadows, Environment, Grid, Lightformer, RoundedBox } from "@react-three/drei";

/*
  A six-section 480 V switchgear lineup, after the front elevation on sheet E-102 of
  submittal 26 23 00-003 (synthetic): incoming main, four distribution sections and an
  auxiliary section. On load the gate sweeps the lineup and the pilot lamps come on
  green; then the main bus change is found and red runs down the bus from the main.
*/

const COUNT = 6;
const WIDTH = 0.9;
const PITCH = WIDTH + 0.018;
const HEIGHT = 2.3;
const DEPTH = 1.05;
const FRONT = DEPTH / 2;

const ENCLOSURE = "#a9aeb1"; // ANSI 61 light gray
const GREEN = new THREE.Color("#3fcf8e");
const RED = new THREE.Color("#f0524f");
const OFF = new THREE.Color("#2a2f33");

/** Section 1 (the incoming main) sits at the right, nearest the camera. */
const xOf = (i: number) => ((COUNT - 1) / 2 - i) * PITCH;

const CAMERA_START = new THREE.Vector3(6.5, 2.55, 8.7);
const CAMERA_END = new THREE.Vector3(2.5, 1.55, 4.6);
const LOOK_START = new THREE.Vector3(-2.35, 0.78, 0);
const LOOK_END = new THREE.Vector3(-0.3, 1.15, 0);
const CALLOUT_ANCHOR = new THREE.Vector3(xOf(0), HEIGHT + 0.02, FRONT - 0.1);

// Per-frame scratch objects. There is one scene per page, so module scope is safe.
const scratch = {
  anchor: new THREE.Vector3(),
  look: new THREE.Vector3(),
  camera: new THREE.Vector3(),
  lamp: new THREE.Color(),
};

interface SceneProps {
  /** Scroll progress through the hero, 0 to 1. */
  progress: RefObject<number>;
  reduced: boolean;
  /** Places the DOM label pinned to the main section, in canvas pixels, each frame. */
  placeCallout: (x: number, y: number, visible: boolean) => void;
}

function useGlowTexture() {
  return useMemo(() => {
    const c = document.createElement("canvas");
    c.width = c.height = 64;
    const g = c.getContext("2d");
    if (g) {
      const grd = g.createRadialGradient(32, 32, 0, 32, 32, 32);
      grd.addColorStop(0, "rgba(255,255,255,1)");
      grd.addColorStop(0.22, "rgba(255,255,255,0.5)");
      grd.addColorStop(1, "rgba(255,255,255,0)");
      g.fillStyle = grd;
      g.fillRect(0, 0, 64, 64);
    }
    return new THREE.CanvasTexture(c);
  }, []);
}

function smooth(t: number) {
  const c = Math.min(1, Math.max(0, t));
  return c * c * (3 - 2 * c);
}

function Louvers() {
  return (
    <group position={[0, HEIGHT - 0.22, FRONT + 0.006]}>
      {[0, 1, 2, 3].map((k) => (
        <mesh key={k} position={[0, -k * 0.045, 0]}>
          <boxGeometry args={[WIDTH * 0.62, 0.012, 0.012]} />
          <meshStandardMaterial color="#5d6468" metalness={0.5} roughness={0.5} />
        </mesh>
      ))}
    </group>
  );
}

function Door({ y, h, handle = true }: { y: number; h: number; handle?: boolean }) {
  return (
    <group position={[0, y, FRONT + 0.008]}>
      <RoundedBox args={[WIDTH * 0.9, h, 0.016]} radius={0.006} smoothness={2}>
        <meshStandardMaterial color="#b4b8ba" metalness={0.35} roughness={0.55} />
      </RoundedBox>
      {handle && (
        <mesh position={[WIDTH * 0.34, 0, 0.018]} rotation={[0, 0, 0]}>
          <boxGeometry args={[0.025, Math.min(0.16, h * 0.4), 0.022]} />
          <meshStandardMaterial color="#1d2124" metalness={0.6} roughness={0.35} />
        </mesh>
      )}
    </group>
  );
}

interface LampRefs {
  onLamp: (index: number, material: THREE.MeshStandardMaterial | null) => void;
  onGlow: (index: number, material: THREE.SpriteMaterial | null) => void;
  glow: THREE.Texture;
}

function Lamp({ index, onLamp, onGlow, glow }: { index: number } & LampRefs) {
  return (
    <group position={[-WIDTH * 0.28, HEIGHT - 0.48, FRONT + 0.03]}>
      <mesh rotation={[Math.PI / 2, 0, 0]}>
        <cylinderGeometry args={[0.034, 0.034, 0.03, 24]} />
        <meshStandardMaterial
          ref={(m) => onLamp(index, m)}
          color={OFF}
          emissive={OFF}
          emissiveIntensity={0}
          roughness={0.25}
          toneMapped={false}
        />
      </mesh>
      <sprite position={[0, 0, 0.03]} scale={[0.36, 0.36, 1]}>
        <spriteMaterial
          ref={(m) => onGlow(index, m)}
          map={glow}
          color={GREEN}
          transparent
          opacity={0}
          blending={THREE.AdditiveBlending}
          depthWrite={false}
          toneMapped={false}
        />
      </sprite>
      <mesh position={[0.11, 0, 0]} rotation={[Math.PI / 2, 0, 0]}>
        <cylinderGeometry args={[0.03, 0.03, 0.025, 24]} />
        <meshStandardMaterial color="#3a3f43" roughness={0.4} />
      </mesh>
      {/* Engraved nameplate */}
      <mesh position={[0.08, -0.12, -0.012]}>
        <boxGeometry args={[0.3, 0.06, 0.006]} />
        <meshStandardMaterial color="#111315" roughness={0.6} />
      </mesh>
    </group>
  );
}

function Section({ index, doorRef, ...lampRefs }: { index: number; doorRef?: RefObject<THREE.Group | null> } & LampRefs) {
  const isMain = index === 0;
  const isAux = index === COUNT - 1;

  return (
    <group position={[xOf(index), 0, 0]}>
      {/* Plinth */}
      <mesh position={[0, 0.05, 0]}>
        <boxGeometry args={[WIDTH, 0.1, DEPTH * 0.96]} />
        <meshStandardMaterial color="#202427" roughness={0.8} />
      </mesh>
      {/* Enclosure shell */}
      <RoundedBox args={[WIDTH, HEIGHT - 0.1, DEPTH]} radius={0.012} smoothness={2} position={[0, 0.1 + (HEIGHT - 0.1) / 2, 0]}>
        <meshStandardMaterial color={ENCLOSURE} metalness={0.3} roughness={0.58} />
      </RoundedBox>
      <Louvers />
      <Lamp index={index} {...lampRefs} />

      {isAux ? (
        <>
          {/* Dark interior with vertical and horizontal copper bus */}
          <mesh position={[0, 1.1, FRONT - 0.002]}>
            <planeGeometry args={[WIDTH * 0.86, 1.72]} />
            <meshStandardMaterial color="#0d0f11" roughness={1} />
          </mesh>
          {[-0.18, 0, 0.18].map((dx) => (
            <mesh key={`v${dx}`} position={[dx, 1.1, FRONT - 0.12]}>
              <boxGeometry args={[0.07, 1.6, 0.014]} />
              <meshStandardMaterial color="#c4875c" metalness={1} roughness={0.28} />
            </mesh>
          ))}
          {[1.62, 1.5, 1.38].map((y) => (
            <mesh key={`h${y}`} position={[0, y, FRONT - 0.2]}>
              <boxGeometry args={[WIDTH * 0.86, 0.06, 0.014]} />
              <meshStandardMaterial color="#b97a50" metalness={1} roughness={0.32} />
            </mesh>
          ))}
          {/* Door hinged on the far edge, swung open */}
          <group ref={doorRef} position={[-WIDTH * 0.45, 0, FRONT + 0.01]}>
            <group position={[WIDTH * 0.45, 1.1, 0]}>
              <RoundedBox args={[WIDTH * 0.9, 1.74, 0.018]} radius={0.006} smoothness={2}>
                <meshStandardMaterial color="#b4b8ba" metalness={0.35} roughness={0.55} />
              </RoundedBox>
            </group>
          </group>
        </>
      ) : isMain ? (
        <>
          <Door y={1.58} h={0.5} />
          <Door y={0.86} h={0.86} />
          {/* Multifunction power meter */}
          <mesh position={[-0.1, 1.62, FRONT + 0.02]}>
            <planeGeometry args={[0.2, 0.12]} />
            <meshStandardMaterial color="#0b1512" emissive="#7fe3b8" emissiveIntensity={0.35} />
          </mesh>
        </>
      ) : (
        <>
          <Door y={1.7} h={0.36} />
          <Door y={1.28} h={0.42} />
          <Door y={0.82} h={0.44} />
          <Door y={0.36} h={0.4} handle={false} />
        </>
      )}
    </group>
  );
}

function Lineup({ progress, reduced, placeCallout }: SceneProps) {
  const lamps = useRef<(THREE.MeshStandardMaterial | null)[]>([]);
  const glows = useRef<(THREE.SpriteMaterial | null)[]>([]);
  const glow = useGlowTexture();
  const door = useRef<THREE.Group>(null);
  const gate = useRef<THREE.Group>(null);
  const gateMat = useRef<THREE.MeshBasicMaterial>(null);
  const start = useRef<number | null>(null);
  const onLamp = useCallback((i: number, m: THREE.MeshStandardMaterial | null) => {
    lamps.current[i] = m;
  }, []);
  const onGlow = useCallback((i: number, m: THREE.SpriteMaterial | null) => {
    glows.current[i] = m;
  }, []);

  useFrame((state) => {
    const now = state.clock.elapsedTime;
    if (start.current === null) start.current = now;
    const t = reduced ? 99 : now - start.current;
    const p = smooth(progress.current ?? 0);

    // Gate sweep from the auxiliary section to the main, 0.4 s to 2.2 s.
    const sweep = smooth((t - 0.4) / 1.8);
    if (gate.current && gateMat.current) {
      gate.current.position.x = THREE.MathUtils.lerp(xOf(COUNT - 1) - 0.8, xOf(0) + 0.8, sweep);
      gateMat.current.opacity = sweep > 0 && sweep < 1 ? 0.22 : 0;
    }

    // Lamps: green as the gate passes, then red runs down the bus from the main.
    for (let i = 0; i < COUNT; i++) {
      const m = lamps.current[i];
      if (!m) continue;
      const passAt = 0.4 + ((COUNT - 1 - i) / (COUNT - 1)) * 1.8;
      const on = smooth((t - passAt) / 0.25);
      const redAt = 2.7 + i * 0.13;
      const red = smooth((t - redAt) / 0.2);
      const lampColor = scratch.lamp.copy(GREEN).lerp(RED, red);
      const pulse = red > 0.99 && !reduced ? 0.75 + 0.25 * Math.sin(now * 2.2 + i * 0.35) : 1;
      m.color.copy(OFF).lerp(lampColor, on);
      m.emissive.copy(lampColor);
      m.emissiveIntensity = on * 1.6 * pulse;
      const g = glows.current[i];
      if (g) {
        g.color.copy(lampColor);
        g.opacity = on * 0.85 * pulse;
      }
    }

    const anchor = scratch.anchor.copy(CALLOUT_ANCHOR).project(state.camera);
    placeCallout((anchor.x * 0.5 + 0.5) * state.size.width, (-anchor.y * 0.5 + 0.5) * state.size.height, t > 3.3);

    // Auxiliary door opens as the page scrolls.
    if (door.current) door.current.rotation.y = THREE.MathUtils.lerp(-0.35, -1.75, p);

    // Camera: three-quarter view at rest, closer front view on scroll, light parallax.
    const px = reduced ? 0 : state.pointer.x * 0.28;
    const py = reduced ? 0 : state.pointer.y * 0.14;
    const target = scratch.camera.lerpVectors(CAMERA_START, CAMERA_END, p);
    const narrow = state.size.width < state.size.height;
    if (narrow) target.multiplyScalar(1.45);
    target.x += px;
    target.y += py;
    state.camera.position.lerp(target, reduced ? 1 : 0.06);
    const look = scratch.look.lerpVectors(LOOK_START, LOOK_END, p);
    if (narrow) look.x = 0;
    state.camera.lookAt(look);
  });

  return (
    <group>
      {Array.from({ length: COUNT }, (_, i) => (
        <Section key={i} index={i} onLamp={onLamp} onGlow={onGlow} glow={glow} doorRef={i === COUNT - 1 ? door : undefined} />
      ))}

      {/* The gate: a thin sheet of stamp-blue light that sweeps the lineup. */}
      <group ref={gate} position={[0, 1.2, 0.1]}>
        <mesh rotation={[0, Math.PI / 2, 0]}>
          <planeGeometry args={[1.7, 2.8]} />
          <meshBasicMaterial ref={gateMat} color="#7d8cff" transparent opacity={0} blending={THREE.AdditiveBlending} depthWrite={false} side={THREE.DoubleSide} />
        </mesh>
      </group>

    </group>
  );
}

export default function LineupScene({ progress, reduced, active, placeCallout }: SceneProps & { active: boolean }) {
  return (
    <Canvas
      frameloop={active ? "always" : "never"}
      dpr={[1, 1.75]}
      camera={{ position: CAMERA_START.toArray(), fov: 34, near: 0.1, far: 60 }}
      gl={{ antialias: true, alpha: true, powerPreference: "high-performance" }}
      aria-hidden
    >
      <fog attach="fog" args={["#1c2024", 9, 22]} />
      <ambientLight intensity={0.08} />
      <directionalLight position={[5, 6, 6]} intensity={0.85} color="#f1efe8" />
      <directionalLight position={[-6, 3.5, -4]} intensity={1.6} color="#7d8cff" />
      <spotLight position={[1.5, 6.5, 3.5]} angle={0.5} penumbra={1} intensity={26} distance={16} decay={1.6} color="#ffffff" />

      <Environment resolution={128}>
        <Lightformer intensity={0.9} position={[0, 4, 5]} scale={[10, 1.2, 1]} form="rect" />
        <Lightformer intensity={0.8} position={[-6, 2, -2]} scale={[2, 6, 1]} color="#8a9bff" />
        <Lightformer intensity={0.25} position={[6, 2, 3]} scale={[2, 6, 1]} />
      </Environment>

      <Lineup progress={progress} reduced={reduced} placeCallout={placeCallout} />

      <ContactShadows position={[0, 0.003, 0]} opacity={0.7} scale={12} blur={2.6} far={3} frames={1} />
      <Grid
        position={[0, 0.001, 0]}
        args={[30, 30]}
        cellSize={0.46}
        cellThickness={0.6}
        cellColor="#2a3035"
        sectionSize={2.75}
        sectionThickness={1}
        sectionColor="#3b444b"
        fadeDistance={16}
        fadeStrength={1.6}
        infiniteGrid
      />
    </Canvas>
  );
}
