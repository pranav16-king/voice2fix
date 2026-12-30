"""Offline-capable Three.js interactive 3D Robot viewer endpoints for GENKUB Greeting Robot."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse

router = APIRouter(prefix="/api/assets", tags=["assets-3d"])

_ASSETS_3D_DIR = Path(__file__).resolve().parents[2] / "assets" / "3d"
_MOBILE_VIEWER_HTML = Path(__file__).resolve().parents[3] / "Frontend" / "mobile" / "assets" / "3d" / "robot_viewer.html"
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
    """Interactive Three.js WebGL GENKUB Robot canvas synced to all voice/thinking/emotion states."""
    viewer_path = _MOBILE_VIEWER_HTML if _MOBILE_VIEWER_HTML.is_file() else (_ASSETS_3D_DIR / "robot_viewer.html")
    if not viewer_path.is_file():
        raise HTTPException(status_code=404, detail="3D robot viewer template not found.")

    raw_html = viewer_path.read_text(encoding="utf-8")
    is_dark = theme.strip().lower() == "dark"
    init_state = state.strip().lower() or "idle"
    bg_override = (
        "transparent !important"
        if transparent
        else (
            "radial-gradient(circle at 50% 42%, #15233D 0%, #0B1220 75%)"
            if is_dark
            else "radial-gradient(circle at 50% 42%, #FFFEFC 0%, #F3F0EA 78%)"
        )
    )
    html = (
        raw_html.replace('"./three.module.min.js"', '"/api/assets/3d/three.module.min.js"')
        .replace("'./GLTFLoader.js'", "'/api/assets/3d/GLTFLoader.js'")
        .replace("'./genkub-greeting-robot.glb'", "'/api/assets/3d/robot.glb'")
        .replace("params.get('theme') || ''", f"params.get('theme') || '{'dark' if is_dark else 'light'}'")
        .replace("params.get('state')", f"(params.get('state') || '{init_state}')")
        .replace("background: transparent;", f"background: {bg_override};", 1)
    )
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
