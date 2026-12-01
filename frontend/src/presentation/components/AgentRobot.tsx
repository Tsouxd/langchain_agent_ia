import { useEffect, useRef } from "react";
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";

interface AgentRobotProps {
  size?: number;
  active?: boolean;
}

/**
 * Robot 3D procédural : la tête suit le curseur, il cligne des yeux, flotte,
 * et quand l'agent répond la bouche s'anime, l'antenne clignote et un scanner balaie la visière.
 */
export function AgentRobot({ size = 260, active = false }: AgentRobotProps) {
  const mountRef = useRef<HTMLDivElement>(null);
  const activeRef = useRef(active);
  activeRef.current = active;

  useEffect(() => {
    const el = mountRef.current;
    if (!el) return;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });
    } catch {
      return; // WebGL indisponible : on n'affiche rien
    }
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const compact = size < 80;
    const accent = new THREE.Color(
      getComputedStyle(document.documentElement).getPropertyValue("--accent").trim() || "#e9b44c"
    );
    const teal = new THREE.Color("#4cc9b0");

    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(size, size);
    el.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 100);
    camera.position.set(0, compact ? 0.55 : 0.2, compact ? 4.4 : 7.2);
    camera.lookAt(0, compact ? 0.55 : 0.2, 0);

    scene.add(new THREE.AmbientLight(0xffffff, 0.9));
    const key = new THREE.DirectionalLight(0xffffff, 2.2);
    key.position.set(3, 4, 5);
    const rim = new THREE.DirectionalLight(accent, 1.2);
    rim.position.set(-4, 2, -2);
    scene.add(key, rim);

    const body = new THREE.MeshStandardMaterial({ color: "#d5dbea", roughness: 0.35, metalness: 0.15 });
    const dark = new THREE.MeshStandardMaterial({ color: "#0a0f1d", roughness: 0.2, metalness: 0.4 });
    const glow = (color: THREE.Color, opacity = 1) =>
      new THREE.MeshBasicMaterial({ color: color.clone(), transparent: opacity < 1, opacity });

    const robot = new THREE.Group();
    scene.add(robot);

    // Tête
    const head = new THREE.Group();
    head.position.y = 0.45;
    robot.add(head);
    head.add(new THREE.Mesh(new RoundedBoxGeometry(1.8, 1.4, 1.35, 6, 0.32), body));
    const visor = new THREE.Mesh(new RoundedBoxGeometry(1.45, 0.85, 0.2, 4, 0.14), dark);
    visor.position.set(0, 0.02, 0.62);
    head.add(visor);

    // Yeux (+ halo)
    const eyeGeo = new THREE.CapsuleGeometry(0.09, 0.18, 4, 12);
    const haloGeo = new THREE.CapsuleGeometry(0.14, 0.24, 4, 12);
    const eyeMat = glow(accent);
    const haloMat = glow(accent, 0.18);
    const eyes: THREE.Mesh[] = [];
    for (const x of [-0.34, 0.34]) {
      const eye = new THREE.Mesh(eyeGeo, eyeMat);
      const halo = new THREE.Mesh(haloGeo, haloMat);
      eye.position.set(x, 0.1, 0.74);
      halo.position.set(x, 0.1, 0.725);
      head.add(eye, halo);
      eyes.push(eye, halo);
    }

    // Bouche (barres) et scanner
    const barGeo = new THREE.BoxGeometry(0.1, 0.1, 0.05);
    const barMat = glow(accent, 0.9);
    const bars: THREE.Mesh[] = [];
    for (let i = 0; i < 5; i++) {
      const bar = new THREE.Mesh(barGeo, barMat);
      bar.position.set(-0.3 + i * 0.15, -0.2, 0.735);
      head.add(bar);
      bars.push(bar);
    }
    const scanMat = glow(teal, 0);
    const scan = new THREE.Mesh(new THREE.PlaneGeometry(1.35, 0.03), scanMat);
    scan.position.z = 0.742;
    head.add(scan);

    // Oreillettes
    for (const sx of [-1, 1]) {
      const ear = new THREE.Mesh(new THREE.CylinderGeometry(0.3, 0.3, 0.22, 24), body);
      ear.rotation.z = Math.PI / 2;
      ear.position.set(sx * 1.0, 0, 0);
      const ring = new THREE.Mesh(new THREE.TorusGeometry(0.2, 0.035, 8, 24), glow(accent));
      ring.rotation.y = Math.PI / 2;
      ring.position.set(sx * 1.12, 0, 0);
      head.add(ear, ring);
    }

    // Antenne
    const mast = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.03, 0.4, 8), dark);
    mast.position.y = 0.9;
    const tipMat = glow(accent);
    const tip = new THREE.Mesh(new THREE.SphereGeometry(0.1, 16, 16), tipMat);
    tip.position.y = 1.12;
    head.add(mast, tip);

    // Torse flottant, cou, bras
    const torso = new THREE.Group();
    torso.position.y = -0.95;
    robot.add(torso);
    torso.add(new THREE.Mesh(new RoundedBoxGeometry(1.15, 0.8, 0.8, 5, 0.28), body));
    const chestMat = glow(accent, 0.99);
    const chest = new THREE.Mesh(new THREE.CircleGeometry(0.12, 24), chestMat);
    chest.position.z = 0.41;
    torso.add(chest);
    const neck = new THREE.Mesh(new THREE.TorusGeometry(0.3, 0.05, 8, 24), dark);
    neck.rotation.x = Math.PI / 2;
    neck.position.y = -0.4;
    robot.add(neck);
    const arms = [-1, 1].map((sx) => {
      const arm = new THREE.Mesh(new THREE.SphereGeometry(0.17, 20, 20), body);
      arm.position.set(sx * 0.82, -0.9, 0.05);
      robot.add(arm);
      return arm;
    });

    // Anneau orbital + bits de données
    const orbit = new THREE.Group();
    orbit.rotation.x = Math.PI / 2.4;
    orbit.position.y = 0.1;
    orbit.visible = !compact;
    orbit.add(new THREE.Mesh(new THREE.TorusGeometry(1.7, 0.012, 6, 100), glow(accent, 0.4)));
    for (let i = 0; i < 3; i++) {
      const bit = new THREE.Mesh(new THREE.SphereGeometry(0.06, 10, 10), glow(teal));
      const a = (i / 3) * Math.PI * 2;
      bit.position.set(Math.cos(a) * 1.7, Math.sin(a) * 1.7, 0);
      orbit.add(bit);
    }
    robot.add(orbit);

    // Ombre au sol
    const shadowCanvas = document.createElement("canvas");
    shadowCanvas.width = shadowCanvas.height = 64;
    const ctx = shadowCanvas.getContext("2d");
    if (ctx) {
      const g = ctx.createRadialGradient(32, 32, 2, 32, 32, 32);
      g.addColorStop(0, "rgba(0,0,0,0.35)");
      g.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, 64, 64);
    }
    const shadow = new THREE.Mesh(
      new THREE.PlaneGeometry(2.2, 2.2),
      new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(shadowCanvas), transparent: true, depthWrite: false })
    );
    shadow.rotation.x = -Math.PI / 2;
    shadow.position.y = -1.9;
    scene.add(shadow);

    // Interaction : la tête suit le curseur
    const pointer = { x: 0, y: 0 };
    const look = { x: 0, y: 0 };
    const onMove = (e: PointerEvent) => {
      pointer.x = (e.clientX / window.innerWidth) * 2 - 1;
      pointer.y = (e.clientY / window.innerHeight) * 2 - 1;
    };
    if (!reduceMotion) window.addEventListener("pointermove", onMove);

    const clock = new THREE.Clock();
    let mix = 0;
    let eyeOpen = 1;
    let raf = 0;
    const frame = () => {
      const t = clock.getElapsedTime();
      mix += ((activeRef.current ? 1 : 0) - mix) * 0.06;

      robot.position.y = Math.sin(t * 1.3) * 0.08;
      shadow.scale.setScalar(1 - Math.sin(t * 1.3) * 0.08);

      look.x += (pointer.x - look.x) * 0.06;
      look.y += (pointer.y - look.y) * 0.06;
      head.rotation.y = look.x * 0.55;
      head.rotation.x = look.y * 0.3 + Math.sin(t * (2 + mix * 6)) * 0.04 * (0.3 + mix);
      torso.rotation.y = look.x * 0.2;

      eyeOpen += ((t % 4 > 3.85 ? 0.1 : 1) - eyeOpen) * 0.4;
      eyes.forEach((e) => (e.scale.y = eyeOpen));

      bars.forEach((b, i) => {
        b.scale.y = 0.4 + (1 - mix) * 0.25 * (1 + Math.sin(t * 2 + i)) + mix * (1.3 + Math.sin(t * 14 + i * 1.9) * 1.1);
      });
      scan.position.y = 0.02 + Math.sin(t * 3) * 0.38;
      scanMat.opacity = mix * 0.6;

      tipMat.color.copy(accent).lerp(teal, mix * (0.5 + 0.5 * Math.sin(t * 10)));
      tip.scale.setScalar(1 + Math.sin(t * (2 + mix * 8)) * 0.15);
      chestMat.opacity = 0.6 + 0.4 * Math.sin(t * (2 + mix * 6));

      orbit.rotation.z += 0.004 + mix * 0.03;
      arms[0].position.y = -0.9 + Math.sin(t * 1.6) * 0.05;
      arms[1].position.y = -0.9 + Math.sin(t * 1.6 + Math.PI) * 0.05;

      renderer.render(scene, camera);
      if (!reduceMotion) raf = requestAnimationFrame(frame);
    };
    frame();

    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("pointermove", onMove);
      scene.traverse((obj) => {
        if (obj instanceof THREE.Mesh) {
          obj.geometry.dispose();
          const mat = obj.material as THREE.Material & { map?: THREE.Texture | null };
          mat.map?.dispose();
          mat.dispose();
        }
      });
      renderer.dispose();
      el.removeChild(renderer.domElement);
    };
  }, [size]);

  return <div ref={mountRef} className="orb" style={{ width: size, height: size }} aria-hidden="true" />;
}