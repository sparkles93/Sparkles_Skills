"""Checks against the actual output file and independent creative evidence."""
from fractions import Fraction
from pathlib import Path
import re

from .common import StudioError, ff, finite, input_args, read, require, sha
from .media import duration, loudness, probe, streams
from .plan import SCORE, shape, string

CONTAINER_TAGS = {"major_brand", "minor_version", "compatible_brands", "encoder"}
STREAM_TAGS = {"language", "handler_name", "vendor_id", "encoder"}
TECHNICAL_HANDLERS = {"VideoHandler", "SoundHandler", "DataHandler"}


def technical(path, width, height, fps, length, audible, timeline, strict_loudness=True):
    errors, warnings = [], []
    info = probe(path, counts=True)
    video, audio = streams(info)
    if not video or not audio:
        errors.append("Expected one video stream and one audio stream.")
    if len(info["streams"]) != 2:
        errors.append("Unexpected additional media, subtitle or data streams.")
    file_length = duration(info)
    frame_count = None
    tolerance = max(.05, 1 / float(fps) + .024)
    if abs(file_length - length) > tolerance:
        errors.append(f"Container duration {file_length:.4f} differs from the timeline {length:.4f}.")
    if video:
        frame_count = int(video.get("nb_read_frames", 0))
        if (video["width"], video["height"], video["codec_name"], video.get("pix_fmt")) != (width, height, "h264", "yuv420p"):
            errors.append("Video resolution, codec or pixel format differs from the export preset.")
        if frame_count != round(length * fps):
            errors.append(f"Decoded video frame count {frame_count} differs from expected {round(length * fps)}.")
        if Fraction(video.get("r_frame_rate", "0/1")) != fps:
            errors.append("Video frame rate differs from the export preset.")
    measurements = None
    if audio:
        if audio["codec_name"] != "aac" or int(audio["sample_rate"]) != 48000:
            errors.append("Expected 48 kHz AAC audio.")
        if video and (abs(float(video.get("start_time", 0)) - float(audio.get("start_time", 0))) > tolerance
                      or abs(duration(info, video) - duration(info, audio)) > tolerance):
            errors.append("Audio and video stream timestamps or durations disagree.")
        measurements = loudness(path)
        peak = float(measurements["input_tp"])
        integrated = float(measurements["input_i"])
        if peak > -1.0:
            errors.append(f"True peak {peak:.1f} dBTP exceeds -1.0 dBTP.")
        if audible and not -16.1 <= integrated <= -13.9:
            message = f"Integrated loudness {integrated:.1f} LUFS is outside the -16 to -14 range."
            (errors if strict_loudness else warnings).append(message)
        if not audible and integrated != float("-inf"):
            errors.append("Unexpected audible content in the silent export.")
    metadata = set(info["format"].get("tags", {})) - CONTAINER_TAGS
    for stream in info["streams"]:
        tags = stream.get("tags", {})
        metadata.update(set(tags) - STREAM_TAGS)
        if tags.get("handler_name") and tags["handler_name"] not in TECHNICAL_HANDLERS:
            metadata.add("nonstandard handler name")
    if metadata or info.get("chapters"):
        errors.append(f"Unexpected metadata keys: {', '.join(sorted(metadata)) or 'chapters'}.")
    decode, _ = ff("-v", "info", "-xerror", *input_args(path), "-map", "0:v:0", "-map", "0:a:0",
                   "-vf", "scale=320:-2,blackdetect=d=0.25:pix_th=0.08,freezedetect=n=-58dB:d=1.5,vfrdet",
                   "-f", "null", "-", allow_failure=True)
    if decode.returncode:
        errors.append("Full decode failed.")
    black = re.findall(r"black_start:([0-9.]+) black_end:([0-9.]+)", decode.stderr)
    freeze = re.findall(r"freeze_start: ([0-9.]+)", decode.stderr)
    vfr = next(iter(re.findall(r"VFR:([0-9.]+)", decode.stderr)), None)
    if vfr is None or float(vfr) > .01:
        errors.append("Video has irregular or unmeasurable frame timing.")
    if black and not timeline.get("allow_black"):
        errors.append(f"Unexpected black intervals: {black}.")
    if freeze and not timeline.get("allow_freeze"):
        errors.append(f"Unexpected freeze starts: {freeze}.")
    if black and timeline.get("allow_black"):
        warnings.append(f"Authored black intervals require playback confirmation: {black}.")
    if freeze and timeline.get("allow_freeze"):
        warnings.append(f"Authored stillness requires playback confirmation: {freeze}.")
    return {"status": "failed" if errors else "passed", "errors": errors, "warnings": warnings,
            "sha256": sha(path), "bytes": path.stat().st_size, "duration": file_length,
            "dimensions": [width, height], "fps": str(fps), "video_frames": frame_count,
            "audio_measured": measurements, "frame_timing_vfr_fraction": vfr,
            "detected_black_intervals": black, "detected_freeze_starts": freeze,
            "perceptual_sync_and_caption_accuracy": "requires playback review"}


def reviewer_packet(project, draft, author):
    return {"project": project, "draft_sha256": draft["technical"]["sha256"],
            "production_sha256": draft["production_sha256"], "author": author,
            "reviewer": "", "watched_full_video": False, "heard_full_audio": False,
            "captions_checked": False, "privacy_checked": False, "claims_checked": False,
            "material_defects": [], "scores": {name: 0 for name in SCORE}, "notes": ""}


def verify_review(review, request, audible, has_captions):
    shape(review, request, [], "review evidence")
    for key in ("project", "draft_sha256", "production_sha256", "author"):
        require(review[key] == request[key], f"Review is stale or for a different project ({key}).")
    name = string(review["reviewer"], "reviewer", 100)
    require(name.strip().casefold() != request["author"].strip().casefold(),
            "Creative review must come from a separate reviewer or a fresh review context.")
    for field in ("watched_full_video", "heard_full_audio", "captions_checked", "privacy_checked", "claims_checked"):
        require(type(review[field]) is bool, f"{field} must be boolean.")
    for field in ("watched_full_video", "privacy_checked", "claims_checked"):
        require(review[field], f"Independent review is missing {field}.")
    require(not audible or review["heard_full_audio"], "Independent audio review is required.")
    require(not has_captions or review["captions_checked"], "Independent caption accuracy review is required.")
    require(isinstance(review["material_defects"], list) and not review["material_defects"],
            "Independent review reports material defects.")
    string(review["notes"], "review notes", 3000)
    shape(review["scores"], SCORE, [], "rubric")
    for name, maximum in SCORE.items():
        finite(review["scores"][name], name, 0, maximum)
    total = sum(review["scores"].values())
    require(total >= 85, f"Creative score {total}/100 is below 85.")
    return {**review, "total": total}
