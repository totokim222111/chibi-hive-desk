#!/usr/bin/env python3
"""ComfyUI MiniMax H3 I2V pipeline for Chibi Hive Desk animated WebP sprites.

Strictly follows the shared ComfyUI queue rules:
- Checks GET /queue count only (never prints other jobs).
- Submits once to queue tail (no front/number).
- Persists prompt_id receipts to assets/h3_jobs.json for resumable collection.
- Uses first_frame == last_frame seamless looping on pure white background,
  then extracts border-connected flood-fill transparent animated WebP sprites.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

COMFY_URL = "http://127.0.0.1:8188"
ROOT = Path(__file__).resolve().parents[1]
ASSETS_DIR = ROOT / "assets"
JOBS_FILE = ASSETS_DIR / "h3_jobs.json"
MANIFEST_FILE = ASSETS_DIR / "manifest.json"
PROJECT_TAG = "chibi_hive_desk"

BASE_STYLE_PROMPT = (
    "2D flat cel-shaded cute anime chibi mascot animation on a pure solid flat white #FFFFFF background. "
    "Locked static camera, zero zoom, zero pan, no background scenery, no floor lines, no text changes. "
    "Seamless looping motion that returns cleanly to the exact starting frame. "
    "Strictly preserve the character's exact face, round puffy cheeks, pink oval cheek blushes, dark warm outlines, hair silhouette, and original outfit."
)

STATE_PROMPTS: dict[str, str] = {
    "idle": (
        f"{BASE_STYLE_PROMPT} "
        "Gentle adorable idle loop: soft rhythmic breathing sway, cute hair bounce, natural eye blink, and slight cheerful head tilt."
    ),
    "working": (
        f"{BASE_STYLE_PROMPT} "
        "Cute lively coding loop: the chibi sits and types briskly on the tiny laptop with quick alternating mitten-hand taps, subtle eager head bobbing, blinking focused eyes, and tiny glowing code sparks softly pulsing."
    ),
    "research": (
        f"{BASE_STYLE_PROMPT} "
        "Curious research loop: the chibi leans slightly with subtle head tilt, gently examining with the magnifying glass or reading notebook, natural focused eye blinks, and subtle twinkle."
    ),
    "done": (
        f"{BASE_STYLE_PROMPT} "
        "Joyful completion celebration loop: the chibi does a cute cheerful light hop, happily waving or raising hand with radiant expression, and tiny golden sparkles gently twinkling."
    ),
    "alert": (
        f"{BASE_STYLE_PROMPT} "
        "Urgent attention-calling loop: the chibi waves both tiny mitten hands rapidly side to side with cute flustered surprised expression, quick lively bounce, and small sweat drop twitching."
    ),
    "sleep": (
        f"{BASE_STYLE_PROMPT} "
        "Peaceful drowsy nap loop: the chibi gently nods forward and up slowly with closed eyes, soft slow breathing sway, and tiny sleep bubble or Zzz softly pulsing."
    ),
    "carry": (
        f"{BASE_STYLE_PROMPT} "
        "Lively brisk walking and trotting delivery loop facing right: the chibi trots happily in place facing right holding a neat stack of paper documents against chest, alternating tiny stubby feet in a bouncy cute run cycle, twin-tails/hair bouncing smoothly behind, papers slightly bobbing. Stay centered in frame, smooth seamless stride loop returning cleanly to start."
    ),
}

CHAR_HINTS: dict[str, str] = {
    "gemhwang": "Blonde twin-tails with warm pink-red tips, green bows, star hairpins, white blouse with green ribbon, black suspenders, navy skirt.",
    "claude": "Ash-taupe long hair with peach tips, plum side bow, thin round glasses, white blouse, black vest, purple ribbon, dark pleated skirt.",
    "chatjip": "Silver-white bob with blue inner tips, black triangular ChatGPT knot hairclip, calm cute eyelids, white hooded tech jacket, black shorts.",
}


def http_json(url: str, data: bytes | None = None, headers: dict[str, str] | None = None, timeout: int = 30) -> Any:
    req = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def check_queue_counts() -> tuple[int, int]:
    q = http_json(f"{COMFY_URL}/queue", timeout=5)
    return len(q.get("queue_running", [])), len(q.get("queue_pending", []))


def upload_image(src: Path, remote_name: str) -> str:
    boundary = f"----ChibiHiveBoundary{int(time.time() * 1000)}"
    img_bytes = src.read_bytes()
    parts = [
        f"--{boundary}\r\n".encode(),
        f'Content-Disposition: form-data; name="image"; filename="{remote_name}"\r\n'.encode(),
        b"Content-Type: image/png\r\n\r\n",
        img_bytes,
        b"\r\n",
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n',
        f"--{boundary}--\r\n".encode(),
    ]
    body = b"".join(parts)
    res = http_json(
        f"{COMFY_URL}/upload/image",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        timeout=30,
    )
    return res["name"]


def build_h3_i2v_prompt(
    uploaded_image: str,
    prompt_text: str,
    filename_prefix: str,
    width: int = 512,
    height: int = 512,
    length: int = 124,
    steps: int = 4,
    seed: int = 420261,
    loop_lock: bool = True,
) -> dict[str, Any]:
    h3_inputs: dict[str, Any] = {
        "clip": ["13", 0],
        "vae": ["11", 0],
        "prompt": prompt_text,
        "width": width,
        "height": height,
        "length": length,
        "first_frame": ["114", 0],
    }
    if loop_lock:
        h3_inputs["last_frame"] = ["114", 0]

    return {
        "6": {
            "class_type": "UNETLoader",
            "inputs": {
                "unet_name": "DasiwaMinimaxH3_dasiwaHybridTurboV2_3203135.safetensors",
                "weight_dtype": "default",
            },
        },
        "13": {
            "class_type": "CLIPLoader",
            "inputs": {
                "clip_name": "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors",
                "type": "minimax",
                "device": "default",
            },
        },
        "11": {
            "class_type": "VAELoader",
            "inputs": {"vae_name": "minimax_h3_video_vae_fp16.safetensors"},
        },
        "114": {
            "class_type": "LoadImage",
            "inputs": {"image": uploaded_image},
        },
        "3016": {
            "class_type": "MiniMaxH3SigmaShift",
            "inputs": {
                "model": ["6", 0],
                "shift_video": 9.0,
                "shift_audio": 4.0,
            },
        },
        "3011": {
            "class_type": "BasicScheduler",
            "inputs": {
                "model": ["3016", 0],
                "scheduler": "simple",
                "steps": steps,
                "denoise": 1.0,
            },
        },
        "3014": {
            "class_type": "KSamplerSelect",
            "inputs": {"sampler_name": "euler"},
        },
        "3002": {
            "class_type": "MiniMaxH3ImageToVideo",
            "inputs": h3_inputs,
        },
        "15": {
            "class_type": "RandomNoise",
            "inputs": {"noise_seed": seed},
        },
        "16": {
            "class_type": "BasicGuider",
            "inputs": {
                "model": ["3016", 0],
                "conditioning": ["3002", 0],
            },
        },
        "14": {
            "class_type": "SamplerCustomAdvanced",
            "inputs": {
                "noise": ["15", 0],
                "guider": ["16", 0],
                "sampler": ["3014", 0],
                "sigmas": ["3011", 0],
                "latent_image": ["3002", 1],
            },
        },
        "10": {
            "class_type": "VAEDecode",
            "inputs": {
                "samples": ["14", 0],
                "vae": ["11", 0],
            },
        },
        "91": {
            "class_type": "CreateVideo",
            "inputs": {
                "images": ["10", 0],
                "fps": 24,
            },
        },
        "92": {
            "class_type": "SaveVideo",
            "inputs": {
                "video": ["91", 0],
                "filename_prefix": filename_prefix,
                "format": "auto",
                "codec": "auto",
            },
        },
    }


def load_jobs() -> dict[str, Any]:
    if JOBS_FILE.exists():
        return json.loads(JOBS_FILE.read_text(encoding="utf-8"))
    return {"jobs": {}}


def save_jobs(data: dict[str, Any]) -> None:
    JOBS_FILE.parent.mkdir(parents=True, exist_ok=True)
    JOBS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def submit_job(char_id: str, state: str, length: int = 124, seed: int = 420261, force: bool = False) -> str:
    jobs = load_jobs()
    key = f"{char_id}:{state}"
    existing = jobs["jobs"].get(key)
    if existing and not force and existing.get("status") in {"submitted", "done"}:
        print(f"[SKIP] {key} already recorded (status={existing['status']}, prompt_id={existing['prompt_id']})")
        return existing["prompt_id"]

    src = ASSETS_DIR / "characters" / char_id / "keyframes_white" / f"{state}.png"
    if not src.exists():
        raise FileNotFoundError(f"Missing keyframe: {src}")

    running, pending = check_queue_counts()
    print(f"[QUEUE] running={running}, pending={pending} -> appending {key}")

    remote_name = f"{PROJECT_TAG}_{char_id}_{state}_v1.png"
    uploaded = upload_image(src, remote_name)
    prompt_text = f"{STATE_PROMPTS[state]} Character details: {CHAR_HINTS[char_id]}"
    prefix = f"{PROJECT_TAG}/{char_id}_{state}_v1"
    graph = build_h3_i2v_prompt(
        uploaded_image=uploaded,
        prompt_text=prompt_text,
        filename_prefix=prefix,
        width=512,
        height=512,
        length=length,
        steps=4,
        seed=seed,
        loop_lock=True,
    )
    payload = json.dumps({"prompt": graph}).encode("utf-8")
    res = http_json(
        f"{COMFY_URL}/prompt",
        data=payload,
        headers={"Content-Type": "application/json"},
        timeout=30,
    )
    prompt_id = res["prompt_id"]
    jobs["jobs"][key] = {
        "char_id": char_id,
        "state": state,
        "prompt_id": prompt_id,
        "uploaded": uploaded,
        "length": length,
        "seed": seed,
        "status": "submitted",
        "submitted_at": time.time(),
    }
    save_jobs(jobs)
    print(f"[SUBMITTED] {key} -> prompt_id={prompt_id}")
    return prompt_id


def border_white_to_rgba(frame_bgr: np.ndarray, bg_thresh: int = 232, sat_thresh: int = 28) -> np.ndarray:
    """Remove only border-connected near-white background, preserving white shirts/hair/eyes."""
    rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    h, w = rgb.shape[:2]

    # Sample corner background color (video codec may shift #FFFFFF slightly to ~250..255)
    corners = np.concatenate([
        rgb[:6, :6].reshape(-1, 3),
        rgb[:6, -6:].reshape(-1, 3),
        rgb[-6:, :6].reshape(-1, 3),
        rgb[-6:, -6:].reshape(-1, 3),
    ], axis=0)
    bg_rgb = np.median(corners, axis=0).astype(np.float32)

    diff = np.max(np.abs(rgb.astype(np.float32) - bg_rgb), axis=2)
    bright = np.min(rgb, axis=2)
    sat = np.max(rgb, axis=2) - bright

    # Candidate near-white background pixels
    cand = ((diff < (255 - bg_thresh + 10)) & (bright >= bg_thresh) & (sat <= sat_thresh)).astype(np.uint8)

    # Flood-fill from all 4 borders so enclosed whites (shirts, eyes, hair) are NEVER touched
    flood = np.zeros((h + 2, w + 2), dtype=np.uint8)
    mask_work = cand.copy()
    for x in range(w):
        if mask_work[0, x] == 1:
            cv2.floodFill(mask_work, flood, (x, 0), 2)
        if mask_work[h - 1, x] == 1:
            cv2.floodFill(mask_work, flood, (x, h - 1), 2)
    for y in range(h):
        if mask_work[y, 0] == 1:
            cv2.floodFill(mask_work, flood, (0, y), 2)
        if mask_work[y, w - 1] == 1:
            cv2.floodFill(mask_work, flood, (w - 1, y), 2)

    bg_mask = (mask_work == 2).astype(np.uint8)

    # Soften 1px fringe around character outline & decontaminate white halo
    fg_mask = (1 - bg_mask).astype(np.float32)
    # Identify a 1-2px border band inside foreground touching background
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    eroded_fg = cv2.erode(fg_mask, kernel, iterations=1)
    edge_band = (fg_mask > 0.5) & (eroded_fg < 0.5)

    alpha = fg_mask * 255.0
    # Soften very light edge fringe pixels to avoid jagged white halo
    edge_bright = bright[edge_band].astype(np.float32)
    edge_sat = sat[edge_band].astype(np.float32)
    soft_alpha = np.clip((248.0 - edge_bright) / 28.0, 0.0, 1.0) * 255.0
    # Keep colored outline pixels opaque; only feather bright desaturated white-fringe pixels
    use_soft = (edge_bright > 210) & (edge_sat < 35)
    edge_alpha = np.where(use_soft, soft_alpha, 255.0)
    alpha[edge_band] = edge_alpha

    # Slight gaussian blur only on outer alpha edge for crisp anti-aliasing
    alpha_blur = cv2.GaussianBlur(alpha, (3, 3), 0.6)
    alpha = np.where(eroded_fg > 0.5, 255.0, np.where(bg_mask > 0, 0.0, alpha_blur))

    rgba = np.dstack([rgb, np.clip(alpha, 0, 255).astype(np.uint8)])
    return rgba


def video_to_transparent_webp(
    mp4_path: Path,
    webp_path: Path,
    strip_path: Path,
    size: int = 256,
    target_fps: int = 12,
) -> dict[str, Any]:
    cap = cv2.VideoCapture(str(mp4_path))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {mp4_path}")
    src_fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    raw_frames: list[np.ndarray] = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        raw_frames.append(frame)
    cap.release()
    if not raw_frames:
        raise RuntimeError(f"Empty video: {mp4_path}")

    step = max(1, int(round(src_fps / target_fps)))
    # Drop the very last frame when first==last locked so the loop doesn't pause 2x on frame 0
    sampled = raw_frames[:-1:step] if len(raw_frames) > step * 2 else raw_frames[::step]

    pil_frames: list[Image.Image] = []
    for frm in sampled:
        rgba = border_white_to_rgba(frm)
        im = Image.fromarray(rgba, mode="RGBA").resize((size, size), Image.Resampling.LANCZOS)
        pil_frames.append(im)

    webp_path.parent.mkdir(parents=True, exist_ok=True)
    duration_ms = int(round(1000.0 / (src_fps / step)))
    pil_frames[0].save(
        webp_path,
        format="WEBP",
        save_all=True,
        append_images=pil_frames[1:],
        duration=duration_ms,
        loop=0,
        quality=82,
        method=4,
    )

    # Save 8-frame checkerboard strip for visual QA
    pick_idx = np.linspace(0, len(pil_frames) - 1, min(8, len(pil_frames)), dtype=int)
    tile = 160
    strip = Image.new("RGBA", (tile * len(pick_idx), tile), (0, 0, 0, 0))
    # Checkerboard backdrop
    chk = np.zeros((tile, tile * len(pick_idx), 4), dtype=np.uint8)
    for yy in range(tile):
        for xx in range(tile * len(pick_idx)):
            v = 210 if ((xx // 12 + yy // 12) % 2 == 0) else 175
            chk[yy, xx] = (v, v, v, 255)
    bg = Image.fromarray(chk, mode="RGBA")
    for idx_pos, fi in enumerate(pick_idx):
        fr = pil_frames[int(fi)].resize((tile, tile), Image.Resampling.LANCZOS)
        bg.alpha_composite(fr, (idx_pos * tile, 0))
    bg.save(strip_path)

    return {
        "src_frames": len(raw_frames),
        "webp_frames": len(pil_frames),
        "duration_ms": duration_ms,
        "bytes": webp_path.stat().st_size,
    }


def download_output_video(prompt_id: str, out_mp4: Path) -> bool:
    hist = http_json(f"{COMFY_URL}/history/{prompt_id}", timeout=10)
    if prompt_id not in hist:
        return False
    entry = hist[prompt_id]
    status = entry.get("status", {})
    if status.get("status_str") == "error":
        raise RuntimeError(f"ComfyUI job {prompt_id} failed: {status}")
    outputs = entry.get("outputs", {})
    video_info = None
    for node_out in outputs.values():
        for field in ("videos", "images", "gifs"):
            items = node_out.get(field) or []
            for item in items:
                fname = item.get("filename", "")
                if fname.lower().endswith((".mp4", ".webm", ".mkv", ".mov")):
                    video_info = item
                    break
            if video_info:
                break
        if video_info:
            break
    if not video_info:
        return False

    qs = urllib.parse.urlencode({
        "filename": video_info["filename"],
        "subfolder": video_info.get("subfolder", ""),
        "type": video_info.get("type", "output"),
    })
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(f"{COMFY_URL}/view?{qs}", timeout=60) as resp:
        out_mp4.write_bytes(resp.read())
    return True


def update_manifest_clip(char_id: str, state: str, rel_path: str) -> None:
    if not MANIFEST_FILE.exists():
        return
    m = json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))
    ch = m.get("characters", {}).get(char_id)
    if not ch:
        return
    ch.setdefault("assets", {}).setdefault("anim", {}).setdefault("clips", {})[state] = rel_path
    MANIFEST_FILE.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")


def wait_and_collect(keys: list[str], poll_sec: float = 5.0, max_wait_sec: float = 1800.0) -> None:
    start = time.time()
    pending = set(keys)
    while pending and (time.time() - start) < max_wait_sec:
        jobs = load_jobs()
        for key in list(pending):
            rec = jobs["jobs"].get(key)
            if not rec:
                pending.discard(key)
                continue
            if rec.get("status") == "done":
                pending.discard(key)
                continue
            char_id = rec["char_id"]
            state = rec["state"]
            anim_dir = ASSETS_DIR / "characters" / char_id / "anim"
            mp4_path = anim_dir / f"{state}_raw.mp4"
            webp_path = anim_dir / f"{state}.webp"
            strip_path = anim_dir / f"{state}_strip.png"
            try:
                ready = download_output_video(rec["prompt_id"], mp4_path)
            except Exception as exc:
                rec["status"] = "error"
                rec["error"] = str(exc)
                save_jobs(jobs)
                print(f"[ERROR] {key}: {exc}")
                pending.discard(key)
                continue
            if ready:
                stats = video_to_transparent_webp(mp4_path, webp_path, strip_path)
                rel = f"characters/{char_id}/anim/{state}.webp"
                update_manifest_clip(char_id, state, rel)
                rec["status"] = "done"
                rec["mp4"] = str(mp4_path)
                rec["webp"] = str(webp_path)
                rec["strip"] = str(strip_path)
                rec["stats"] = stats
                rec["finished_at"] = time.time()
                save_jobs(jobs)
                elapsed = rec["finished_at"] - rec.get("submitted_at", start)
                print(f"[DONE] {key} ({elapsed:.1f}s) -> {webp_path.name} ({stats['webp_frames']}f, {stats['bytes']//1024} KB)")
                pending.discard(key)
        if pending:
            time.sleep(poll_sec)
    if pending:
        print(f"[TIMEOUT] Still pending: {sorted(pending)}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["submit", "wait", "run", "serial"])
    ap.add_argument("--targets", nargs="+", required=True, help="Pairs like gemhwang:working claude:idle")
    ap.add_argument("--length", type=int, default=124)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--max-wait", type=float, default=3600.0)
    args = ap.parse_args()

    if args.action == "serial":
        for idx, t in enumerate(args.targets):
            char_id, state = t.split(":", 1)
            key = f"{char_id}:{state}"
            submit_job(char_id, state, length=args.length, seed=420261 + (idx + 1) * 137, force=args.force)
            wait_and_collect([key], max_wait_sec=args.max_wait)
        return 0

    keys: list[str] = []
    for idx, t in enumerate(args.targets):
        char_id, state = t.split(":", 1)
        keys.append(f"{char_id}:{state}")
        if args.action in {"submit", "run"}:
            submit_job(char_id, state, length=args.length, seed=420261 + idx * 137, force=args.force)

    if args.action in {"wait", "run"}:
        wait_and_collect(keys, max_wait_sec=args.max_wait)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
