#!/usr/bin/env python3
"""
Portfolio Photo Optimizer & Thumbnail Generator
Gustavo Martinez Photography

Creates web-optimized copies of selected photographs without modifying originals:
  - Full web image: 2048px long edge, progressive JPEG (quality 85), sRGB/ICC preserved
  - Contact sheet thumbnail: 800px long edge, progressive JPEG (quality 80)

Usage:
  Interactive (opens macOS Finder picker):
      python3 scripts/process_photos.py

  CLI with files or folders:
      python3 scripts/process_photos.py path/to/img1.jpg path/to/folder/ --project japan

  Custom output directory or dimensions:
      python3 scripts/process_photos.py img.jpg --out ./my_export --full-max 2048 --thumb-max 800
"""

from __future__ import annotations

import argparse
import json
import platform
import re
import subprocess
import sys
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

try:
    from PIL import Image, ImageOps
except ImportError as exc:
    sys.stderr.write(
        "Error: Pillow is required. Install it with: python3 -m pip install Pillow\n"
    )
    raise SystemExit(1) from exc


DEFAULT_FULL_MAX_PX = 2048
DEFAULT_FULL_QUALITY = 85
DEFAULT_THUMB_MAX_PX = 800
DEFAULT_THUMB_QUALITY = 80
DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent.parent / "processed_output"

SUPPORTED_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".tif",
    ".tiff",
    ".webp",
    ".heic",
    ".heif",
}


@dataclass(frozen=True)
class ProcessedResult:
    source: Path
    full_path: Path
    thumb_path: Path
    filename: str
    title: str
    orig_size: tuple[int, int]
    full_size: tuple[int, int]
    thumb_size: tuple[int, int]
    orig_bytes: int
    full_bytes: int
    thumb_bytes: int


def to_snake_case(stem: str) -> str:
    """Convert a filename stem into clean ASCII snake_case matching portfolio conventions."""
    normalized = unicodedata.normalize("NFKD", stem)
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    # Remove apostrophes before word splitting so "Elder's Song" -> "elders_song"
    ascii_text = ascii_text.replace("'", "").replace("\u2019", "")
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", ascii_text).strip("_").lower()
    return slug or "image"


def to_title_case(snake_stem: str) -> str:
    """Convert a snake_case stem into a readable title."""
    words = [w for w in snake_stem.split("_") if w]
    return " ".join(word.capitalize() for word in words) if words else "Untitled"


def sanitize_project_slug(project: str | None) -> str:
    """Normalize an optional project folder name into safe kebab-case."""
    if not project:
        return ""
    normalized = unicodedata.normalize("NFKD", project)
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-zA-Z0-9]+", "-", ascii_text).strip("-").lower()


def collect_input_files(paths: Iterable[Path]) -> list[Path]:
    """Expand files and directories into a deduplicated, sorted list of supported images."""
    collected: list[Path] = []
    seen: set[Path] = set()

    for raw_path in paths:
        path = Path(raw_path).expanduser().resolve()
        if not path.exists():
            sys.stderr.write(f"Warning: Skipping missing path: {raw_path}\n")
            continue

        candidates: list[Path]
        if path.is_dir():
            candidates = sorted(
                p for p in path.iterdir()
                if p.is_file() and not p.name.startswith(".")
            )
        else:
            candidates = [path]

        for candidate in candidates:
            if candidate.name.startswith("."):
                continue
            if candidate.suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue
            if candidate not in seen:
                seen.add(candidate)
                collected.append(candidate)

    return collected


def resize_long_edge(img: Image.Image, max_px: int) -> Image.Image:
    """Resize image so its longest edge is <= max_px without upscaling."""
    width, height = img.size
    long_edge = max(width, height)
    if long_edge <= max_px:
        return img.copy()

    scale = max_px / float(long_edge)
    new_width = max(1, round(width * scale))
    new_height = max(1, round(height * scale))
    return img.resize((new_width, new_height), Image.Resampling.LANCZOS)


def _open_image_with_fallback(src_path: Path) -> tuple[Image.Image, bytes | None]:
    """Open an image with Pillow, falling back to macOS `sips` for HEIC/HEIF if needed."""
    try:
        with Image.open(src_path) as raw:
            icc_profile = raw.info.get("icc_profile")
            oriented = ImageOps.exif_transpose(raw)
            oriented.load()
            return oriented, icc_profile
    except Exception:
        if platform.system() == "Darwin" and src_path.suffix.lower() in {".heic", ".heif"}:
            with tempfile.TemporaryDirectory() as tmpdir:
                tmp_jpg = Path(tmpdir) / "converted.jpg"
                subprocess.run(
                    ["sips", "-s", "format", "jpeg", str(src_path), "--out", str(tmp_jpg)],
                    check=True,
                    capture_output=True,
                )
                with Image.open(tmp_jpg) as raw:
                    icc_profile = raw.info.get("icc_profile")
                    oriented = ImageOps.exif_transpose(raw)
                    oriented.load()
                    return oriented, icc_profile
        raise


def _to_rgb_for_jpeg(img: Image.Image) -> Image.Image:
    """Ensure image is in RGB mode suitable for progressive JPEG export."""
    if img.mode == "RGB":
        return img
    if img.mode.startswith("I;16"):
        return img.point(lambda i: i * (1.0 / 256.0)).convert("L").convert("RGB")
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        background = Image.new("RGB", rgba.size, (0, 0, 0))
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return img.convert("RGB")


def _unique_filename(base_stem: str, used_names: set[str]) -> str:
    """Return a unique `<stem>.jpg` filename within the current batch."""
    candidate = f"{base_stem}.jpg"
    counter = 2
    while candidate in used_names:
        candidate = f"{base_stem}_{counter}.jpg"
        counter += 1
    used_names.add(candidate)
    return candidate


def _save_jpeg(img: Image.Image, dest: Path, quality: int, icc_profile: bytes | None) -> None:
    save_kwargs: dict[str, object] = {
        "format": "JPEG",
        "quality": quality,
        "optimize": True,
        "progressive": True,
    }
    if icc_profile:
        save_kwargs["icc_profile"] = icc_profile
    img.save(dest, **save_kwargs)


def process_image(
    src_path: Path,
    photos_dir: Path,
    thumbs_dir: Path,
    *,
    full_max: int = DEFAULT_FULL_MAX_PX,
    thumb_max: int = DEFAULT_THUMB_MAX_PX,
    full_quality: int = DEFAULT_FULL_QUALITY,
    thumb_quality: int = DEFAULT_THUMB_QUALITY,
    snake_case: bool = True,
    used_names: set[str] | None = None,
) -> ProcessedResult:
    """Create optimized full-res and thumbnail JPEG copies of `src_path`."""
    src_path = Path(src_path).resolve()
    orig_bytes = src_path.stat().st_size

    img, icc_profile = _open_image_with_fallback(src_path)
    orig_size = img.size
    rgb_img = _to_rgb_for_jpeg(img)

    stem = to_snake_case(src_path.stem) if snake_case else src_path.stem
    if used_names is None:
        used_names = set()
    filename = _unique_filename(stem, used_names)

    full_img = resize_long_edge(rgb_img, full_max)
    thumb_img = resize_long_edge(rgb_img, thumb_max)

    full_path = photos_dir / filename
    thumb_path = thumbs_dir / filename

    _save_jpeg(full_img, full_path, full_quality, icc_profile)
    _save_jpeg(thumb_img, thumb_path, thumb_quality, icc_profile)

    return ProcessedResult(
        source=src_path,
        full_path=full_path,
        thumb_path=thumb_path,
        filename=filename,
        title=to_title_case(Path(filename).stem),
        orig_size=orig_size,
        full_size=full_img.size,
        thumb_size=thumb_img.size,
        orig_bytes=orig_bytes,
        full_bytes=full_path.stat().st_size,
        thumb_bytes=thumb_path.stat().st_size,
    )


def process_batch(
    input_paths: Iterable[Path],
    output_dir: Path,
    *,
    project: str | None = None,
    full_max: int = DEFAULT_FULL_MAX_PX,
    thumb_max: int = DEFAULT_THUMB_MAX_PX,
    full_quality: int = DEFAULT_FULL_QUALITY,
    thumb_quality: int = DEFAULT_THUMB_QUALITY,
    snake_case: bool = True,
) -> list[ProcessedResult]:
    """Process a batch of images into `<output_dir>/photos/` and `<output_dir>/thumbnails/`."""
    files = collect_input_files(input_paths)
    if not files:
        return []

    project_slug = sanitize_project_slug(project)
    photos_dir = Path(output_dir) / "photos" / project_slug if project_slug else Path(output_dir) / "photos"
    thumbs_dir = Path(output_dir) / "thumbnails" / project_slug if project_slug else Path(output_dir) / "thumbnails"
    photos_dir.mkdir(parents=True, exist_ok=True)
    thumbs_dir.mkdir(parents=True, exist_ok=True)

    used_names: set[str] = set()
    results: list[ProcessedResult] = []
    for file_path in files:
        results.append(
            process_image(
                file_path,
                photos_dir,
                thumbs_dir,
                full_max=full_max,
                thumb_max=thumb_max,
                full_quality=full_quality,
                thumb_quality=thumb_quality,
                snake_case=snake_case,
                used_names=used_names,
            )
        )
    return results


def pick_files_macos() -> list[Path]:
    """Open native macOS Finder dialog to select one or more images."""
    if platform.system() != "Darwin":
        return []

    script = r'''
set chosenFiles to choose file with prompt "Select photos to optimize for the portfolio:" of type {"public.image"} with multiple selections allowed
set outputPaths to {}
repeat with aFile in chosenFiles
    set end of outputPaths to POSIX path of aFile
end repeat
set AppleScript's text item delimiters to linefeed
return outputPaths as text
'''
    proc = subprocess.run(
        ["osascript", "-e", script],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        # User cancelled dialog (error -128) or osascript unavailable
        return []

    return [Path(line.strip()) for line in proc.stdout.splitlines() if line.strip()]


def prompt_project_macos() -> str | None:
    """Ask for an optional project folder name via native macOS dialog."""
    if platform.system() != "Darwin":
        return None

    script = r'''
display dialog "Optional project subfolder name (e.g. japan, lucha-libre, 2-de-octubre, posadas, orgullo). Leave blank to place directly in photos/ and thumbnails/:" default answer "" with title "Portfolio Photo Optimizer" buttons {"Skip", "Continue"} default button "Continue"
set btn to button returned of result
set txt to text returned of result
if btn is "Skip" then
    return ""
end if
return txt
'''
    proc = subprocess.run(
        ["osascript", "-e", script],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        return None
    cleaned = proc.stdout.strip()
    return cleaned or None


def format_bytes(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.0f} KB"
    return f"{size / (1024 * 1024):.2f} MB"


def generate_data_snippet(results: Sequence[ProcessedResult], project_slug: str | None) -> str:
    """Generate ready-to-paste frame entries for js/data.js."""
    folder = sanitize_project_slug(project_slug) or "<project>"
    entries = []
    for idx, r in enumerate(results, start=1):
        w, h = r.full_size
        aspect = "3/2" if w >= h else "2/3"
        entry = {
            "id": f"{folder[:2]}-{idx:02d}",
            "frameNum": f"{idx:02d}",
            "src": f"assets/photos/{folder}/{r.filename}",
            "thumb": f"assets/thumbnails/{folder}/{r.filename}",
            "aspectRatio": aspect,
            "title": r.title,
            "caption": "",
        }
        entries.append(json.dumps(entry, indent=4, ensure_ascii=False))
    return ",\n".join(entries)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create web-optimized photos (2048px) and thumbnails (800px) without modifying originals."
    )
    parser.add_argument(
        "inputs",
        nargs="*",
        type=Path,
        help="Image files or directories to process. If omitted on macOS, opens Finder picker.",
    )
    parser.add_argument(
        "-o",
        "--out",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Output folder for copies (default: {DEFAULT_OUTPUT_DIR})",
    )
    parser.add_argument(
        "-p",
        "--project",
        type=str,
        default=None,
        help="Optional project subfolder name (e.g. japan, lucha-libre).",
    )
    parser.add_argument(
        "--full-max",
        type=int,
        default=DEFAULT_FULL_MAX_PX,
        help=f"Max long edge in px for full web images (default: {DEFAULT_FULL_MAX_PX}).",
    )
    parser.add_argument(
        "--thumb-max",
        type=int,
        default=DEFAULT_THUMB_MAX_PX,
        help=f"Max long edge in px for thumbnails (default: {DEFAULT_THUMB_MAX_PX}).",
    )
    parser.add_argument(
        "--full-quality",
        type=int,
        default=DEFAULT_FULL_QUALITY,
        help=f"JPEG quality for full web images (default: {DEFAULT_FULL_QUALITY}).",
    )
    parser.add_argument(
        "--thumb-quality",
        type=int,
        default=DEFAULT_THUMB_QUALITY,
        help=f"JPEG quality for thumbnails (default: {DEFAULT_THUMB_QUALITY}).",
    )
    parser.add_argument(
        "--keep-names",
        action="store_true",
        help="Keep original filename stems instead of converting to snake_case.",
    )
    parser.add_argument(
        "--gui",
        action="store_true",
        help="Use macOS dialogs for file & project selection and open output folder when finished.",
    )
    parser.add_argument(
        "--open",
        dest="open_finder",
        action="store_true",
        help="Open the output folder in Finder after processing.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)

    input_paths: list[Path] = list(args.inputs)
    used_picker = False

    if not input_paths:
        if platform.system() == "Darwin":
            print("Opening macOS Finder file picker...")
            input_paths = pick_files_macos()
            used_picker = True
            if not input_paths:
                print("No images selected. Cancelled.")
                return 0
            if args.project is None:
                args.project = prompt_project_macos()
        else:
            sys.stderr.write("Please pass one or more image files or folders as arguments.\n")
            return 1

    results = process_batch(
        input_paths,
        args.out,
        project=args.project,
        full_max=args.full_max,
        thumb_max=args.thumb_max,
        full_quality=args.full_quality,
        thumb_quality=args.thumb_quality,
        snake_case=not args.keep_names,
    )

    if not results:
        print("No supported images found.")
        return 1

    print(f"\nProcessed {len(results)} image(s) -> {args.out.resolve()}\n")
    total_orig = 0
    total_full = 0
    total_thumb = 0

    for r in results:
        total_orig += r.orig_bytes
        total_full += r.full_bytes
        total_thumb += r.thumb_bytes
        print(
            f"  {r.source.name} -> {r.filename}\n"
            f"    Original : {r.orig_size[0]}x{r.orig_size[1]} ({format_bytes(r.orig_bytes)})\n"
            f"    Full     : {r.full_size[0]}x{r.full_size[1]} ({format_bytes(r.full_bytes)})  -> {r.full_path}\n"
            f"    Thumb    : {r.thumb_size[0]}x{r.thumb_size[1]} ({format_bytes(r.thumb_bytes)})  -> {r.thumb_path}"
        )

    print(
        f"\nTotals: Originals {format_bytes(total_orig)} | "
        f"Full copies {format_bytes(total_full)} | "
        f"Thumbnails {format_bytes(total_thumb)}"
    )
    print("\n--- Ready-to-paste js/data.js frame entries ---")
    print(generate_data_snippet(results, args.project))
    print("-----------------------------------------------\n")

    if (args.open_finder or args.gui or used_picker) and platform.system() == "Darwin":
        subprocess.run(["open", str(args.out.resolve())], check=False)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
