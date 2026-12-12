from __future__ import annotations

import json
import subprocess
from fractions import Fraction
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from app.utils.errors import ValidationError

Image.MAX_IMAGE_PIXELS = 50_000_000


class MediaInspectionService:
    image_formats = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}

    def inspect_image(self, path: Path, expected_extension: str) -> dict:
        try:
            with Image.open(path) as probe:
                image_format = probe.format
                probe.verify()
            with Image.open(path) as image:
                image = ImageOps.exif_transpose(image)
                width, height = image.size
                if width < 1 or height < 1:
                    raise ValidationError("The image dimensions are invalid.")
                metadata = {
                    "format": image_format,
                    "width": width,
                    "height": height,
                    "mode": image.mode,
                    "animated": bool(getattr(image, "is_animated", False)),
                }
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
            raise ValidationError("The uploaded file is not a valid or safe image.", code="INVALID_IMAGE_CONTENT") from exc
        expected = ".jpg" if expected_extension == ".jpeg" else expected_extension
        if self.image_formats.get(image_format) != expected:
            raise ValidationError("The image content does not match its filename extension.", code="MEDIA_SIGNATURE_MISMATCH")
        return metadata

    def generate_image_thumbnail(self, source: Path, destination: Path) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            with Image.open(source) as image:
                image = ImageOps.exif_transpose(image)
                image.thumbnail((480, 480))
                if image.mode not in {"RGB", "L"}:
                    image = image.convert("RGB")
                image.save(destination, format="JPEG", quality=85, optimize=True)
        except OSError as exc:
            raise ValidationError("The image thumbnail could not be generated.", code="THUMBNAIL_FAILED") from exc

    def inspect_video(self, path: Path, expected_extension: str) -> dict:
        command = [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=index,codec_type,codec_name,width,height,duration,r_frame_rate,avg_frame_rate:format=duration,format_name,size",
            "-of",
            "json",
            str(path),
        ]
        result = self._run(command, timeout=60, error_code="INVALID_VIDEO_CONTENT")
        try:
            payload = json.loads(result.stdout)
            streams = payload.get("streams") or []
            video = next(stream for stream in streams if stream.get("codec_type") == "video")
            format_name = (payload.get("format") or {}).get("format_name", "")
            if expected_extension in {".mp4", ".mov"} and not any(value in format_name for value in ("mov", "mp4")):
                raise ValidationError("The video container does not match its extension.", code="MEDIA_SIGNATURE_MISMATCH")
            if expected_extension == ".webm" and not any(value in format_name for value in ("webm", "matroska")):
                raise ValidationError("The video container does not match its extension.", code="MEDIA_SIGNATURE_MISMATCH")
            duration_value = (payload.get("format") or {}).get("duration") or video.get("duration")
            duration_ms = round(float(duration_value) * 1000) if duration_value else None
            frame_rate = self._frame_rate(video.get("avg_frame_rate") or video.get("r_frame_rate"))
            return {
                "format_name": format_name,
                "codec_name": video.get("codec_name"),
                "width": int(video.get("width") or 0) or None,
                "height": int(video.get("height") or 0) or None,
                "duration_ms": duration_ms,
                "frame_rate": frame_rate,
                "audio_codec": next((stream.get("codec_name") for stream in streams if stream.get("codec_type") == "audio"), None),
            }
        except (ValueError, TypeError, KeyError, StopIteration, json.JSONDecodeError) as exc:
            raise ValidationError("FFprobe could not identify a valid video stream.", code="INVALID_VIDEO_CONTENT") from exc

    def generate_video_thumbnail(self, source: Path, destination: Path, duration_ms: int | None) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        seek = min(1.0, max(0.0, (duration_ms or 0) / 1000 / 2))
        self._run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-ss",
                str(seek),
                "-i",
                str(source),
                "-frames:v",
                "1",
                "-vf",
                "scale=480:-2:force_original_aspect_ratio=decrease",
                "-q:v",
                "3",
                "-y",
                str(destination),
            ],
            timeout=120,
            error_code="THUMBNAIL_FAILED",
        )
        if not destination.is_file() or destination.stat().st_size == 0:
            raise ValidationError("FFmpeg did not generate a thumbnail.", code="THUMBNAIL_FAILED")

    @staticmethod
    def _frame_rate(value: str | None) -> float | None:
        if not value or value == "0/0":
            return None
        try:
            rate = float(Fraction(value))
            return round(rate, 3) if rate > 0 else None
        except (ValueError, ZeroDivisionError):
            return None

    @staticmethod
    def _run(command: list[str], *, timeout: int, error_code: str):
        try:
            return subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=True, shell=False)
        except FileNotFoundError as exc:
            raise ValidationError("FFmpeg and FFprobe must be installed and available on PATH.", code="FFMPEG_UNAVAILABLE", status_code=503) from exc
        except subprocess.TimeoutExpired as exc:
            raise ValidationError("Media inspection timed out.", code="MEDIA_INSPECTION_TIMEOUT", status_code=422) from exc
        except subprocess.CalledProcessError as exc:
            raise ValidationError("The media content could not be decoded safely.", code=error_code) from exc
