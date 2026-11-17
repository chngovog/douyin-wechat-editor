"""Build and technically validate a continuous, source-bound article GIF.

Paths in the manifest stay inside the portable article task directory.
``validate(manifest_path, root, expected_source=None)`` returns errors, never a
visual approval. It does not inspect HTML or claim WeChat upload compatibility.
The registered source/hash/interval are traceability, not proof of copyright or
semantic accuracy; the original action and resulting GIF still need visual review.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

from PIL import Image
from integrity import inside, sha256


KIND = "source-video-gif"
SCHEMA_VERSION = 1
MAX_EDGE = 4096
MAX_BYTES = 3 * 1024 * 1024
MAX_SECONDS = 10.0


class GifError(ValueError):
    """The requested export or its technical evidence is invalid."""


def digest(path: Path) -> str:
    return sha256(path)


def resolve(root: Path, value: str | Path) -> Path:
    return inside(root, str(value))


def recorded_path(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def _run(command: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    name = command[0]
    executable = os.environ.get(name.upper()) or shutil.which(name)
    if not executable:
        raise GifError(f"{name} missing; set {name.upper()} or PATH")
    command[0] = executable
    try:
        result = subprocess.run(command, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GifError(f"media command unavailable or timed out: {exc}") from exc
    if result.returncode != 0 or result.stderr.strip():
        raise GifError(f"media command failed ({result.returncode}): {result.stderr.strip()[:2000]}")
    return result


def _number(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise GifError(f"{name} must be a finite number")
    return float(value)


def probe_video(path: Path) -> dict:
    result = _run(["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe",
                   "-select_streams", "v:0", "-show_streams", "-show_format",
                   "-of", "json", str(path)], timeout=30)
    try:
        data = json.loads(result.stdout)
        stream = data["streams"][0]
        raw_duration = stream.get("duration") or data.get("format", {}).get("duration")
        duration = float(raw_duration)
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError("missing positive video duration")
        width, height = int(stream["width"]), int(stream["height"])
        if width <= 0 or height <= 0:
            raise ValueError("invalid source video dimensions")
        return {"duration_seconds": duration, "video_stream_index": int(stream["index"]),
                "width": width, "height": height,
                "start_time_seconds": float(stream.get("start_time", 0)),
                "codec_name": stream.get("codec_name", "")}
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise GifError(f"cannot probe a finite source video: {exc}") from exc


def inspect_gif(path: Path) -> dict:
    """Read and decode every frame; n_frames alone does not prove animation."""
    size = path.stat().st_size
    if size > MAX_BYTES:
        raise GifError("GIF exceeds local 3 MiB budget (not a WeChat limit)")
    try:
        with Image.open(path) as picture:
            if picture.format != "GIF":
                raise GifError("output must actually be GIF, not a renamed static image")
            width, height = picture.size
            if max(width, height) > MAX_EDGE:
                raise GifError("GIF exceeds local 4096px edge budget")
            count = picture.n_frames
            if count < 2 or not picture.is_animated:
                raise GifError("GIF must contain real animation, not one static frame")
            loop = picture.info.get("loop")
            durations, frames, colors = [], set(), set()
            for index in range(count):
                picture.seek(index)
                if picture.size != (width, height):
                    raise GifError("GIF frame canvas changes unexpectedly")
                duration = picture.info.get("duration", 0)
                if type(duration) is not int or duration <= 0:
                    raise GifError("every GIF frame needs a positive duration")
                rgba = picture.convert("RGBA")
                rgba.load()
                frames.add(hashlib.sha256(rgba.tobytes()).hexdigest())
                frame_colors = rgba.getcolors(maxcolors=257)
                if frame_colors is None:
                    raise GifError("GIF does not retain one bounded global palette")
                colors.update(color for _, color in frame_colors)
                if len(colors) > 256:
                    raise GifError("GIF does not retain one bounded global palette")
                durations.append(duration)
            if len(frames) < 2:
                raise GifError("GIF repeats identical pixels; no real animation")
            total = sum(durations)
            return {"format": "GIF", "width": width, "height": height, "bytes": size,
                    "frame_count": count, "unique_frame_count": len(frames),
                    "used_color_count": len(colors),
                    "duration_ms": total, "frame_durations_ms": durations,
                    "fps": round(count * 1000 / total, 6), "loop": loop}
    except (OSError, EOFError, Image.DecompressionBombError) as exc:
        raise GifError(f"cannot decode every GIF frame: {exc}") from exc


def decode_gif(path: Path) -> dict:
    # Explicitly ignore the playback loop, so the complete first cycle terminates.
    result = _run(["ffmpeg", "-hide_banner", "-nostdin", "-v", "error", "-xerror",
                   "-err_detect", "explode", "-protocol_whitelist", "file,pipe",
                   "-ignore_loop", "1", "-i", str(path), "-map", "0:v:0",
                   "-an", "-f", "null", "-"], timeout=45)
    return {"method": "ffmpeg-full-first-cycle", "returncode": result.returncode,
            "stderr": result.stderr, "pillow_all_frames_loaded": True}


def _clip(start: object, end: object, reason: object) -> dict:
    start = _number(start, "clip.start_seconds")
    end = _number(end, "clip.end_seconds")
    duration = end - start
    if start < 0 or duration < 2 or duration > MAX_SECONDS:
        raise GifError("continuous clip must be 2-6 seconds, at most 10 seconds with a reason")
    reason = reason.strip() if isinstance(reason, str) else ""
    if duration > 6 and not reason:
        raise GifError("clip longer than 6 seconds requires extension_reason for the complete action")
    return {"start_seconds": start, "end_seconds": end,
            "duration_seconds": duration, "extension_reason": reason}


def _encoding(fps: object, width: object, loop: object, colors: object = 256,
              dither: object = "sierra2_4a", bayer_scale: object = 3) -> dict:
    if type(fps) is not int or not 6 <= fps <= 30:
        raise GifError("encoding.fps must be an integer from 6 to 30 (default 12)")
    if type(width) is not int or not 16 <= width <= MAX_EDGE:
        raise GifError("encoding.width must be 16-4096 (default 640, without upscaling)")
    if type(loop) is not int or not 0 <= loop <= 65535:
        raise GifError("encoding.loop must be 0 (infinite) or a finite GIF loop count")
    if type(colors) is not int or not 16 <= colors <= 256:
        raise GifError("encoding.max_colors must be 16-256 (default 256; try 128 for size)")
    if dither not in ("sierra2_4a", "bayer"):
        raise GifError("encoding.dither must be sierra2_4a or bayer")
    if dither == "bayer":
        if type(bayer_scale) is not int or not 0 <= bayer_scale <= 5:
            raise GifError("encoding.bayer_scale must be 0-5 (default 3)")
    else:
        bayer_scale = None
    return {"fps": fps, "width": width, "loop": loop,
            "max_colors": colors, "dither": dither, "bayer_scale": bayer_scale,
            "speed_relative_to_source": 1, "continuous_source_interval": True,
            "temporal_interpolation": "none", "frame_sampling": "ffmpeg-fps",
            "spatial_scaling": "lanczos-preserve-aspect-no-upscale",
            "palette": f"palettegen-full-{colors}+paletteuse-{dither}",
            "audio": "omitted-GIF-has-no-audio"}


def _filter(clip: dict, encoding: dict) -> str:
    duration = format(clip["duration_seconds"], ".9f")
    dither = f"dither={encoding['dither']}"
    if encoding["dither"] == "bayer":
        dither += f":bayer_scale={encoding['bayer_scale']}"
    return (f"[0:v:0]trim=duration={duration},setpts=PTS-STARTPTS,"
            f"fps={encoding['fps']},scale=w='min({encoding['width']},iw)':h='max(1,round(ow/dar))':flags=lanczos,setsar=1,"
            "split[frames][palette_source];"
            f"[palette_source]palettegen=max_colors={encoding['max_colors']}:stats_mode=full[palette];"
            f"[frames][palette]paletteuse={dither}[out]")


def _source_identity(video_id: object, page_url: object) -> tuple[str, str]:
    if not isinstance(video_id, str) or not video_id.strip():
        raise GifError("source.video_id is required")
    if not isinstance(page_url, str):
        raise GifError("source.page_url is required")
    parsed = urlsplit(page_url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
        raise GifError("source.page_url must be a public HTTP(S) page URL without credentials")
    return video_id.strip(), page_url


def _validate_data(data: dict, root: Path, expected_source: dict | None) -> list[str]:
    errors = []
    if data.get("schema_version") != SCHEMA_VERSION or data.get("kind") != KIND:
        errors.append("manifest must have schema_version=1 and kind=source-video-gif")
    source, clip, encoding, actual = (data.get(key) for key in ("source", "clip", "encoding", "actual"))
    if not all(isinstance(value, dict) for value in (source, clip, encoding, actual)):
        return errors + ["manifest source/clip/encoding/actual must be objects"]
    try:
        _source_identity(source.get("video_id"), source.get("page_url"))
        wanted_clip = _clip(clip.get("start_seconds"), clip.get("end_seconds"), clip.get("extension_reason"))
        if clip != wanted_clip:
            errors.append("clip duration/interval metadata is stale or unsupported")
        wanted_encoding = _encoding(encoding.get("fps"), encoding.get("width"), encoding.get("loop"),
                                    encoding.get("max_colors"), encoding.get("dither"), encoding.get("bayer_scale"))
        if encoding != wanted_encoding:
            errors.append("unsupported encoding: retain continuous source timing, no interpolation or speed change")
    except (GifError, ValueError) as exc:
        return errors + [str(exc)]
    generation = data.get("generation", {})
    argv = generation.get("argv") if isinstance(generation, dict) else None
    if not isinstance(argv, list) or not all(isinstance(value, str) for value in argv):
        errors.append("missing actual ffmpeg generation command")
    else:
        expected_filter = _filter(wanted_clip, wanted_encoding)
        expected_options = {"-ss": format(wanted_clip["start_seconds"], ".9f"),
                            "-t": format(wanted_clip["duration_seconds"], ".9f"),
                            "-loop": str(wanted_encoding["loop"]), "-filter_complex": expected_filter}
        if generation.get("tool") != "ffmpeg" or generation.get("filter_complex") != expected_filter:
            errors.append("generation filter does not match the recorded encoding/interval")
        for option, value in expected_options.items():
            if argv.count(option) != 1 or argv.index(option) + 1 >= len(argv) or argv[argv.index(option) + 1] != value:
                errors.append(f"generation {option} differs from recorded encoding/interval")
    source_path, output_name = source.get("path"), data.get("output")
    if not isinstance(source_path, str) or not source_path.strip() or not isinstance(output_name, str) or not output_name.strip():
        return errors + ["source.path and output must be nonempty paths relative to article root or absolute"]
    original, output = resolve(root, source_path), resolve(root, output_name)
    if original == output:
        return errors + ["GIF output cannot replace the source video"]
    if expected_source is not None:
        if not isinstance(expected_source, dict):
            errors.append("expected_source must be an object")
        else:
            for key in ("path", "sha256"):
                if not isinstance(expected_source.get(key), str) or not expected_source[key].strip():
                    errors.append(f"article source {key} is required for GIF source binding")
            page_url, url = expected_source.get("page_url"), expected_source.get("url")
            if page_url and url and page_url != url:
                errors.append("article source page_url and url conflict")
            article_url = page_url or url
            if not isinstance(article_url, str) or not article_url.strip():
                errors.append("article source page_url or url is required for GIF source binding")
            elif article_url != source.get("page_url"):
                errors.append("source page_url does not match article source")
            path = expected_source.get("path")
            if path and resolve(root, str(path)) != original:
                errors.append("source path does not match article source")
            for key in ("sha256", "video_id"):
                if expected_source.get(key) and expected_source[key] != source.get(key):
                    errors.append(f"source {key} does not match article source")
    if not original.is_file():
        errors.append("source video is missing")
    else:
        if source.get("sha256") != digest(original):
            errors.append("source video SHA256 is missing or changed")
        try:
            probe = probe_video(original)
            for key in ("duration_seconds", "video_stream_index", "width", "height", "start_time_seconds", "codec_name"):
                if source.get(key) != probe[key]:
                    errors.append(f"source {key} metadata is stale")
            if wanted_clip["end_seconds"] > probe["duration_seconds"] + 0.01:
                errors.append("clip interval extends beyond the actual source video")
        except GifError as exc:
            errors.append(str(exc))
    if not output.is_file():
        return errors + ["GIF output is missing"]
    if data.get("output_sha256") != digest(output):
        errors.append("GIF output SHA256 is missing or changed")
    try:
        observed = inspect_gif(output)
        if observed != actual:
            errors.append("actual GIF metadata differs from the fully decoded file")
        if observed["loop"] != encoding["loop"]:
            errors.append("actual GIF loop differs from encoding.loop")
        if observed["width"] > encoding["width"]:
            errors.append("actual GIF width exceeds the requested export width")
        if observed["used_color_count"] > encoding["max_colors"]:
            errors.append("actual GIF uses more colors than the recorded palette limit")
        tolerance = max(0.12, 2 / encoding["fps"])
        if abs(observed["duration_ms"] / 1000 - wanted_clip["duration_seconds"]) > tolerance:
            errors.append("actual GIF duration does not match the source interval at normal speed")
        if abs(observed["fps"] - encoding["fps"]) > max(0.5, 0.05 * encoding["fps"]):
            errors.append("actual GIF fps differs from requested source frame sampling")
        if abs(observed["frame_count"] - wanted_clip["duration_seconds"] * encoding["fps"]) > 2:
            errors.append("actual GIF frame count does not match the source interval")
        decode_gif(output)  # Re-run; a stored successful command is not verification.
        decode = data.get("decode", {})
        if (not isinstance(decode, dict) or decode.get("method") != "ffmpeg-full-first-cycle"
                or decode.get("returncode") != 0 or str(decode.get("stderr", "")).strip()
                or decode.get("pillow_all_frames_loaded") is not True):
            errors.append("missing complete decode record; rerun technical generation/validation")
    except (GifError, OSError, ValueError) as exc:
        errors.append(str(exc))
    return errors


def validate(manifest_path: Path, root: Path, expected_source: dict | None = None) -> list[str]:
    """Check source binding, interval, file hashes and actual media; no UI/network."""
    try:
        root = Path(root).resolve()
        path = resolve(root, manifest_path)
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            return ["GIF manifest must be a JSON object"]
        return _validate_data(data, root, expected_source)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        return [f"invalid GIF manifest or media: {exc}"]


def create_gif(root: Path, source_video: Path | str, output: Path | str,
               manifest_path: Path | str, *, video_id: str, source_url: str,
               start_seconds: float, end_seconds: float, fps: int = 12,
               width: int = 640, loop: int = 0, extension_reason: str = "",
               colors: int = 256, dither: str = "sierra2_4a", bayer_scale: int = 3) -> dict:
    """Export without overwriting files; technical success does not approve visuals."""
    root = Path(root).resolve()
    original, destination, manifest = (resolve(root, value) for value in (source_video, output, manifest_path))
    if not original.is_file():
        raise GifError("source video is missing")
    if destination.suffix.lower() != ".gif" or manifest.suffix.lower() != ".json":
        raise GifError("output must end in .gif and manifest in .json")
    if not destination.is_relative_to(root) or not manifest.is_relative_to(root):
        raise GifError("new GIF and manifest must stay inside the specified article root")
    if len({original, destination, manifest}) != 3 or destination.exists() or manifest.exists():
        raise GifError("refusing to overwrite an existing output/manifest or the source")
    clip = _clip(start_seconds, end_seconds, extension_reason)
    encoding = _encoding(fps, width, loop, colors, dither, bayer_scale)
    video_id, source_url = _source_identity(video_id, source_url)
    source = {"path": recorded_path(root, original), "sha256": digest(original),
              "video_id": video_id, "page_url": source_url, **probe_video(original)}
    if clip["end_seconds"] > source["duration_seconds"] + 0.01:
        raise GifError("clip interval extends beyond the actual source video")
    destination.parent.mkdir(parents=True, exist_ok=True)
    manifest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".gif-export-", dir=destination.parent) as scratch:
        temporary = Path(scratch) / "action.gif"
        command = ["ffmpeg", "-hide_banner", "-nostdin", "-v", "error", "-xerror", "-n",
                   "-err_detect", "explode", "-protocol_whitelist", "file,pipe",
                   "-ss", format(clip["start_seconds"], ".9f"),
                   "-t", format(clip["duration_seconds"], ".9f"), "-i", str(original),
                   "-filter_complex", _filter(clip, encoding), "-map", "[out]", "-an",
                   "-loop", str(loop), "-fps_mode", "passthrough", str(temporary)]
        _run(command)
        actual = inspect_gif(temporary)
        data = {"schema_version": SCHEMA_VERSION, "kind": KIND,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "source": source, "clip": clip, "encoding": encoding,
                "output": recorded_path(root, temporary), "output_sha256": digest(temporary),
                "actual": actual, "decode": decode_gif(temporary),
                "generation": {"tool": "ffmpeg", "argv": command, "filter_complex": _filter(clip, encoding)},
                "review": {"visual_status": "pending", "wechat_status": "not-tested"}}
        errors = _validate_data(data, root, None)
        if errors:
            raise GifError("; ".join(errors))
        data["output"] = recorded_path(root, destination)
        # The executed argv intentionally retains the temporary export destination.
        # Exclusive creation also protects against another executor winning a race.
        with destination.open("xb") as target:
            target.write(temporary.read_bytes())
        with manifest.open("x", encoding="utf-8") as target:
            json.dump(data, target, ensure_ascii=False, indent=2)
            target.write("\n")
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create", help="export a real continuous clip; never marks visual review passed")
    create.add_argument("--root", type=Path, required=True)
    create.add_argument("--video", type=Path, required=True)
    create.add_argument("--video-id", required=True)
    create.add_argument("--source-url", required=True)
    create.add_argument("--start", type=float, required=True)
    create.add_argument("--end", type=float, required=True)
    create.add_argument("--output", type=Path, required=True)
    create.add_argument("--manifest", type=Path, required=True)
    create.add_argument("--fps", type=int, default=12)
    create.add_argument("--width", type=int, default=640)
    create.add_argument("--loop", type=int, default=0, help="0 loops forever; GIF has no audio")
    create.add_argument("--colors", type=int, default=256, help="palette color limit; try 128 for a smaller GIF")
    create.add_argument("--dither", choices=("sierra2_4a", "bayer"), default="sierra2_4a")
    create.add_argument("--bayer-scale", type=int, default=3, help="0-5; applied only with --dither bayer")
    create.add_argument("--duration-reason", default="", help="required when the complete action needs >6 to 10 seconds")
    check = commands.add_parser("validate", help="repeat technical media checks only")
    check.add_argument("--root", type=Path, required=True)
    check.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "create":
            data = create_gif(args.root, args.video, args.output, args.manifest,
                              video_id=args.video_id, source_url=args.source_url,
                              start_seconds=args.start, end_seconds=args.end,
                              fps=args.fps, width=args.width, loop=args.loop,
                              extension_reason=args.duration_reason, colors=args.colors,
                              dither=args.dither, bayer_scale=args.bayer_scale)
            print(json.dumps({"manifest": str(resolve(args.root.resolve(), args.manifest)),
                              "output": data["output"], "actual": data["actual"],
                              "visual_review": "pending", "wechat": "not-tested"}, ensure_ascii=False))
        else:
            errors = validate(args.manifest, args.root)
            if errors:
                raise GifError("; ".join(errors))
            print("[PASS] GIF technical source/interval/hash/decode checks only; visual and WeChat review remain separate")
    except (GifError, OSError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
