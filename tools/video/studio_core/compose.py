"""Build editable HyperFrames projects using local media and approved timeline data."""
from fractions import Fraction
from html import escape
from pathlib import Path
import shutil

from .common import HF_VERSION, ROOT, TOOL, StudioError, executable, ff, input_args, require, run, write
from .plan import fps_value, media_window, srt

STYLES = ROOT / "templates/video/composition.css"
GSAP = TOOL / "node_modules/gsap/dist/gsap.min.js"
HYPERFRAMES = TOOL / "node_modules/.bin/hyperframes"


def hyperframes(*args, **kwargs):
    require(HYPERFRAMES.is_file(), "Run npm ci --ignore-scripts --prefix tools/video to install HyperFrames.")
    executable("node")
    return run([HYPERFRAMES, *args], **kwargs)


def dimensions(preset, draft):
    w, h = preset["width"], preset["height"]
    # Keep the draft dimensions even for chroma-subsampled H.264.
    return (2 * round(w / 4), 2 * round(h / 4)) if draft else (w, h)


def preparation(shot, source, target, fps):
    length = shot["duration"]
    _, start, _, speed = media_window(shot, {shot["source"]: source}, length, "Visual")
    filters = []
    crop = shot.get("crop")
    if crop:
        width = 1 - crop["left"] - crop["right"]
        height = 1 - crop["top"] - crop["bottom"]
        filters.append(f"crop=trunc(iw*{width}/2)*2:trunc(ih*{height}/2)*2:iw*{crop['left']}:ih*{crop['top']}")
    grade = shot.get("grade")
    if grade:
        opts = ":".join(f"{key}={value}" for key, value in sorted(grade.items()))
        if opts:
            filters.append(f"eq={opts}")
    filters.append("setsar=1")
    if not source["image"]:
        filters.extend((f"setpts=(PTS-STARTPTS)/{speed}", f"fps={fps}", "tpad=stop_duration=0.15:stop_mode=clone"))
    video = source["video"]
    args = ["-ss", str(start)] if not source["image"] else []
    args += [*input_args(source["path"]), "-map", f"0:{video['index']}", "-an", "-sn", "-dn",
             "-map_metadata", "-1", "-map_chapters", "-1"]
    if source["image"]:
        args += ["-frames:v", "1"]
    else:
        filters.append("pad=ceil(iw/2)*2:ceil(ih/2)*2")
        args += ["-t", f"{length:.6f}", "-c:v", "libx264", "-preset", "fast", "-threads", "4",
                 "-crf", "15", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    ff("-v", "error", *args, "-vf", ",".join(filters), target)


def timing(start, end, fps):
    return round(start * fps) / float(fps), (round(end * fps) - round(start * fps)) / float(fps)


def scene_html(shot, index, path, name, logo, ratio, fps):
    start, duration = timing(shot["start"], shot["start"] + shot["duration"], fps)
    layout = shot["layout"]
    ident = f"shot-{index}"
    is_brand_card = bool(logo or name) and layout in ("title", "end")
    wordmark = f'<span>{escape(name)}</span>' if name else ""
    brand = ""
    if is_brand_card:
        mark = f'<img src="{logo}" alt="{escape(name)}">' if logo else ""
        brand = f'<div class="brand">{mark}{wordmark}</div>'
    eyebrow = f'<p class="eyebrow">{escape(shot["eyebrow"])}</p>' if shot.get("eyebrow") else ""
    title = f'<h1>{escape(shot["title"])}</h1>' if shot.get("title") else ""
    body = f'<p class="body">{escape(shot["body"])}</p>' if shot.get("body") else ""
    rule = '<div class="rule"></div>' if layout in ("title", "end") else ""
    copy = f'<div class="copy">{brand}{eyebrow}{rule}{title}{body}</div>'
    art = ""
    if path:
        if path.suffix == ".png":
            media = f'<img class="media" src="media/{path.name}" alt="">'
        else:
            media = (f'<video id="media-{index}" class="media clip" src="media/{path.name}" '
                     f'data-start="{start:.8f}" data-duration="{duration:.8f}" data-track-index="1" '
                     'muted playsinline preload="auto" data-media-start="0" data-volume="0"></video>')
        if layout == "device":
            art = f'<div class="device-slot"><div class="frame"><div class="screen">{media}</div></div></div>'
        else:
            art = f'<div class="view">{media}</div>'
    if layout == "diagram":
        stages = "".join(f'<div class="stage"><h2>{escape(node["title"])}</h2>'
                         f'<p>{escape(node["body"])}</p></div>' for node in shot["stages"])
        art = f'<div class="stages" style="--nodes:{len(shot["stages"])}">{stages}</div>'
    parts = f"{art}{copy}" if layout == "footage" else f"{copy}{art}"
    fit = shot.get("fit", "contain")
    device = shot.get("device", "ios")
    video_shot = bool(path and path.suffix == ".mp4")
    # HyperFrames resolves media timing absolutely. A timed ancestor would offset it twice.
    timing_attributes = ("" if video_shot else
                         f'data-start="{start:.8f}" data-duration="{duration:.8f}" data-track-index="0" ')
    visibility = "visibility:hidden;" if video_shot else ""
    css_class = "shot" if video_shot else "clip shot"
    markup = (f'<section id="{ident}" class="{css_class} {layout} {device}" {timing_attributes}'
              f'style="{visibility}--fit:{fit};--screen-ratio:{ratio:.6f}">'
              f'<div class="inside">{parts}</div></section>')
    motion = []
    if video_shot:
        motion.extend((f'tl.set("#{ident}", {{visibility:"visible"}}, {start:.8f});',
                       f'tl.set("#{ident}", {{visibility:"hidden"}}, {start + duration:.8f});'))
    enter = min(.42, duration / 4)
    if shot.get("transition", "fade") == "fade":
        motion.append(f'tl.from("#{ident} .copy", {{opacity:0.78, y:8, duration:{enter:.5f}, ease:"power1.out"}}, {start:.8f});')
    if layout == "device" and shot.get("motion", "subtle") == "subtle":
        motion.append(f'tl.fromTo("#{ident} .frame", {{scale:0.96, y:10}}, '
                      f'{{scale:1, y:0, duration:{min(1.1, duration/2):.5f}, ease:"power2.out"}}, {start:.8f});')
    if layout == "diagram":
        stagger = min(.5, duration / (len(shot["stages"]) + 2))
        motion.append(f'tl.from("#{ident} .stage", {{opacity:0, y:12, duration:{enter:.5f}, '
                      f'stagger:{stagger:.5f}, ease:"power1.out"}}, {start + enter:.8f});')
    return markup, motion


def build(directory, timeline, brand, sources, preset, total, draft, clean, template):
    require(GSAP.is_file(), "Missing pinned GSAP. Run npm ci --ignore-scripts --prefix tools/video.")
    media = directory / "media"
    media.mkdir(mode=0o700, parents=True, exist_ok=False)
    shutil.copyfile(GSAP, directory / "gsap.min.js")
    shutil.copyfile(STYLES, directory / "composition.css")
    logo = ""
    if brand.get("logo"):
        path = Path(brand["logo"])
        target = media / "brand.png"
        ff("-v", "error", *input_args(path), "-frames:v", "1", "-map_metadata", "-1", target)
        logo = "media/brand.png"
    fps = fps_value(preset["fps"])
    width, height = dimensions(preset, draft)
    pieces, motions = [], []
    for i, shot in enumerate(timeline["shots"]):
        asset, ratio = None, .46
        if "source" in shot:
            source = sources[shot["source"]]
            asset = media / f'shot-{i}{".png" if source["image"] else ".mp4"}'
            preparation(shot, source, asset, fps)
            from .media import probe, streams
            video, _ = streams(probe(asset))
            ratio = video["width"] / video["height"]
        markup, anim = scene_html(shot, i, asset, "" if brand.get("logo_only") else brand["name"], logo, ratio, fps)
        pieces.append(markup)
        motions.extend(anim)
    captions = timeline.get("captions", [])
    if captions and not clean:
        for i, cap in enumerate(captions):
            at, length = timing(cap["start"], cap["end"], fps)
            pieces.append(f'<div id="caption-{i}" class="clip caption" data-start="{at:.8f}" '
                          f'data-duration="{length:.8f}" data-track-index="2"><span>{escape(cap["text"])}</span></div>')
    if captions:
        write(directory / "captions.srt", srt(captions))
    orientation = "portrait" if height >= width else "landscape"
    unit = min(width, height) / 1080
    device_h = height * (.54 if height >= width else .77)
    css = (f'--w:{width}px;--h:{height}px;--u:{unit:.6f}px;--device-h:{device_h:.3f}px;'
           f'--bg:{brand["background"]};--surface:{brand["surface"]};--ink:{brand["ink"]};'
           f'--accent:{brand["accent"]};--device:{brand.get("device_color", brand["accent"])};'
           f'--left:{width*preset["safe_left"]/100}px;--right:{width*preset["safe_right"]/100}px;'
           f'--top:{height*preset["safe_top"]/100}px;--bottom:{height*preset["safe_bottom"]/100}px;'
           f'--media-bottom:{height*preset["media_bottom"]/100}px;'
           f'--logo-plate:{brand.get("logo_plate", "transparent")};')
    write(directory / "style.css", f':root{{{css}}}\n')
    timeline_js = '\n'.join(motions)
    write(directory / "motion.js", f"""window.__timelines = window.__timelines || {{}};
const tl = gsap.timeline({{ paused: true }});
tl.to({{}}, {{ duration: {total:.9f} }}, 0);
{timeline_js}
window.__timelines.studio = tl;
""")
    caption_class = " with-captions" if captions and not clean else ""
    social_class = " social" if preset["safe_zone"] != "standard" else ""
    logo_class = " logo-plate" if brand.get("logo_plate") else ""
    section_markup = '\n'.join(pieces)
    write(directory / "index.html", f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'self' data: blob:; script-src 'self' 'unsafe-inline' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; connect-src 'self' blob:; worker-src 'self' blob:; object-src 'none'; frame-src 'self'; base-uri 'none'; form-action 'none'">
<title>Sparkles Studio composition</title>
<link rel="stylesheet" href="composition.css"><link rel="stylesheet" href="style.css">
<script src="gsap.min.js"></script>
</head><body><main id="studio" class="{orientation} {template}{social_class}{logo_class}{caption_class}" data-composition-id="studio"
 data-start="0" data-width="{width}" data-height="{height}" data-duration="{total:.9f}" data-fps="{fps}">
<div class="atmosphere"></div>
{section_markup}
</main><script src="motion.js"></script></body></html>
''')
    write(directory / "hyperframes.json", {"entry": "index.html"})


def inspect_composition(composition, timeline, draft_path, preset):
    times = []
    for shot in timeline["shots"]:
        at, length = shot["start"], shot["duration"]
        times.extend((round(at + min(.25, length / 4), 4), round(at + length / 2, 4),
                      round(at + length - min(.08, length / 8), 4)))
    if len(times) > 36:
        times = [times[round(i * (len(times) - 1) / 35)] for i in range(36)]
    params = ",".join(map(str, times))
    lint, _ = hyperframes("lint", composition, "--json", allow_failure=True)
    write(draft_path / "native-lint.json", lint.stdout or lint.stderr)
    require(lint.returncode == 0, f"HyperFrames lint failed. Review {draft_path / 'native-lint.json'}.")
    check, seconds = hyperframes("check", composition, "--json", f"--at={params}", "--no-proxy",
                                  "--no-craft", f"--safe-zone={preset['safe_zone']}",
                                  "--timeout=45s", allow_failure=True, timeout=360)
    write(draft_path / "native-check.json", check.stdout or check.stderr)
    if check.stderr:
        write(draft_path / "native-check.log", check.stderr)
    require(check.returncode == 0, f"HyperFrames native check failed. Review {draft_path / 'native-check.json'}.")
    import json
    report = json.loads(check.stdout)
    layout = report.get("layout", {})
    issues = layout.get("findings", [])
    require(not any(item.get("code") == "outside_safe_zone" for item in issues),
            f"Text crosses the selected platform safe area. See {draft_path / 'native-check.json'}.")
    return seconds


def attach_audio(composition, total):
    page = composition / "index.html"
    audio = (f'<audio id="audio-mix" class="clip" src="audio.wav" data-start="0" '
             f'data-duration="{total:.9f}" data-track-index="3" data-volume="1"></audio>')
    write(page, page.read_text().replace("</main>", f"{audio}\n</main>", 1))


def render_video(composition, target, preset, draft, crf, workers):
    quality = "draft" if draft else "delivery"
    return hyperframes("render", composition, "--output", target, f"--fps={preset['fps']}",
                       f"--quality={quality}", f"--workers={workers}", "--sdr",
                       f"--crf={crf}", "--video-frame-format=png", "--browser-timeout=35",
                       "--player-ready-timeout=30000", timeout=3600)[1]
