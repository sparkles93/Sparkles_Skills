"""Bounded, local FFmpeg analysis and content-addressed Whisper transcription."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile
import time

from .common import (AUDIO, VIDEO, ENV, StudioError, executable, ff, input_args,
                     local_file, lock, read, require, run, sha, write)

ANALYSIS_VERSION = 1


def probe(path, counts=False):
    args = ["-count_frames"] if counts else []
    result, _ = run([executable("ffprobe"), "-v", "error", *args,
                     "-show_streams", "-show_format", "-of", "json", *input_args(path)])
    return json.loads(result.stdout)


def streams(info):
    video = next((s for s in info["streams"] if s["codec_type"] == "video" and
                  not s.get("disposition", {}).get("attached_pic")), None)
    audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    return video, audio


def duration(info, stream=None):
    for raw in ((stream or {}).get("duration"), info.get("format", {}).get("duration")):
        try:
            value = float(raw)
        except (TypeError, ValueError):
            continue
        if 0 < value < float("inf"):
            return value
    raise StudioError("Media has no measurable duration. Transcode to a local MP4 or WAV.")


def rotation(video):
    return next((int(x["rotation"]) for x in video.get("side_data_list", []) if "rotation" in x), 0)


def loudness(path, stream=None, target_lra=11):
    mapping = ["-map", f"0:{stream}"] if stream is not None else ["-map", "0:a:0"]
    proc, _ = ff("-v", "info", *input_args(path), *mapping, "-vn", "-af",
                 f"loudnorm=I=-15:TP=-2:LRA={target_lra}:print_format=json", "-f", "null", "-")
    match = re.search(r'\{\s*"input_i".*?\}', proc.stderr, re.DOTALL)
    require(match, "FFmpeg did not produce loudness measurements.")
    return json.loads(match.group())


def clip_candidates(ends, hashes, length):
    boundaries = sorted({0, round(length, 3), *[t for t in ends if .2 <= t <= length - .2]})
    return [{"in": a, "out": b, "motion": round(sum(change for t, change in hashes if a <= t < b) /
             max(1, sum(a <= t < b for t, _ in hashes)), 2)}
            for a, b in zip(boundaries, boundaries[1:]) if b - a >= .2][:500]


def analyse(workspace, path, model=None, proxy=False, language="auto", cpu=False):
    path = local_file(path, VIDEO | AUDIO)
    key = sha(path)
    started = time.monotonic()
    version, _ = run([executable("ffmpeg"), "-version"], timeout=5)
    version = version.stdout.splitlines()[0]
    cache = workspace / "cache" / key
    with lock(cache / ".lock", wait=True):
        report_path = cache / "analysis.json"
        value = read(report_path) if report_path.exists() else {}
        hit = value.get("version") == ANALYSIS_VERSION and value.get("ffmpeg") == version
        if not hit:
            value = scan(path, key, cache, version)
            require(sha(path) == key, "Source changed during analysis. Retry with a stable file.")
            write(report_path, value)
        transcript = transcribe(cache, path, model, value, language, cpu) if model else None
        if proxy:
            target = cache / "proxy.mp4"
            require(value["video"], "A proxy requires a video stream.")
            if not target.is_file() or not hit:
                v = value["video"]["index"]
                a = value["audio"]
                with tempfile.TemporaryDirectory(dir=cache) as staging:
                    temp = Path(staging) / "proxy.mp4"
                    ff("-v", "error", *input_args(path), "-map", f"0:{v}",
                       *["-map", f"0:{a['index']}"] if a else [],
                       "-vf", "scale=w='min(iw,640)':h=-2", "-c:v", "libx264", "-preset", "fast",
                       "-crf", "24", "-c:a", "aac", "-map_metadata", "-1", "-map_chapters", "-1", temp)
                    temp.replace(target)
    result = {"analysis": value, "cache_hit": hit, "elapsed_seconds": round(time.monotonic() - started, 3),
              "manifest": str(report_path), "transcript": transcript}
    if proxy:
        result["proxy"] = str(target)
    return result


def scan(path, key, cache, ffmpeg_version):
    started = time.monotonic()
    info = probe(path)
    video, audio = streams(info)
    require(video or audio, "Source has no supported video or audio stream.")
    length = duration(info, video or audio)
    findings, scenes, black, freezing, frames, motion = [], [], [], [], [], []
    repeat = defaultdict(list)
    if video:
        if video["width"] < 720 and video["height"] < 720:
            findings.append("Low-resolution source")
        proc, _ = ff("-v", "info", "-xerror", *input_args(path), "-map", f"0:{video['index']}",
                     "-an", "-vf", "scale=320:-2,scdet=t=12,blackdetect=d=0.35,freezedetect=n=-52dB:d=1.5",
                     "-f", "null", "-")
        scenes = [round(float(t), 3) for t in re.findall(r"lavfi\.scd\.time: ([0-9.]+)", proc.stderr)][:500]
        black = re.findall(r"black_start:([0-9.]+) black_end:([0-9.]+)", proc.stderr)[:200]
        freezing = re.findall(r"freeze_start: ([0-9.]+)", proc.stderr)[:200]
        with tempfile.TemporaryFile() as samples:
            ff("-v", "error", *input_args(path), "-map", f"0:{video['index']}", "-an",
               "-vf", "fps=2,scale=16:16,format=gray", "-f", "rawvideo", "-", binary=True, output=samples)
            samples.seek(0)
            previous = None
            for index, sample in enumerate(iter(lambda: samples.read(256), b"")):
                if previous:
                    delta = sum(abs(a - b) for a, b in zip(previous, sample)) / len(sample)
                    motion.append((index / 2, delta))
                fingerprint = hashlib.sha256(bytes(pixel // 8 for pixel in sample)).hexdigest()
                if len(repeat[fingerprint]) < 12:
                    repeat[fingerprint].append(index / 2)
                previous = sample
        for index, ratio in enumerate((.08, .25, .5, .75, .92)):
            second = max(0, min(length - .05, length * ratio))
            target = cache / f"frame-{index + 1}.jpg"
            ff("-v", "error", "-ss", str(second), *input_args(path), "-map", f"0:{video['index']}",
               "-frames:v", "1", "-vf", "scale=w='min(iw,640)':h=-2", target)
            if target.exists():
                frames.append({"time": round(second, 3), "file": target.name})
    silence, audio_loudness = [], None
    if audio:
        proc, _ = ff("-v", "info", "-xerror", *input_args(path), "-map", f"0:{audio['index']}",
                     "-vn", "-af", "silencedetect=n=-35dB:d=0.45", "-f", "null", "-")
        starts = re.findall(r"silence_start: (-?[0-9.]+)", proc.stderr)
        stops = re.findall(r"silence_end: ([0-9.]+)", proc.stderr)
        silence = [[max(0, float(a)), float(b)] for a, b in zip(starts, stops + [str(length)])][:500]
        audio_loudness = loudness(path, audio["index"])
    repeats = [times for times in repeat.values() if len(times) > 1 and times[-1] - times[0] >= 1.5][:50]
    video_fields = ("index", "width", "height", "codec_name", "avg_frame_rate", "color_space",
                    "color_primaries", "color_transfer", "color_range")
    audio_fields = ("index", "codec_name", "channels", "sample_rate")
    metadata = set(info.get("format", {}).get("tags", {}))
    for stream in info["streams"]:
        metadata.update(stream.get("tags", {}))
    return {
        "version": ANALYSIS_VERSION, "ffmpeg": ffmpeg_version, "sha256": key,
        "duration": length,
        "video": ({**{k: video.get(k) for k in video_fields}, "rotation": rotation(video)} if video else None),
        "audio": ({k: audio.get(k) for k in audio_fields} if audio else None),
        "scene_changes": scenes, "silence_candidates": silence, "loudness": audio_loudness,
        "black_intervals": [[float(a), float(b)] for a, b in black], "freeze_starts": list(map(float, freezing)),
        "candidate_clips": clip_candidates(scenes, motion, length), "frames": frames,
        "similar_frame_candidates": repeats,
        "motion_samples_per_second": 2 if video else 0,
        "quality_notes": findings,
        "privacy": {"metadata_keys": sorted(metadata), "visual_and_spoken_review": "required"},
        "analysis_seconds": round(time.monotonic() - started, 3),
    }


def transcribe(cache, path, model, analysis, language, cpu):
    require(analysis["audio"], "Transcription requires an audio stream.")
    require(re.fullmatch(r"auto|[a-z]{2,3}", language), "Use auto or a Whisper language code.")
    model = local_file(model, {".bin"})
    binary = Path(executable("whisper-cli"))
    mode = "cpu" if cpu else "auto"
    from .common import digest
    signature = digest([sha(model), sha(binary.resolve()), language, mode, "words-v1"])
    target = cache / f"transcript-{signature}.json"
    if target.exists():
        return {"manifest": str(target), "cache_hit": True, "elapsed_seconds": 0}
    with tempfile.TemporaryDirectory(dir=cache) as staging:
        wav = Path(staging) / "input.wav"
        prefix = Path(staging) / "words"
        ff("-v", "error", *input_args(path), "-map", f"0:{analysis['audio']['index']}",
           "-vn", "-ac", "1", "-ar", "16000", "-map_metadata", "-1", wav)
        proc, elapsed = run([binary, "-m", model, "-f", wav, "-l", language, "-ml", "1",
                             "-sow", "-ojf", "-of", prefix, *(["-ng"] if cpu else [])])
        raw = read(prefix.with_suffix(".json"))
    segments = []
    for item in raw.get("transcription", []):
        offsets = item.get("offsets", {})
        text = item["text"].strip()
        if not text or text.startswith("[_"):
            continue
        probabilities = [token["p"] for token in item.get("tokens", [])
                         if "p" in token and token.get("text", "").strip()
                         and not token["text"].startswith("[_")]
        score = round(sum(probabilities) / len(probabilities), 3) if probabilities else None
        begin, end = offsets.get("from", 0) / 1000, offsets.get("to", 0) / 1000
        segments.append({"in": begin, "out": end, "text": text, "confidence": score,
                         "review": score is None or score < .7 or end <= begin})
    write(target, {"engine": "whisper.cpp", "source_sha256": analysis["sha256"], "mode": mode,
                   "model_sha256": sha(model), "language": raw.get("result", {}).get("language", language),
                   "timing": "estimated word fragments", "seconds": elapsed,
                   "metal_reported": "ggml_metal" in proc.stderr, "words": segments})
    return {"manifest": str(target), "cache_hit": False, "elapsed_seconds": elapsed}
