#!/usr/bin/env python3
"""
Stable Diffusion WebUI (A1111) promptbook runner v2.

Generates images from promptbook.json via HTTP API.
Features: resume, retries, LoRA support, deterministic seeds, meta v2.
6GB GPU optimizations: VRAM check, batch_size=1 enforcement.
"""

from __future__ import annotations

import argparse
import base64
import json
import shutil
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple, Optional

# Ensure repo root is on sys.path when running this file directly.
# When executed as a script (python tools/sd/run_promptbook.py), Python adds
# only the script directory (tools/sd) to sys.path, so top-level packages like
# `aurion_core` are not importable unless we add the repo root explicitly.
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from aurion_core.path_policy import guard_repo_write


class SdRunnerError(RuntimeError):
    """Stable Diffusion runner error (ops-visible)."""


try:
    import requests
except ImportError:
    print("FAIL: 'requests' module not found. Install: pip install requests", file=sys.stderr)
    raise SystemExit(1)

try:
    from PIL import Image
except ImportError:
    print("FAIL: 'PIL' module not found. Install: pip install Pillow", file=sys.stderr)
    raise SystemExit(1)


def _http_json(url: str, method: str = "GET", data: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """HTTP helper: send request and return JSON response.

    Policy for ops scope:
    - never catch base Exception
    - raise SdRunnerError on failures with useful context
    """
    try:
        if method == "GET":
            resp = requests.get(url, timeout=60)
        elif method == "POST":
            resp = requests.post(url, json=data, headers={"Content-Type": "application/json"}, timeout=300)
        else:
            raise SdRunnerError(f"Unsupported method: {method}")

        resp.raise_for_status()
        try:
            return resp.json()
        except ValueError as e:
            # Non-JSON body
            preview = (resp.text or "")[:2000]
            raise SdRunnerError(f"Non-JSON response from {url}: {e}; body={preview}")

    except requests.exceptions.HTTPError as e:
        # Include response body for better diagnostics
        status = getattr(e.response, "status_code", "?")
        body_text = ""
        try:
            body_text = e.response.text or ""
        except OSError:
            body_text = ""
        body_preview = body_text[:2000] + ("... (truncated)" if len(body_text) > 2000 else "")

        # Try to parse JSON errors field
        json_errors = ""
        try:
            body_json = e.response.json()
            if isinstance(body_json, dict) and "errors" in body_json:
                json_errors = str(body_json.get("errors") or "")
        except ValueError:
            json_errors = ""

        msg = f"HTTP {status}: {e}"
        if body_preview:
            msg += f"\nResponse body: {body_preview}"
        if json_errors:
            msg += f"\nJSON errors: {json_errors}"
        raise SdRunnerError(msg)

    except requests.exceptions.RequestException as e:
        raise SdRunnerError(f"HTTP error: {e}")


def _check_webui_alive(api_base: str) -> bool:
    """Check if WebUI API is reachable."""
    try:
        _http_json(f"{api_base}/sdapi/v1/options", method="GET")
        return True
    except SdRunnerError:
        return False


def _get_vram_gb(api_base: str) -> float:
    """Get VRAM in GB via /sdapi/v1/memory. Returns 0.0 if unavailable."""
    try:
        mem = _http_json(f"{api_base}/sdapi/v1/memory", method="GET")
        # A1111 memory endpoint returns: {"ram": {...}, "cuda": {...}}
        cuda = mem.get("cuda", {})
        # Try different possible keys
        vram_total = cuda.get("system", {}).get("total", 0) or cuda.get("total", 0) or cuda.get("devices", [{}])[0].get("total", 0)
        if vram_total > 0:
            return vram_total / (1024 ** 3)  # bytes to GB
        return 0.0
    except SdRunnerError:
        return 0.0


def _retry(fn: Callable[[], Any], attempts: int = 5, operation_name: str = "operation") -> Any:
    """Retry wrapper without sleep. Attempts loop with clear logging."""
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except SdRunnerError as e:
            last_error = e
            if attempt < attempts:
                print(f"  [RETRY {attempt}/{attempts}] {operation_name} failed: {e}")
            else:
                print(f"  [FAIL] {operation_name} failed after {attempts} attempts: {e}")
    raise last_error


def _set_model(api_base: str, model_checkpoint: str) -> None:
    """Set A1111 model checkpoint via /sdapi/v1/options. With retry."""
    def _do_set():
        url = f"{api_base}/sdapi/v1/options"
        payload = {"sd_model_checkpoint": model_checkpoint}
        _http_json(url, method="POST", data=payload)
        return None
    _retry(_do_set, attempts=5, operation_name=f"set_model({model_checkpoint})")
    print(f"[OK] Model set: {model_checkpoint}")


def _txt2img(
    api_base: str,
    prompt: str,
    negative_prompt: str,
    width: int,
    height: int,
    steps: int,
    cfg_scale: float,
    sampler_name: str,
    seed: int,
    batch_size: int,
    n_iter: int,
) -> List[str]:
    """Generate images via /sdapi/v1/txt2img. Returns list of base64-encoded PNG strings. With retry."""
    def _do_txt2img():
        url = f"{api_base}/sdapi/v1/txt2img"
        payload = {
            "prompt": prompt,
            "negative_prompt": negative_prompt,
            "width": width,
            "height": height,
            "steps": steps,
            "cfg_scale": cfg_scale,
            "sampler_name": sampler_name,
            "seed": seed,
            "batch_size": batch_size,
            "n_iter": n_iter,
        }
        resp = _http_json(url, method="POST", data=payload)
        images = resp.get("images", [])
        if not images:
            raise SdRunnerError(f"txt2img returned no images. Response keys: {list(resp.keys())}")
        return images
    try:
        return _retry(_do_txt2img, attempts=5, operation_name=f"txt2img(seed={seed})")
    except SdRunnerError as e:
        error_str = str(e).lower()
        if "out of memory" in error_str or "oom" in error_str or "cuda" in error_str:
            raise SdRunnerError(f"WEBUI CRASHED (OOM): {e}")
        raise


def _apply_lora(prompt: str, lora_config: str | None, no_lora: bool = False) -> str:
    """Apply LoRA prefix to prompt if lora_config is present and no_lora is False."""
    if no_lora or not lora_config:
        return prompt
    # Format: "pixel_sprites:0.7" -> "<lora:pixel_sprites:0.7>"
    lora_tag = f"<lora:{lora_config}>"
    return f"{lora_tag}, {prompt}"


def _apply_chroma_key(im: Image.Image, chroma_color: str, tolerance: int = 15) -> Tuple[Image.Image, int]:
    """Apply chroma key: replace color with transparency. Returns (new image, pixels_removed_count)."""
    pixels_removed = 0
    try:
        # Parse hex color
        if chroma_color.startswith("#"):
            hex_color = chroma_color[1:]
        else:
            hex_color = chroma_color.replace("#", "")
        r_target = int(hex_color[0:2], 16)
        g_target = int(hex_color[2:4], 16)
        b_target = int(hex_color[4:6], 16)
        
        # Convert to RGBA if needed
        if im.mode != "RGBA":
            im = im.convert("RGBA")
        
        # Use putdata for better performance
        width, height = im.size
        pixels = list(im.getdata())
        
        new_pixels = []
        for pixel in pixels:
            if len(pixel) == 4:
                r, g, b, a = pixel
            else:
                r, g, b = pixel[:3]
                a = 255
            
            # Check if pixel is within tolerance of target color
            if (abs(r - r_target) <= tolerance and
                abs(g - g_target) <= tolerance and
                abs(b - b_target) <= tolerance):
                new_pixels.append((r, g, b, 0))  # Make transparent
                pixels_removed += 1
            else:
                new_pixels.append((r, g, b, a))
        
        im.putdata(new_pixels)
        return im, pixels_removed
    except SdRunnerError as e:
        print(f"    [WARN] Chroma key failed: {e}")
        return im, 0


def _apply_palette_clamp(im: Image.Image, num_colors: int, dither: bool = False) -> Image.Image:
    """Quantize image to N colors (palette clamp) for pixel art. Returns new image."""
    try:
        # Quantize RGB while preserving alpha.
        alpha = None
        if im.mode == "RGBA":
            alpha = im.split()[3]
            rgb = im.convert("RGB")
        else:
            rgb = im.convert("RGB")

        if dither:
            q = rgb.quantize(colors=num_colors, dither=Image.FLOYDSTEINBERG)
        else:
            q = rgb.quantize(colors=num_colors, dither=Image.NONE)

        rgb2 = q.convert("RGB")
        if alpha is not None:
            out = rgb2.convert("RGBA")
            out.putalpha(alpha)
            return out
        return rgb2
    except SdRunnerError as e:
        print(f"    [WARN] Palette clamp failed: {e}")
        return im


def _detect_drift_bg_ratio(im: Image.Image, chroma_color: str, tolerance: int = 25) -> float:
    """Detect background ratio (pixels close to chroma color). Returns ratio 0.0-1.0."""
    try:
        if chroma_color.startswith("#"):
            hex_color = chroma_color[1:]
        else:
            hex_color = chroma_color.replace("#", "")
        r_target = int(hex_color[0:2], 16)
        g_target = int(hex_color[2:4], 16)
        b_target = int(hex_color[4:6], 16)
        
        if im.mode != "RGB":
            im = im.convert("RGB")
        
        pixels = list(im.getdata())
        total = len(pixels)
        if total == 0:
            return 0.0
        
        matching = 0
        for pixel in pixels:
            r, g, b = pixel[:3]
            # Check if pixel is within tolerance
            if (abs(r - r_target) <= tolerance and
                abs(g - g_target) <= tolerance and
                abs(b - b_target) <= tolerance):
                matching += 1
        
        return matching / total
    except SdRunnerError as e:
        print(f"    [WARN] Drift detection failed: {e}")
        return 0.0


def _detect_tile_seam_mismatch(im: Image.Image) -> float:
    """Detect tile seam mismatch (edge differences). Returns average mismatch 0-255."""
    try:
        if im.mode != "RGB":
            im = im.convert("RGB")
        
        width, height = im.size
        if width < 2 or height < 2:
            return 0.0
        
        pixels = list(im.getdata())
        # Reshape to 2D
        img_data = [pixels[i:i+width] for i in range(0, len(pixels), width)]
        
        # Check left vs right edge
        left_right_diff = 0.0
        for y in range(height):
            left_px = img_data[y][0]
            right_px = img_data[y][width-1]
            # RGB difference
            diff = (abs(left_px[0] - right_px[0]) + 
                   abs(left_px[1] - right_px[1]) + 
                   abs(left_px[2] - right_px[2])) / 3.0
            left_right_diff += diff
        
        # Check top vs bottom edge
        top_bottom_diff = 0.0
        for x in range(width):
            top_px = img_data[0][x]
            bottom_px = img_data[height-1][x]
            diff = (abs(top_px[0] - bottom_px[0]) + 
                   abs(top_px[1] - bottom_px[1]) + 
                   abs(top_px[2] - bottom_px[2])) / 3.0
            top_bottom_diff += diff
        
        avg_mismatch = (left_right_diff / height + top_bottom_diff / width) / 2.0
        return avg_mismatch
    except SdRunnerError as e:
        print(f"    [WARN] Seam detection failed: {e}")
        return 0.0


def _replace_placeholders(text: str, shared: Dict[str, str]) -> str:
    """Replace {placeholder} with values from _shared dict."""
    if not text or not isinstance(text, str):
        return text
    
    result = text
    for key, value in shared.items():
        placeholder = f"{{{key}}}"
        if placeholder in result:
            result = result.replace(placeholder, value)
    
    return result


def _postprocess_image(path: Path, postprocess: Dict[str, Any] | None, category: str = "") -> None:
    """Postprocess image: chroma key, palette clamp, downscale with nearest neighbor if postprocess config is present."""
    if not postprocess:
        return
    
    downscale_to = postprocess.get("downscale_to")
    resample_str = (postprocess.get("downscale_filter") or postprocess.get("resample") or "nearest").lower()
    save_raw = bool(postprocess.get("save_raw", False))
    chroma_key = postprocess.get("chroma_key")
    palette_colors = postprocess.get("palette_colors")  # Optional: quantize to N colors
    
    try:
        with Image.open(path) as im:
            im = im.convert("RGBA")
            
            # STEP 1: Save RAW if requested (before any processing)
            if save_raw:
                raw_path = path.parent / path.name.replace(".png", "__raw.png")
                im.save(raw_path)
                print(f"    [POSTPROCESS] Saved raw: {raw_path.name}")
            
            # STEP 2: Downscale FIRST (before chroma key to avoid edge artifacts)
            if downscale_to:
                # Support both int (legacy) and [w, h] tuple
                if isinstance(downscale_to, (list, tuple)) and len(downscale_to) == 2:
                    down_w, down_h = int(downscale_to[0]), int(downscale_to[1])
                else:
                    down_w = down_h = int(downscale_to)
                
                if down_w > 0 and down_h > 0:
                    if resample_str == "nearest":
                        filt = Image.NEAREST
                    elif resample_str == "lanczos":
                        filt = Image.LANCZOS
                    else:
                        filt = Image.NEAREST
                    
                    im = im.resize((down_w, down_h), resample=filt)
                    print(f"    [POSTPROCESS] Downscaled to {down_w}x{down_h} ({resample_str})")
            
            # STEP 3: Apply chroma key AFTER downscale
            pixels_removed = 0
            if chroma_key:
                im, pixels_removed = _apply_chroma_key(im, chroma_key, tolerance=15)
                total_pixels = im.size[0] * im.size[1]
                pct_removed = (pixels_removed / total_pixels * 100) if total_pixels > 0 else 0
                print(f"    [POSTPROCESS] Applied chroma key: {chroma_key} (removed {pixels_removed}/{total_pixels} pixels, {pct_removed:.1f}%)")
            
            # STEP 4: Apply palette clamp AFTER chroma key
            if palette_colors and isinstance(palette_colors, int) and palette_colors > 0:
                im = _apply_palette_clamp(im, palette_colors, dither=False)
                print(f"    [POSTPROCESS] Applied palette clamp: {palette_colors} colors")
            
            # STEP 5: Save final image
            im.save(path)
    except SdRunnerError as e:
        print(f"    [WARN] Postprocess failed: {e}")


def plan_counts(promptbook: Dict[str, Any], categories: List[str] | None = None, limit: int | None = None) -> Tuple[Dict[str, int], int]:
    """
    Calculate deterministic plan: images per category and total.
    Returns: (dict of category -> count, total_images)
    """
    counts = {}
    total = 0
    
    for category, config in promptbook.items():
        # Skip _shared and other metadata
        if category.startswith("_"):
            continue
        if categories and category not in categories:
            continue
        if not isinstance(config, dict):
            continue
        
        prompts = config.get("prompts", [])
        if limit and limit > 0:
            prompts = prompts[:limit]
        # Count actual prompts (handle both string and dict formats)
        prompt_count = len(prompts)
        if prompt_count == 0:
            continue
        batch_size = config.get("batch_size", 1)
        n_iter = config.get("n_iter", 1)
        
        # Calculate images: each prompt can have variants
        total_images = 0
        for prompt_item in prompts:
            if isinstance(prompt_item, dict):
                variants = int(prompt_item.get("variants", 1))
            else:
                variants = 1
            total_images += variants * batch_size * n_iter
        
        counts[category] = total_images
        total += total_images
    
    return counts, total


def main() -> int:
    ap = argparse.ArgumentParser(description="Run promptbook.json through A1111 API v2")
    ap.add_argument("--api", default="http://127.0.0.1:7860", help="A1111 API base URL")
    ap.add_argument("--promptbook", default="tools/sd/promptbook.json", help="Path to promptbook.json")
    ap.add_argument("--out", default="sd_runs", help="Output directory root")
    ap.add_argument("--run-id", required=True, help="Run ID (e.g., run_test001)")
    ap.add_argument("--seed-base", type=int, default=100000, help="Base seed for deterministic generation")
    ap.add_argument("--variants-max", type=int, default=None, help="Cap variants per prompt (useful for smoke/fast)")
    ap.add_argument("--plan-only", action="store_true", help="Print plan and exit")
    ap.add_argument("--categories", default=None, help="Comma-separated category filter (e.g., icons_pixel,buildings)")
    ap.add_argument("--limit", type=int, default=None, help="Limit prompts per category (for testing)")
    ap.add_argument("--no-lora", action="store_true", help="Disable LoRA usage (ignore lora field in promptbook)")
    args = ap.parse_args()

    api_base = args.api.rstrip("/")
    promptbook_path = Path(args.promptbook).expanduser()
    # Force all writes through repo write guard
    repo_root = Path(__file__).resolve().parents[2]
    out_root = Path(args.out).expanduser()
    if not out_root.is_absolute():
        out_root = (repo_root / out_root).resolve()
    # Allow sd_runs as an extra toplevel output dir
    out_root = guard_repo_write(str(out_root), repo_root=repo_root, extra_allowed_toplevel=("sd_runs",), allow_create_dir=True)

    run_id = args.run_id
    seed_base = args.seed_base

    if not promptbook_path.exists():
        raise SystemExit(f"FAIL: promptbook not found: {promptbook_path}")

    # Load promptbook
    with promptbook_path.open(encoding="utf-8") as f:
        promptbook_raw = json.load(f)

    if not isinstance(promptbook_raw, dict):
        raise SystemExit("FAIL: promptbook must be a JSON object")
    
    # Support new schema (categories wrapper) and legacy schema
    if "categories" in promptbook_raw:
        # New schema: {_shared: {...}, categories: {...}}
        shared = promptbook_raw.get("_shared", {})
        promptbook = promptbook_raw.get("categories", {})
    else:
        # Legacy schema: top-level categories, ignore _shared keys
        shared = promptbook_raw.get("_shared", {})
        promptbook = {k: v for k, v in promptbook_raw.items() if not k.startswith("_")}

    # Parse categories filter
    categories_filter = None
    if args.categories:
        categories_filter = [c.strip() for c in args.categories.split(",") if c.strip()]

    # Plan-only mode (promptbook is already extracted categories dict)
    if args.plan_only:
        counts, total = plan_counts(promptbook, categories=categories_filter, limit=args.limit)
        print(f"[PLAN] Run ID: {run_id}")
        print(f"  Categories: {len(counts)}")
        for cat, count in sorted(counts.items()):
            print(f"    {cat}: {count} images")
        print(f"  Total images: {total}")
        return 0

    # Pre-flight: Check WebUI is alive
    if not _check_webui_alive(api_base):
        raise SystemExit(f"FAIL: Cannot reach A1111 API at {api_base}. Is the server running?")

    # Pre-flight: VRAM check
    vram_gb = _get_vram_gb(api_base)
    low_vram = vram_gb > 0 and vram_gb < 8.0
    if vram_gb > 0:
        print(f"[VRAM] Detected: {vram_gb:.1f} GB")
        if low_vram:
            print("[VRAM] Low VRAM detected (<8GB), will override batch_size/n_iter to 1 in-memory (promptbook.json unchanged)")
    else:
        print("[VRAM] Could not detect VRAM, assuming low VRAM mode")

    # Process each category with global seed index
    meta_all = {}
    global_prompt_index = 0
    
    # Build category list (filtered if needed)
    categories_to_process = []
    for category in promptbook.keys():
        # Skip _shared and other metadata
        if category.startswith("_"):
            continue
        if categories_filter and category not in categories_filter:
            continue
        categories_to_process.append(category)
    
    for category in categories_to_process:
        # Check WebUI is still alive before each category
        if not _check_webui_alive(api_base):
            print("\n[ABORT] WebUI API is down. Aborting remaining categories.")
            break

        config = promptbook[category]
        if not isinstance(config, dict):
            print(f"[SKIP] Invalid category config: {category}")
            continue

        model_checkpoint = config.get("model_checkpoint")
        if not model_checkpoint:
            print(f"[SKIP] Missing model_checkpoint in {category}")
            continue

        prompts = config.get("prompts", [])
        if not prompts:
            print(f"[SKIP] No prompts in {category}")
            continue

        # Apply limit
        if args.limit and args.limit > 0:
            prompts = prompts[:args.limit]
            print(f"[LIMIT] Processing only first {len(prompts)} prompts (--limit {args.limit})")

        # Resume check: skip if meta.json exists
        meta_path = out_root / category / run_id / "meta.json"
        if meta_path.exists():
            print(f"\n[SKIP] {category} already has meta.json: {meta_path}")
            print("  (Resume: category completed, skipping)")
            continue

        print(f"\n[CATEGORY] {category}")
        print(f"  Model: {model_checkpoint}")
        print(f"  Prompts: {len(prompts)}")

        # Enforce batch_size=1 for low VRAM (n_iter is sequential, doesn't increase VRAM)
        effective_batch_size = config.get("batch_size", 1)
        effective_n_iter = config.get("n_iter", 1)
        if low_vram:
            if effective_batch_size > 1:
                print(f"  [VRAM] Overriding batch_size={effective_batch_size}->1 (n_iter={effective_n_iter} unchanged)")
                effective_batch_size = 1

        # Prepare output directory
        cat_out = guard_repo_write(str(out_root / category / run_id / "images"), repo_root=repo_root, extra_allowed_toplevel=("sd_runs",), allow_create_dir=True)
        cat_out.mkdir(parents=True, exist_ok=True)

        # Process category with error handling
        status = "ok"
        failed_reason = None
        images_generated = []
        seeds_used = []

        try:
            # Set model with retry (always switch model per category)
            try:
                _set_model(api_base, model_checkpoint)
            except SdRunnerError as e:
                status = "failed"
                failed_reason = f"set_model failed: {e}"
                print(f"  [FAIL] {failed_reason}")
                # Check if WebUI crashed
                if not _check_webui_alive(api_base):
                    failed_reason = f"WEBUI CRASHED (OOM): {e}"
                    print(f"  [ABORT] {failed_reason}")
                    break

            # Generate for each prompt (only if model set succeeded)
            if status == "ok":
                lora_config = None if args.no_lora else config.get("lora")
                if args.no_lora and config.get("lora"):
                    print(f"  [NO-LORA] LoRA disabled via --no-lora flag (ignoring lora: {config.get('lora')})")
                
                # Determine render size (for icons_pixel with render_size)
                render_size = config.get("render_size")
                if render_size and isinstance(render_size, (list, tuple)) and len(render_size) == 2:
                    render_width, render_height = int(render_size[0]), int(render_size[1])
                else:
                    render_width = config.get("width", 512)
                    render_height = config.get("height", 512)
                
                for prompt_idx, prompt_item in enumerate(prompts):
                    # Check WebUI is still alive before each prompt
                    if not _check_webui_alive(api_base):
                        print("\n[ABORT] WebUI API is down. Aborting remaining prompts.")
                        status = "failed"
                        failed_reason = "WEBUI CRASHED (OOM): API unreachable"
                        break

                    # Parse prompt: support both string (legacy) and dict (named prompts)
                    if isinstance(prompt_item, dict):
                        prompt_key = prompt_item.get("key", f"p{prompt_idx:02d}")
                        prompt_text = prompt_item.get("prompt", "")
                        prompt_negative_override = prompt_item.get("negative_override")
                        out_name_override = prompt_item.get("out_name")
                        prompt_seed_override = prompt_item.get("seed")  # Optional seed override
                        variants = int(prompt_item.get("variants", 1))  # Number of variants to generate
                    else:
                        # Legacy string format
                        prompt_key = f"p{prompt_idx:02d}"
                        prompt_text = str(prompt_item)
                        prompt_negative_override = None
                        out_name_override = None
                        prompt_seed_override = None
                        variants = 1

                    # Optional cap on variants (used by nightly Smoke/Fast)
                    if args.variants_max is not None and args.variants_max > 0:
                        variants = min(variants, int(args.variants_max))

                    # Optional cap on variants (used by nightly Smoke/Fast)
                    if args.variants_max is not None and args.variants_max > 0:
                        variants = min(variants, int(args.variants_max))
                    
                    if not prompt_text:
                        print(f"  [SKIP] Prompt {prompt_idx + 1} has empty prompt text")
                        continue

                    # Replace placeholders in prompt
                    prompt_text = _replace_placeholders(prompt_text, shared)

                    # Category-level prompt prefix/suffix (optional)
                    prompt_prefix = _replace_placeholders(config.get("prompt_prefix", "") or "", shared)
                    prompt_suffix = _replace_placeholders(config.get("prompt_suffix", "") or "", shared)
                    prompt_fragments = [s.strip() for s in [prompt_prefix, prompt_text, prompt_suffix] if s and s.strip()]
                    prompt_text = ", ".join(prompt_fragments)
                    
                    # Base seed for this prompt (override or calculated)
                    if prompt_seed_override is not None:
                        prompt_base_seed = int(prompt_seed_override)
                    else:
                        prompt_base_seed = seed_base + global_prompt_index
                        global_prompt_index += 1
                    
                    # Apply LoRA if present and not disabled
                    use_lora = not args.no_lora and lora_config is not None
                    final_prompt = _apply_lora(prompt_text, lora_config, no_lora=args.no_lora)
                    
                    # Build effective negative: combine shared + category + item override
                    negative_parts = []
                    # Category-level negative (with placeholders)
                    cat_negative = config.get("negative_prompt", "")
                    if cat_negative:
                        cat_negative = _replace_placeholders(cat_negative, shared)
                        negative_parts.append(cat_negative)
                    # Item-level override (with placeholders)
                    if prompt_negative_override:
                        prompt_negative_override = _replace_placeholders(prompt_negative_override, shared)
                        negative_parts.append(prompt_negative_override)
                    
                    effective_negative = ", ".join(filter(None, negative_parts))
                    if not effective_negative:
                        effective_negative = ""  # Always send negative (even if empty)
                    
                    print(f"  [PROMPT {prompt_idx + 1}/{len(prompts)}] key={prompt_key} variants={variants}")
                    if use_lora:
                        print(f"    [LoRA] {lora_config}")
                    print(f"    {final_prompt[:80]}...")

                    # Generate variants (each with different seed)
                    prompt_images = []
                    prompt_seeds = []
                    
                    for variant_idx in range(variants):
                        variant_is_rejected = False
                        variant_reject_reason = None
                        variant_seed = prompt_base_seed + variant_idx
                        
                        if variant_idx > 0:
                            # Check WebUI is still alive before each variant
                            if not _check_webui_alive(api_base):
                                print("\n[ABORT] WebUI API is down. Aborting remaining variants.")
                                status = "failed"
                                failed_reason = "WEBUI CRASHED (OOM): API unreachable"
                                break
                        
                        print(f"    [VARIANT {variant_idx + 1}/{variants}] seed={variant_seed}")
                        
                        images = None
                        lora_used = False
                        retry_without_lora = False
                        
                        try:
                            # Build base payload
                            payload_base = {
                                "prompt": final_prompt,
                                "negative_prompt": effective_negative,
                                "width": render_width,
                                "height": render_height,
                                "steps": config.get("steps", 25),
                                "cfg_scale": config.get("cfg_scale", 7.0),
                                "sampler_name": config.get("sampler_name", "Euler a"),
                                "seed": variant_seed,
                                "batch_size": effective_batch_size,
                                "n_iter": effective_n_iter,
                            }
                            
                            # Merge payload_extra if present
                            payload_extra = config.get("payload_extra", {})
                            if isinstance(payload_extra, dict):
                                payload_base.update(payload_extra)
                            
                            images = _txt2img(
                                api_base=api_base,
                                prompt=payload_base["prompt"],
                                negative_prompt=payload_base["negative_prompt"],
                                width=payload_base["width"],
                                height=payload_base["height"],
                                steps=payload_base["steps"],
                                cfg_scale=payload_base["cfg_scale"],
                                sampler_name=payload_base["sampler_name"],
                                seed=payload_base["seed"],
                                batch_size=payload_base["batch_size"],
                                n_iter=payload_base["n_iter"],
                            )
                            lora_used = use_lora

                        except SdRunnerError as e:
                            error_str = str(e)
                            # Check for dtype crash error
                            if use_lora and ("Input type (float) and bias type (struct c10::Half)" in error_str or 
                                            "Input type (float) and bias type" in error_str):
                                print("      [DTYPE CRASH] Detected LoRA dtype error, retrying without LoRA...")
                                retry_without_lora = True
                            else:
                                print(f"      [FAIL] Variant {variant_idx + 1} failed: {error_str}")
                                if status == "ok":
                                    status = "failed"
                                    failed_reason = f"txt2img failed at prompt {prompt_idx + 1} (key={prompt_key}, variant {variant_idx + 1}): {error_str}"
                                # Check if WebUI crashed
                                if not _check_webui_alive(api_base) or "WEBUI CRASHED" in error_str:
                                    failed_reason = f"WEBUI CRASHED (OOM): {error_str}"
                                    print(f"  [ABORT] {failed_reason}")
                                    break
                                # Continue to next variant
                                continue

                        # Retry without LoRA if dtype crash occurred
                        if retry_without_lora:
                            try:
                                final_prompt_no_lora = prompt_text
                                print(f"      [RETRY] Without LoRA: {final_prompt_no_lora[:80]}...")
                                
                                # Build retry payload (same as above but without LoRA)
                                payload_retry = {
                                    "prompt": final_prompt_no_lora,
                                    "negative_prompt": effective_negative,
                                    "width": render_width,
                                    "height": render_height,
                                    "steps": config.get("steps", 25),
                                    "cfg_scale": config.get("cfg_scale", 7.0),
                                    "sampler_name": config.get("sampler_name", "Euler a"),
                                    "seed": variant_seed,
                                    "batch_size": effective_batch_size,
                                    "n_iter": effective_n_iter,
                                }
                                
                                # Merge payload_extra if present
                                payload_extra = config.get("payload_extra", {})
                                if isinstance(payload_extra, dict):
                                    payload_retry.update(payload_extra)
                                
                                images = _txt2img(
                                    api_base=api_base,
                                    prompt=payload_retry["prompt"],
                                    negative_prompt=payload_retry["negative_prompt"],
                                    width=payload_retry["width"],
                                    height=payload_retry["height"],
                                    steps=payload_retry["steps"],
                                    cfg_scale=payload_retry["cfg_scale"],
                                    sampler_name=payload_retry["sampler_name"],
                                    seed=payload_retry["seed"],
                                    batch_size=payload_retry["batch_size"],
                                    n_iter=payload_retry["n_iter"],
                                )
                                lora_used = False
                                print("      [OK] Retry succeeded without LoRA")
                            except SdRunnerError as e2:
                                error_str = str(e2)
                                print(f"      [FAIL] Retry without LoRA also failed: {error_str}")
                                if status == "ok":
                                    status = "failed"
                                    failed_reason = f"txt2img failed at prompt {prompt_idx + 1} (key={prompt_key}, variant {variant_idx + 1}, with and without LoRA): {error_str}"
                                # Check if WebUI crashed
                                if not _check_webui_alive(api_base) or "WEBUI CRASHED" in error_str:
                                    failed_reason = f"WEBUI CRASHED (OOM): {error_str}"
                                    print(f"  [ABORT] {failed_reason}")
                                    break
                                continue

                        # Save images if generation succeeded
                        if images:
                            postprocess_config = config.get("postprocess")
                            chroma_key = postprocess_config.get("chroma_key") if postprocess_config else None
                            
                            for img_idx, img_base64 in enumerate(images):
                                img_bytes = base64.b64decode(img_base64)
                                
                                # Deterministic filename: category__key__v{variant_idx:02d}__s{seed}.png
                                if out_name_override:
                                    if variants > 1:
                                        base_name = f"{out_name_override}__v{variant_idx:02d}"
                                    else:
                                        base_name = out_name_override
                                else:
                                    if variants > 1:
                                        base_name = f"{category}__{prompt_key}__v{variant_idx:02d}__s{variant_seed}"
                                    else:
                                        base_name = f"{category}__{prompt_key}__s{variant_seed}"
                                
                                # For batch_size > 1, add image index
                                if len(images) > 1:
                                    img_filename = f"{base_name}_i{img_idx:02d}.png"
                                else:
                                    img_filename = f"{base_name}.png"
                                
                                img_path = guard_repo_write(str(cat_out / img_filename), repo_root=repo_root, extra_allowed_toplevel=("sd_runs",), allow_create_dir=True)
                                guard_repo_write(str(img_path), repo_root=repo_root, extra_allowed_toplevel=("sd_runs",)).write_bytes(img_bytes)
                                
                                # Drift detection for pixel icons/items (before postprocess)
                                needs_retry = False
                                retry_reason = None
                                is_rejected = False
                                
                                if chroma_key and category in ("icons_pixel", "items_pixel"):
                                    with Image.open(img_path) as im_raw:
                                        bg_ratio = _detect_drift_bg_ratio(im_raw, chroma_key, tolerance=25)
                                        if bg_ratio < 0.45:
                                            needs_retry = True
                                            retry_reason = "LOW_BG"
                                            print(f"      [DRIFT] bg_ratio={bg_ratio:.2f} retry=1 reason=LOW_BG (expected high bg for solid background)")
                                        elif bg_ratio > 0.93:
                                            needs_retry = True
                                            retry_reason = "HIGH_BG"
                                            print(f"      [DRIFT] bg_ratio={bg_ratio:.2f} retry=1 reason=HIGH_BG (too empty)")
                                
                                # Drift detection for tiles (seam check)
                                if category == "tiles_pixel":
                                    with Image.open(img_path) as im_raw:
                                        seam_mismatch = _detect_tile_seam_mismatch(im_raw)
                                        if seam_mismatch > 18.0:
                                            needs_retry = True
                                            retry_reason = "SEAM_MISMATCH"
                                            print(f"      [DRIFT] seam_mismatch={seam_mismatch:.1f} retry=1 reason=SEAM_MISMATCH (threshold=18)")
                                
                                # Retry logic (max 2 retries) + REJECT if still fails
                                retry_count = 0
                                max_retries = 2
                                
                                while needs_retry and retry_count < max_retries:
                                    retry_count += 1
                                    print(f"      [RETRY {retry_count}/{max_retries}] Drift detected: {retry_reason}")
                                    
                                    # Enhance prompt/negative for retry
                                    retry_prompt = final_prompt
                                    retry_negative = effective_negative
                                    
                                    if retry_reason in ("LOW_BG", "HIGH_BG"):
                                        retry_prompt += ", ON PURE SOLID #ff00ff BACKGROUND ONLY, NO BACKGROUND OBJECTS"
                                        retry_negative += ", building, architecture, house, castle, tower, church, city, village, landscape, scene, background, environment, room, floor, wall, table, hands, holding, arm, fingers, person, portrait, face, character, vehicle, car, truck, bike, motorcycle"
                                    elif retry_reason == "SEAM_MISMATCH":
                                        retry_prompt += ", perfectly seamless tileable edges, no seams"
                                        retry_negative += ", border, frame, vignette, shadow, perspective"
                                    
                                    try:
                                        retry_seed = variant_seed + 10000 * retry_count  # Offset seed for retry
                                        retry_images = _txt2img(
                                            api_base=api_base,
                                            prompt=retry_prompt,
                                            negative_prompt=retry_negative,
                                            width=render_width,
                                            height=render_height,
                                            steps=config.get("steps", 25),
                                            cfg_scale=config.get("cfg_scale", 7.0),
                                            sampler_name=config.get("sampler_name", "Euler a"),
                                            seed=retry_seed,
                                            batch_size=effective_batch_size,
                                            n_iter=1,  # Single image for retry
                                        )
                                        
                                        if retry_images:
                                            retry_img_bytes = base64.b64decode(retry_images[0])
                                            guard_repo_write(str(img_path), repo_root=repo_root, extra_allowed_toplevel=("sd_runs",)).write_bytes(retry_img_bytes)
                                            
                                            # Re-check drift
                                            needs_retry = False
                                            if chroma_key and category in ("icons_pixel", "items_pixel"):
                                                with Image.open(img_path) as im_retry:
                                                    bg_ratio = _detect_drift_bg_ratio(im_retry, chroma_key, tolerance=25)
                                                    if bg_ratio < 0.35:
                                                        needs_retry = True
                                                        print(f"      [DRIFT] Retry {retry_count} still has drift: bg_ratio={bg_ratio:.2f} (LOW_BG)")
                                                    elif bg_ratio > 0.95:
                                                        needs_retry = True
                                                        print(f"      [DRIFT] Retry {retry_count} still has drift: bg_ratio={bg_ratio:.2f} (HIGH_BG)")
                                            elif category == "tiles_pixel":
                                                with Image.open(img_path) as im_retry:
                                                    seam_mismatch = _detect_tile_seam_mismatch(im_retry)
                                                    if seam_mismatch > 18.0:
                                                        needs_retry = True
                                                        print(f"      [DRIFT] Retry {retry_count} still has drift: seam_mismatch={seam_mismatch:.1f}")
                                            
                                            if not needs_retry:
                                                print(f"      [OK] Retry {retry_count} succeeded, drift fixed")
                                    except SdRunnerError as e:
                                        print(f"      [WARN] Retry {retry_count} failed: {e}")
                                        needs_retry = False  # Give up after retry failure
                                
                                # REJECT if drift persists after retries
                                if needs_retry:
                                    is_rejected = True
                                    variant_is_rejected = True
                                    variant_reject_reason = retry_reason
                                    reject_dir = cat_out.parent / "rejects"
                                    reject_dir.mkdir(exist_ok=True)
                                    reject_filename = img_filename.replace(".png", f"__REJECT_{retry_reason.lower()}.png")
                                    reject_path = reject_dir / reject_filename
                                    shutil.move(str(img_path), str(reject_path))
                                    print(f"      [REJECT] Drift persisted after {max_retries} retries, moved to rejects/: {reject_filename}")
                                
                                # Skip postprocess and import if rejected
                                if is_rejected:
                                    continue
                                
                                # Apply postprocess (downscale, chroma key, palette clamp)
                                _postprocess_image(img_path, postprocess_config, category=category)
                                
                                images_generated.append(str(img_path.relative_to(out_root)))
                                prompt_images.append(str(img_path.relative_to(out_root)))
                                print(f"      [OK] {img_filename}")
                        
                        # Record variant status (after all images in variant are processed)
                        # Count images for this variant (only non-rejected ones are in prompt_images)
                        variant_image_count = len([p for p in prompt_images if f"__v{variant_idx:02d}__" in p or (variant_idx == 0 and f"__s{variant_seed}" in p)])
                        prompt_seeds.append({
                            "variant": variant_idx,
                            "seed": variant_seed,
                            "images": variant_image_count,
                            "lora_used": lora_used,
                            "status": "rejected" if variant_is_rejected else "ok",
                            "reject_reason": variant_reject_reason if variant_is_rejected else None
                        })

                    # Record all variants in seeds_used
                    if prompt_seeds:
                        seeds_used.append({
                            "prompt_idx": prompt_idx,
                            "key": prompt_key,
                            "variants": variants,
                            "base_seed": prompt_base_seed,
                            "seeds": prompt_seeds
                        })

        except SdRunnerError as e:
            status = "failed"
            failed_reason = f"Category processing failed: {e}"
            print(f"  [FAIL] {failed_reason}")
            if not _check_webui_alive(api_base):
                print("  [ABORT] WebUI API is down. Aborting remaining categories.")
                break

        # Write meta.json v2 (always, even on failure)
        meta = {
            "schema": "sd_run_meta_v2",
            "category": category,
            "run_id": run_id,
            "status": status,
            "failed_reason": failed_reason,
            "model_checkpoint": model_checkpoint,
            "config": config,
            "seed_base": seed_base,
            "images": images_generated,
            "seeds": seeds_used,
        }
        meta_path.parent.mkdir(parents=True, exist_ok=True)
        with meta_path.open("w", encoding="utf-8") as f:
            json.dump(meta, f, indent=2, sort_keys=True, ensure_ascii=False)
        meta_all[category] = meta
        
        if status == "ok":
            print(f"  [OK] Meta saved: {meta_path}")
        else:
            print(f"  [FAIL] Meta saved (with failure): {meta_path}")

        # Abort remaining categories if WebUI crashed
        if not _check_webui_alive(api_base):
            print("\n[ABORT] WebUI API is down. Aborting remaining categories.")
            break

    # Summary
    print(f"\n[SUMMARY] Run ID: {run_id}")
    print(f"  Categories processed: {len(meta_all)}")
    total_images = sum(len(m.get("images", [])) for m in meta_all.values())
    print(f"  Total images: {total_images}")
    ok_count = sum(1 for m in meta_all.values() if m.get("status") == "ok")
    failed_count = len(meta_all) - ok_count
    if failed_count > 0:
        print(f"  Status: {ok_count} OK, {failed_count} FAILED")
    else:
        print("  Status: All OK")
    print(f"  Output: {out_root}")

    return 0 if failed_count == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
