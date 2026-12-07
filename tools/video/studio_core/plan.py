"""Project intake, frame-aligned timeline validation and captions."""
from fractions import Fraction
from pathlib import Path
import re
import shutil

from .common import AUDIO, IMAGE, ROOT, VIDEO, StudioError, finite, local_file, read, require, sha, slug, write
from .media import duration, probe, streams

PRESETS = {
    "instagram": (1080, 1920, 30, 30, 16, 10, 36),
    "tiktok": (1080, 1920, 30, 24, 29, 12, 36),
    "shorts": (1080, 1920, 30, 24, 19, 10, 36),
    "linkedin": (1080, 1350, 30, 10, 11, 11, 12),
    "landscape": (1920, 1080, 30, 24, 11, 11, 11),
    "square": (1080, 1080, 30, 24, 11, 11, 11),
    "portrait": (1080, 1350, 30, 24, 11, 11, 12),
}
TEMPLATES = ("product-reveal", "app-demo", "enterprise-explainer", "social-reel")
LAYOUTS = ("title", "device", "footage", "diagram", "end")
SCORE = {"storytelling": 15, "editing": 20, "visual": 20, "audio": 10,
         "brand": 15, "accuracy": 10, "marketing": 10}


def shape(value, required, optional, label):
    require(isinstance(value, dict), f"{label} must be a JSON object.")
    missing = set(required) - value.keys()
    extra = value.keys() - set(required) - set(optional)
    require(not missing and not extra, f"{label} missing {sorted(missing)}, unexpected {sorted(extra)}.")


def string(value, label, limit=300, empty=False):
    require(isinstance(value, str) and (empty or value.strip()) and len(value) <= limit
            and all(ord(c) >= 32 or c in "\r\n\t" for c in value),
            f"{label} must be text of at most {limit} characters.")
    return value


def array(value, label, limit):
    require(isinstance(value, list) and len(value) <= limit, f"{label} requires a list of up to {limit} entries.")
    return value


def fps_value(raw):
    try:
        require(type(raw) in {str, int} and len(str(raw)) < 16, "Frame rate requires an integer or rational.")
        value = Fraction(raw)
    except (ValueError, ZeroDivisionError) as exc:
        raise StudioError("Use a frame rate such as 30 or 30000/1001.") from exc
    require(10 <= value <= 60, "Frame rate must be between 10 and 60.")
    return value


def settings(platform, raw_fps=None, source_fps=None):
    require(platform in PRESETS, f"Unknown platform {platform}.")
    w, h, default_fps, minimum_fps, right, left, bottom = PRESETS[platform]
    if raw_fps == "source":
        try:
            value = fps_value(source_fps) if source_fps else Fraction(default_fps)
        except StudioError:
            value = Fraction(default_fps)
        value = max(value, Fraction(minimum_fps))
    else:
        value = fps_value(raw_fps or default_fps)
    require(value >= minimum_fps, f"{platform} requires at least {minimum_fps} fps in Studio.")
    safe_zone = {"instagram": "reels", "tiktok": "tiktok", "shorts": "shorts"}.get(platform, "standard")
    return {"platform": platform, "width": w, "height": h, "fps": str(value), "safe_zone": safe_zone,
            "safe_left": left, "safe_right": right, "safe_bottom": bottom,
            "safe_top": 16 if safe_zone != "standard" else 11, "media_bottom": 23 if safe_zone != "standard" else bottom}


def brand_profile(workspace, name):
    slug(name, "brand")
    if name == "example":
        path = ROOT / "examples/video/example-brand.json"
    else:
        brand_dir = (workspace / "brands").resolve()
        path = (brand_dir / f"{name}.json").resolve()
        require(path.is_relative_to(brand_dir) and path.is_file(),
                f"Private brand {name} is missing. Create its JSON under workspace/brands.")
    value = read(path)
    shape(value, ["name", "background", "surface", "ink", "accent"], ["logo", "device_color", "logo_only", "logo_plate"], "brand profile")
    string(value["name"], "brand name", 80)
    require(type(value.get("logo_only", False)) is bool, "logo_only must be boolean.")

    for key in ("background", "surface", "ink", "accent", "device_color", "logo_plate"):
        if key in value:
            require(isinstance(value[key], str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value[key]),
                    f"{key} must be a six-digit hex color.")
    if "logo" in value:
        logo = local_file(path.parent / value["logo"], IMAGE)
        value["logo"] = str(logo)
    return value


def create(project, brief, name, platform, assets, template, author, seconds, fps, audience, objective):
    require(not project.exists(), "Project already exists. Use resume or choose another ID.")
    require(template in TEMPLATES, "Unknown composition template.")
    string(author, "author", 100)
    string(audience, "audience", 300, empty=True)
    string(objective, "objective", 300, empty=True)
    finite(seconds, "desired duration", .5, 900)
    settings(platform, fps if fps != "source" else None)
    brief = local_file(brief)
    require(brief.stat().st_size <= 200_000, "Brief exceeds 200 KB.")
    text = brief.read_text(encoding="utf-8")
    require(text.strip(), "Brief is empty.")
    sources = {}
    for item in assets:
        key, sep, raw = item.partition("=")
        require(sep and raw, "Use --input id=/absolute/path.")
        slug(key, "source ID")
        require(key not in sources, f"Duplicate source ID {key}.")
        sources[key] = str(local_file(raw, VIDEO | AUDIO | IMAGE))
    try:
        project.mkdir(mode=0o700)
    except FileExistsError as exc:
        raise StudioError("Project already exists. Use resume or choose another ID.") from exc
    write(project / "brief.md", text)
    write(project / "production.json", {"version": 1, "id": project.name, "brand": name,
          "platform": platform, "template": template, "author": author, "sources": sources,
          "desired_duration": seconds, "fps": fps, "audience": audience, "objective": objective})
    write(project / "creative.json", {"audience": audience, "objective": objective, "duration_target": seconds,
          "hook": "", "narrative": "", "shot_sequence": [], "feature_callouts": [], "claims": [],
          "visual_treatment": "", "audio_treatment": "", "cta": ""})
    write(project / "timeline.json", {"version": 1, "duration": seconds, "shots": [], "captions": [],
          "audio": [], "allow_freeze": False, "allow_black": False, "revision": 0})


def source_info(sources):
    output = {}
    require(isinstance(sources, dict) and len(sources) <= 100, "Expected up to 100 source IDs.")
    for key, raw in sources.items():
        slug(key, "source ID")
        path = local_file(raw, VIDEO | AUDIO | IMAGE)
        info = probe(path)
        v, a = streams(info)
        image = path.suffix.lower() in IMAGE
        require(v if image else (v or a), f"Source {key} has no usable streams.")
        output[key] = {"path": path, "duration": None if image else duration(info, v or a),
                       "video": v, "audio": a, "image": image, "sha256": sha(path)}
    return output


def validate_creative(value):
    shape(value, ["audience", "objective", "duration_target", "hook", "narrative",
                  "shot_sequence", "feature_callouts", "claims", "visual_treatment", "audio_treatment", "cta"],
          ["social_copy"], "creative brief")
    for field in ("audience", "objective", "hook", "narrative", "visual_treatment", "audio_treatment", "cta"):
        string(value[field], f"creative {field}", 1200, empty=field == "cta")
    finite(value["duration_target"], "creative duration", .5, 900)
    for field in ("shot_sequence", "feature_callouts"):
        for item in array(value[field], field, 120):
            string(item, field, 400)
    for item in array(value["claims"], "claims", 100):
        shape(item, ["text", "evidence"], [], "claim")
        string(item["text"], "claim text", 500)
        string(item["evidence"], "claim evidence", 500)
    if "social_copy" in value:
        string(value["social_copy"], "social post copy", 2200)


def media_window(item, sources, seconds, label):
    source = sources.get(slug(item["source"], f"{label} source"))
    require(source, f"{label} references unknown source {item['source']}.")
    start = finite(item.get("in", 0), f"{label} source in", 0, 100_000)
    speed = finite(item.get("speed", 1), f"{label} speed", .5, 2)
    stop = finite(item.get("out", start + seconds * speed), f"{label} source out", 0, 100_000)
    require(stop > start and abs((stop - start) / speed - seconds) <= .001,
            f"{label} source range does not match timeline duration at that speed.")
    if source["duration"] is not None:
        require(stop <= source["duration"], f"{label} source out exceeds {item['source']}.")
    return source, start, stop, speed


def validate_timeline(timeline, sources, preset):
    shape(timeline, ["version", "duration", "shots"], ["captions", "audio", "allow_freeze", "allow_black",
          "cover", "revision", "revision_note"], "timeline")
    require(type(timeline["version"]) is int and timeline["version"] == 1, "Timeline version must be 1.")
    target = finite(timeline["duration"], "timeline duration", .5, 900)
    if preset["platform"] == "shorts":
        require(target <= 180, "YouTube Shorts duration exceeds 180 seconds.")
    if preset["platform"] == "linkedin":
        require(target >= 3, "LinkedIn desktop uploads require at least 3 seconds.")
    for field in ("allow_freeze", "allow_black"):
        require(type(timeline.get(field, False)) is bool, f"{field} must be boolean.")
    revision = timeline.get("revision", 0)
    require(type(revision) is int and 0 <= revision <= 100, "Invalid revision number.")
    if revision > 2:
        string(timeline.get("revision_note"), "reason for additional creative revision")
    if "cover" in timeline:
        require(0 <= finite(timeline["cover"], "cover time", 0, target) < target, "Cover must precede the end.")
    fps = fps_value(preset["fps"])
    previous = 0.0
    shots = array(timeline["shots"], "shots", 120)
    require(shots, "Timeline has no shots. Edit creative.json and timeline.json before preview.")
    for index, item in enumerate(shots, 1):
        label = f"Shot {index}"
        shape(item, ["start", "duration", "layout"], ["title", "body", "eyebrow", "source",
              "in", "out", "speed", "fit", "device", "crop", "transition", "stages", "gain_db",
              "motion", "grade"], label)
        at = finite(item["start"], f"{label} start", 0, target)
        length = finite(item["duration"], f"{label} duration", .25, target)
        require(abs(at - previous) <= .0001, f"{label} must start at {previous:.4f} with no gap or overlap.")
        previous = at + length
        require(round(previous * fps) > round(at * fps), f"{label} collapses at this frame rate.")
        layout = item["layout"]
        require(layout in LAYOUTS, f"{label} layout must be one of {', '.join(LAYOUTS)}.")
        require(item.get("fit", "contain") in ("contain", "cover"), f"{label} fit must be contain or cover.")
        require(item.get("device", "ios") in ("ios", "android"), f"{label} device must be ios or android.")
        require(item.get("transition", "fade") in ("cut", "fade"), f"{label} transition must be cut or fade.")
        require(item.get("motion", "subtle") in ("subtle", "static"), f"{label} motion must be subtle or static.")
        finite(item.get("gain_db", -60), f"{label} gain", -60, 12)
        for key, limit in (("title", 95), ("body", 160), ("eyebrow", 52)):
            if key in item:
                string(item[key], f"{label} {key}", limit, empty=True)
        if layout in ("device", "footage"):
            require("source" in item, f"{label} needs a source.")
            source, _, _, _ = media_window(item, sources, length, label)
            require(source["video"], f"{label} requires a video or image.")
        else:
            require("source" not in item, f"{label} layout has no media slot.")
            string(item.get("title"), f"{label} title", 95)
        if "crop" in item:
            crop = item["crop"]
            shape(crop, ["left", "top", "right", "bottom"], [], f"{label} crop")
            for edge, amount in crop.items():
                finite(amount, f"{label} crop {edge}", 0, .8)
            require(crop["left"] + crop["right"] < .85 and crop["top"] + crop["bottom"] < .85,
                    f"{label} crop discards too much of the image.")
        if "grade" in item:
            grade = item["grade"]
            shape(grade, [], ["brightness", "saturation", "contrast"], f"{label} grade")
            for key, value in grade.items():
                finite(value, f"{label} {key}", *{"brightness": (-.2, .2),
                       "saturation": (.5, 1.5), "contrast": (.7, 1.3)}[key])
        if layout == "diagram":
            stages = array(item.get("stages"), f"{label} stages", 4)
            require(2 <= len(stages), f"{label} needs at least two diagram stages.")
            for stage in stages:
                shape(stage, ["title", "body"], [], "diagram stage")
                string(stage["title"], "stage title", 28)
                string(stage["body"], "stage body", 64)
    require(abs(previous - target) <= .0001, "Last shot must end at the timeline duration.")
    for index, item in enumerate(array(timeline.get("audio", []), "audio", 32), 1):
        label = f"Audio {index}"
        shape(item, ["source", "start", "duration", "role"], ["gain_db", "fade_in", "fade_out",
              "in", "out", "speed", "denoise"], label)
        start = finite(item["start"], f"{label} start", 0, target)
        length = finite(item["duration"], f"{label} duration", .05, target)
        require(start + length <= target + .0001, f"{label} extends past the end.")
        source, _, _, _ = media_window(item, sources, length, label)
        require(source["audio"], f"{label} has no audio stream.")
        require(item["role"] in ("voice", "music", "effects"), f"{label} has an invalid role.")
        require(type(item.get("denoise", False)) is bool, f"{label} denoise must be boolean.")
        finite(item.get("gain_db", 0), f"{label} gain", -60, 12)
        fi = finite(item.get("fade_in", 0), f"{label} fade in", 0, length)
        fo = finite(item.get("fade_out", 0), f"{label} fade out", 0, length)
        require(fi + fo <= length + .0001, f"{label} fades overlap.")
    previous = 0.0
    for index, item in enumerate(array(timeline.get("captions", []), "captions", 1000), 1):
        shape(item, ["start", "end", "text"], [], f"Caption {index}")
        start = finite(item["start"], f"Caption {index} start", previous, target)
        end = finite(item["end"], f"Caption {index} end", start, target)
        text = string(item["text"], f"Caption {index} text", 84)
        lines = text.split("\n")
        require(len(lines) <= 2 and all(0 < len(line) <= 42 for line in lines) and "\r" not in text,
                f"Caption {index} requires up to two nonempty lines of 42 characters.")
        require(end - start >= .3 and round(end * fps) > round(start * fps),
                f"Caption {index} is too short.")
        previous = end
    return round(target * fps) / float(fps)


def srt(captions):
    def stamp(t):
        whole, ms = divmod(round(t * 1000), 1000)
        hours, remaining = divmod(whole, 3600)
        minutes, seconds = divmod(remaining, 60)
        return f"{hours:02}:{minutes:02}:{seconds:02},{ms:03}"
    return "".join(f"{index}\n{stamp(cap['start'])} --> {stamp(cap['end'])}\n{cap['text']}\n\n"
                   for index, cap in enumerate(captions, 1))
