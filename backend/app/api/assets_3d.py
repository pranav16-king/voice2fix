"""Offline-capable Three.js interactive 3D Robot viewer endpoints for GENKUB Greeting Robot."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse

router = APIRouter(prefix="/api/assets", tags=["assets-3d"])

_ASSETS_3D_DIR = Path(__file__).resolve().parents[2] / "assets" / "3d"
_ALLOWED_JS = {
    "three.module.min.js": _ASSETS_3D_DIR / "three.module.min.js",
    "GLTFLoader.js": _ASSETS_3D_DIR / "GLTFLoader.js",
}


@router.get("/3d/robot-viewer", response_class=HTMLResponse)
def robot_viewer_html(
    theme: str = Query(default="light"),
    state: str = Query(default="idle"),
    transparent: bool = Query(default=False),
) -> HTMLResponse:
    """Interactive Three.js WebGL GENKUB Robot canvas synced to Listen/Think/Speak voice states."""
    is_dark = theme.strip().lower() == "dark"
    init_state = state.strip().lower() if state.strip().lower() in {"idle", "listening", "thinking", "speaking"} else "idle"
    ring_color = "0xB8A1EB" if is_dark else "0x7A5BB8"
    bg_css = (
        "transparent !important"
        if transparent
        else (
            "radial-gradient(circle at 50% 42%, #15233D 0%, #0B1220 75%)"
            if is_dark
            else "radial-gradient(circle at 50% 42%, #FFFEFC 0%, #F3F0EA 78%)"
        )
    )
    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no" />
<style>
  html, body {{
    margin: 0;
    padding: 0;
    width: 100%;
    height: 100%;
    overflow: hidden;
    background: {bg_css};
    touch-action: none;
    user-select: none;
  }}
  canvas {{
    display: block;
    width: 100% !important;
    height: 100% !important;
  }}
</style>
<script type="importmap">
  {{
    "imports": {{
      "three": "/api/assets/3d/three.module.min.js"
    }}
  }}
</script>
</head>
<body>
<script type="module">
  import * as THREE from 'three';
  import {{ GLTFLoader }} from '/api/assets/3d/GLTFLoader.js';

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(32, window.innerWidth / window.innerHeight, 0.1, 100);
  camera.position.set(0, 0.12, 4.95);

  const renderer = new THREE.WebGLRenderer({{ antialias: true, alpha: true, powerPreference: 'high-performance' }});
  renderer.setClearColor(0x000000, 0);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(window.innerWidth, window.innerHeight);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.18;
  document.body.appendChild(renderer.domElement);

  const hemi = new THREE.HemisphereLight(0xe0f2fe, { '0x1e293b' if is_dark else '0x94a3b8' }, 1.75);
  scene.add(hemi);

  const keyLight = new THREE.DirectionalLight(0xffffff, 2.35);
  keyLight.position.set(2.8, 4.2, 4.5);
  scene.add(keyLight);

  const rimLight = new THREE.DirectionalLight({ '0xb8a1eb' if is_dark else '0x9a7be0' }, 1.45);
  rimLight.position.set(-3.2, 2.2, -2.5);
  scene.add(rimLight);

  const warmFill = new THREE.PointLight(0xf97316, 1.15, 9);
  warmFill.position.set(2.0, -0.4, 2.8);
  scene.add(warmFill);

  const rootGroup = new THREE.Group();
  scene.add(rootGroup);

  const haloGeo = new THREE.TorusGeometry(0.92, 0.024, 16, 72);
  const haloMat = new THREE.MeshBasicMaterial({{ color: {ring_color}, transparent: true, opacity: 0.65 }});
  const haloRing = new THREE.Mesh(haloGeo, haloMat);
  haloRing.rotation.x = Math.PI * 0.47;
  haloRing.position.y = -0.94;
  scene.add(haloRing);

  const outerHaloGeo = new THREE.TorusGeometry(1.16, 0.014, 16, 72);
  const outerHaloMat = new THREE.MeshBasicMaterial({{ color: { '0xb8a1eb' if is_dark else '0x9a7be0' }, transparent: true, opacity: 0.34 }});
  const outerHaloRing = new THREE.Mesh(outerHaloGeo, outerHaloMat);
  outerHaloRing.rotation.x = Math.PI * 0.47;
  outerHaloRing.position.y = -0.95;
  scene.add(outerHaloRing);

  let headNode = null;
  let eyesNode = null;
  let mouthNode = null;
  let armLNode = null;
  let armRNode = null;
  let emissiveMat = null;

  let voiceState = '{init_state}';
  let audioLevel = 0.0;
  let dragYaw = 0.0;
  let dragPitch = 0.0;
  let panX = 0.0;
  let panY = 0.0;
  let targetZoom = 4.95;
  let autoRotate = false;
  let dragMode = 'rotate';
  let isDragging = false;
  let lastX = 0;
  let lastY = 0;

  window.setVoiceState = function(nextState, level) {{
    voiceState = String(nextState || 'idle').toLowerCase();
    if (typeof level === 'number' && !Number.isNaN(level)) {{
      audioLevel = Math.max(0, Math.min(1, level));
    }}
  }};

  window.robotAction = function(cmd) {{
    const c = String(cmd || '').toLowerCase();
    if (c === 'rotate') {{
      autoRotate = !autoRotate;
    }} else if (c === 'zoom') {{
      if (targetZoom > 4.2) targetZoom = 3.65;
      else if (targetZoom < 4.0) targetZoom = 5.85;
      else targetZoom = 4.95;
    }} else if (c === 'move') {{
      dragMode = dragMode === 'move' ? 'rotate' : 'move';
      if (dragMode === 'move' && Math.abs(panX) < 0.02) {{
        panX = 0.14;
      }} else if (dragMode === 'rotate') {{
        panX = 0.0;
        panY = 0.0;
      }}
    }} else if (c === 'reset') {{
      autoRotate = false;
      dragMode = 'rotate';
      dragYaw = 0.0;
      dragPitch = 0.0;
      panX = 0.0;
      panY = 0.0;
      targetZoom = 4.95;
    }}
  }};

  window.addEventListener('message', (event) => {{
    const data = event && event.data;
    if (!data) return;
    if (data.type === 'voiceState') {{
      window.setVoiceState(data.state, data.level);
    }} else if (data.type === 'robotCmd') {{
      window.robotAction(data.cmd);
    }}
  }});

  window.addEventListener('pointerdown', (e) => {{
    isDragging = true;
    lastX = e.clientX;
    lastY = e.clientY;
  }});
  window.addEventListener('pointermove', (e) => {{
    if (!isDragging) return;
    const dx = e.clientX - lastX;
    const dy = e.clientY - lastY;
    if (dragMode === 'move') {{
      panX = Math.max(-0.85, Math.min(0.85, panX + dx * 0.004));
      panY = Math.max(-0.55, Math.min(0.55, panY - dy * 0.004));
    }} else {{
      dragYaw += dx * 0.011;
      dragPitch = Math.max(-0.48, Math.min(0.48, dragPitch + dy * 0.007));
    }}
    lastX = e.clientX;
    lastY = e.clientY;
  }});
  window.addEventListener('pointerup', () => {{ isDragging = false; }});
  window.addEventListener('pointercancel', () => {{ isDragging = false; }});

  const loader = new GLTFLoader();
  loader.load(
    '/api/assets/3d/robot.glb',
    (gltf) => {{
      const model = gltf.scene;
      model.updateMatrixWorld(true);

      model.traverse((obj) => {{
        const name = (obj.name || '').toLowerCase();
        if (name === 'head') headNode = obj;
        else if (name === 'eyes') eyesNode = obj;
        else if (name === 'mouth') mouthNode = obj;
        else if (name === 'arm_l') armLNode = obj;
        else if (name === 'arm_r') armRNode = obj;
        if (obj.isMesh && obj.material && obj.material.name === 'Face Emissive') {{
          emissiveMat = obj.material;
        }}
      }});

      // Rotate loaded GLTF model so Eyes face directly toward +Z camera instead of sideways +X.
      if (eyesNode && headNode) {{
        const eyeCenter = new THREE.Box3().setFromObject(eyesNode).getCenter(new THREE.Vector3());
        const headCenter = new THREE.Box3().setFromObject(headNode).getCenter(new THREE.Vector3());
        const dx = eyeCenter.x - headCenter.x;
        const dz = eyeCenter.z - headCenter.z;
        if (Math.hypot(dx, dz) > 1e-4) {{
          model.rotation.y = -Math.atan2(dx, dz);
        }}
      }} else {{
        model.rotation.y = -Math.PI * 0.5;
      }}
      model.updateMatrixWorld(true);

      const pivot = new THREE.Group();
      pivot.add(model);
      const box = new THREE.Box3().setFromObject(pivot);
      const center = box.getCenter(new THREE.Vector3());
      const size = box.getSize(new THREE.Vector3());
      const maxDim = Math.max(size.x, size.y, size.z) || 1;
      const scale = 1.72 / maxDim;
      pivot.scale.setScalar(scale);
      pivot.position.sub(center.multiplyScalar(scale));
      pivot.position.y += 0.04;

      rootGroup.add(pivot);
      if (window.VoiceBridge && window.VoiceBridge.postMessage) {{
        window.VoiceBridge.postMessage('ready');
      }}
      if (window.parent && window.parent !== window) {{
        window.parent.postMessage({{ type: 'robotReady' }}, '*');
      }}
    }},
    undefined,
    (err) => {{
      if (window.VoiceBridge && window.VoiceBridge.postMessage) {{
        window.VoiceBridge.postMessage('error:' + (err && err.message ? err.message : 'load_failed'));
      }}
      if (window.parent && window.parent !== window) {{
        window.parent.postMessage({{ type: 'robotError' }}, '*');
      }}
    }}
  );

  let nextBlinkAt = 2.4;
  let blinkPhase = 0.0;
  let thinkingOrbAngle = 0.0;

  const clock = new THREE.Clock();
  function animate() {{
    requestAnimationFrame(animate);
    const dt = Math.min(clock.getDelta(), 0.05);
    const t = clock.elapsedTime;

    if (autoRotate && !isDragging) {{
      dragYaw += dt * 1.15;
    }} else if (!isDragging && dragMode === 'rotate') {{
      dragYaw *= 0.96;
      dragPitch *= 0.96;
    }}

    camera.position.z += (targetZoom - camera.position.z) * 0.12;

    const isListening = voiceState === 'listening';
    const isThinking = voiceState === 'thinking';
    const isSpeaking = voiceState === 'speaking';

    // Expressive float height & eagerness per emotion state
    const bobAmp = isSpeaking ? 0.095 : (isListening ? 0.075 : (isThinking ? 0.055 : 0.045));
    const bobSpeed = isSpeaking ? 5.6 : (isListening ? 3.8 : (isThinking ? 2.2 : 1.7));
    rootGroup.position.x += (panX - rootGroup.position.x) * 0.14;
    rootGroup.position.y = panY + Math.sin(t * bobSpeed) * bobAmp;

    // Gentle body look & curious leaning during listening / thinking
    const targetYaw = isThinking
      ? Math.sin(t * 1.7) * 0.34
      : (isListening
          ? Math.sin(t * 2.2) * 0.12
          : (autoRotate ? 0 : Math.sin(t * 0.9) * 0.12));
    const targetPitch = isListening ? 0.10 : (isThinking ? -0.06 : 0.0);
    rootGroup.rotation.y = dragYaw + targetYaw;
    rootGroup.rotation.x += ((dragPitch + targetPitch) - rootGroup.rotation.x) * 0.12;

    // Head emotions: tilted curiously when listening, tilted & pondering when thinking, lively nods when speaking
    if (headNode) {{
      const headZ = isThinking
        ? (-0.19 + Math.sin(t * 2.4) * 0.06)
        : (isListening
            ? (0.12 + Math.sin(t * 3.1) * 0.05)
            : (isSpeaking ? Math.sin(t * 5.2) * 0.07 : Math.sin(t * 1.3) * 0.03));
      const headX = isThinking
        ? (-0.14 + Math.cos(t * 2.0) * 0.04)
        : (isListening
            ? (-0.06 + audioLevel * 0.06)
            : (isSpeaking ? Math.sin(t * 7.6) * 0.06 : 0.0));
      headNode.rotation.z += (headZ - headNode.rotation.z) * 0.18;
      headNode.rotation.x += (headX - headNode.rotation.x) * 0.18;
    }}

    // Natural eye blinking + emotion eye expression (happy squint / attentive wide eyes)
    if (t >= nextBlinkAt && blinkPhase <= 0.0) {{
      blinkPhase = 1.0;
      nextBlinkAt = t + (isThinking ? 2.2 : 3.4) + Math.random() * 1.6;
    }}
    let blinkScaleY = 1.0;
    if (blinkPhase > 0.0) {{
      blinkPhase = Math.max(0.0, blinkPhase - dt * 7.5);
      blinkScaleY = blinkPhase > 0.5 ? Math.max(0.12, (blinkPhase - 0.5) * 2.0) : Math.max(0.12, (0.5 - blinkPhase) * 2.0);
    }}
    if (eyesNode) {{
      const emotionScaleX = isListening ? (1.08 + audioLevel * 0.14) : (isSpeaking ? 1.06 : (isThinking ? 0.95 : 1.0));
      const emotionScaleY = isThinking ? 0.84 : (isSpeaking ? (0.94 + Math.abs(Math.sin(t * 5.5)) * 0.12) : (isListening ? (1.06 + audioLevel * 0.12) : 1.0));
      eyesNode.scale.x += (emotionScaleX - eyesNode.scale.x) * 0.22;
      eyesNode.scale.y += ((emotionScaleY * blinkScaleY) - eyesNode.scale.y) * 0.35;
    }}

    // Expressive arm poses per emotion state
    if (armRNode) {{
      const armRZ = isThinking
        ? (-0.42 + Math.sin(t * 3.0) * 0.08)
        : (isListening
            ? (-0.28 + Math.sin(t * 4.6) * (0.14 + audioLevel * 0.18))
            : (isSpeaking ? (-0.22 + Math.sin(t * 6.0) * 0.20) : Math.sin(t * 1.4) * 0.05));
      const armRX = isThinking ? -0.52 : (isSpeaking ? -0.18 + Math.cos(t * 5.2) * 0.12 : 0.0);
      armRNode.rotation.z += (armRZ - armRNode.rotation.z) * 0.16;
      armRNode.rotation.x += (armRX - armRNode.rotation.x) * 0.16;
    }}
    if (armLNode) {{
      const armLZ = isThinking
        ? (0.18 + Math.sin(t * 2.2) * 0.05)
        : (isListening
            ? (0.28 - Math.sin(t * 4.6) * (0.14 + audioLevel * 0.18))
            : (isSpeaking ? (0.22 - Math.sin(t * 6.0 + 0.9) * 0.20) : -Math.sin(t * 1.4) * 0.05));
      const armLX = isSpeaking ? -0.18 + Math.sin(t * 5.2) * 0.12 : 0.0;
      armLNode.rotation.z += (armLZ - armLNode.rotation.z) * 0.16;
      armLNode.rotation.x += (armLX - armLNode.rotation.x) * 0.16;
    }}

    if (mouthNode) {{
      const pulse = isSpeaking
        ? (1.0 + 0.65 * Math.abs(Math.sin(t * 14.0)) + audioLevel * 0.6)
        : (isListening ? (1.05 + audioLevel * 0.42) : (isThinking ? 0.85 : 1.0));
      mouthNode.scale.y += (pulse - mouthNode.scale.y) * 0.35;
    }}

    if (emissiveMat) {{
      if (isListening) {{
        emissiveMat.emissive.setHex(0x2F9E6B); // HealthOS emerald listening pulse
        emissiveMat.emissiveIntensity = 1.85 + audioLevel * 1.8 + Math.sin(t * 5.5) * 0.25;
        haloMat.color.setHex(0x2F9E6B);
        outerHaloMat.color.setHex(0x8CC7A5);
      }} else if (isSpeaking) {{
        emissiveMat.emissive.setHex(0x3F63C8); // HealthOS blue speaking pulse
        emissiveMat.emissiveIntensity = 2.0 + Math.abs(Math.sin(t * 10.5)) * 1.25;
        haloMat.color.setHex(0x3F63C8);
        outerHaloMat.color.setHex(0x7C9BEA);
      }} else if (isThinking) {{
        const mix = 0.5 + 0.5 * Math.sin(t * 4.8);
        emissiveMat.emissive.setHex(mix > 0.5 ? 0xB79CF2 : 0xF28A2E); // Lavender <-> Amber thinking shimmer
        emissiveMat.emissiveIntensity = 1.75 + Math.sin(t * 6.5) * 0.7;
        haloMat.color.setHex(0xB79CF2);
        outerHaloMat.color.setHex(0xF28A2E);
      }} else {{
        emissiveMat.emissive.setHex(0x7C9BEA);
        emissiveMat.emissiveIntensity = 1.25 + Math.sin(t * 2.0) * 0.15;
        haloMat.color.setHex(0x7C9BEA);
        outerHaloMat.color.setHex(0xC9B4F3);
      }}
    }}

    const ringScale = isThinking
      ? (1.0 + 0.09 * Math.sin(t * 4.0))
      : (1.0 + (isListening || isSpeaking ? (0.09 + audioLevel * 0.22) * Math.sin(t * 5.2) : 0.03 * Math.sin(t * 1.6)));
    thinkingOrbAngle += dt * (isThinking ? 2.8 : (isListening ? 1.4 : 0.35));
    haloRing.position.x = rootGroup.position.x;
    outerHaloRing.position.x = rootGroup.position.x;
    haloRing.rotation.z = thinkingOrbAngle;
    outerHaloRing.rotation.z = -thinkingOrbAngle * 0.85;
    haloRing.scale.setScalar(ringScale);
    outerHaloRing.scale.setScalar(1.0 + (ringScale - 1.0) * 1.45);
    renderer.render(scene, camera);
  }}
  animate();

  window.addEventListener('resize', () => {{
    camera.aspect = window.innerWidth / window.innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(window.innerWidth, window.innerHeight);
  }});
</script>
</body>
</html>"""
    return HTMLResponse(content=html)


@router.get("/3d/{filename}")
def get_3d_module_or_model(filename: str) -> FileResponse:
    """Serve bundled Three.js modules or the GENKUB Robot GLB over LAN without internet CDN latency."""
    if filename == "robot.glb":
        glb_path = _ASSETS_3D_DIR / "genkub-greeting-robot.glb"
        if not glb_path.is_file():
            raise HTTPException(status_code=404, detail="3D robot GLB not found.")
        return FileResponse(str(glb_path), media_type="model/gltf-binary")
    if filename in _ALLOWED_JS:
        js_path = _ALLOWED_JS[filename]
        if not js_path.is_file():
            raise HTTPException(status_code=404, detail=f"{filename} not found.")
        return FileResponse(str(js_path), media_type="application/javascript")
    raise HTTPException(status_code=404, detail="Unknown 3D asset.")


@router.get("/utils/BufferGeometryUtils.js")
def get_buffer_geometry_utils() -> FileResponse:
    """Resolve relative ../utils/BufferGeometryUtils.js import from GLTFLoader.js."""
    js_path = _ASSETS_3D_DIR / "BufferGeometryUtils.js"
    if not js_path.is_file():
        raise HTTPException(status_code=404, detail="BufferGeometryUtils.js not found.")
    return FileResponse(str(js_path), media_type="application/javascript")
