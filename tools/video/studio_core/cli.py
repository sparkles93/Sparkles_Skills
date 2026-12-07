"""Sparkles Studio command line and resumable production stages."""
import argparse
import json
import os
from pathlib import Path
import platform as host
import shutil
import subprocess
import sys
import tempfile
import time

from .audio import mix, mux
from .common import (DEFAULT_WORKSPACE, ENV, FFMPEG_VERSION, HF_VERSION, ROOT, TOOL, WHISPER_VERSION,
                     StudioError, digest, ff, input_args, lock, peak_memory, read, require, run, sha, slug, write)
from .compose import (GSAP, HYPERFRAMES, STYLES, attach_audio, build, dimensions, hyperframes,
                      inspect_composition, render_video)
from .media import analyse
from .plan import (PRESETS, TEMPLATES, brand_profile, create, fps_value, settings, shape,
                   source_info, srt, validate_creative, validate_timeline)
from .qa import reviewer_packet, technical, verify_review


def emit(data):
    print(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False))


def doctor():
    checks = {}
    for name, flags, version in [("ffmpeg", ["-version"], FFMPEG_VERSION), ("ffprobe", ["-version"], FFMPEG_VERSION),
                                 ("node", ["--version"], None), ("whisper-cli", ["--version"], WHISPER_VERSION)]:
        binary = shutil.which(name)
        line = None
        if binary:
            process, _ = run([binary, *flags], timeout=10, allow_failure=True)
            output = (process.stdout + process.stderr).strip()
            line = output.splitlines()[0] if output else None
        checks[name] = {"version": line, "path": binary, "reference": version,
                        "matches_reference": bool(line and version in line) if version else None}
    report = None
    if HYPERFRAMES.is_file() and checks["node"]["path"]:
        process, _ = hyperframes("doctor", "--json", allow_failure=True, timeout=30)
        if process.stdout.lstrip().startswith("{"):
            report = json.loads(process.stdout)
    browser = next((check for check in (report or {}).get("checks", []) if check["name"] == "Chrome"), {})
    hf = (report or {}).get("_meta", {}).get("version")
    compatible = bool(report and report.get("ok") and browser.get("ok") and hf == HF_VERSION and GSAP.is_file())
    return {"ready": compatible, "hardware": {"system": host.system(), "architecture": host.machine(),
            "cores": os.cpu_count(), "workspace_free_bytes": shutil.disk_usage(ROOT).free},
            "python": host.python_version(), "hyperframes": hf, "browser": browser, "checks": checks,
            "local_only_workflow": True, "telemetry": "disabled", "optional_transcription": checks["whisper-cli"],
            "token_usage": None}


def asset_tree(directory):
    return {str(file.relative_to(directory)): sha(file) for file in sorted(directory.rglob("*"))
            if file.is_file() and not any(piece.startswith(".") or piece == "__pycache__" for piece in file.relative_to(directory).parts)}


def environment_keys():
    versions = []
    for name in ("ffmpeg", "ffprobe", "node"):
        binary = shutil.which(name)
        require(binary, f"Missing {name}. See setup instructions.")
        version, _ = run([binary, "-version" if name != "node" else "--version"], timeout=10)
        versions.append(version.stdout.splitlines()[0])
    package = TOOL / "node_modules/hyperframes/package.json"
    require(package.is_file() and read(package).get("version") == HF_VERSION and GSAP.is_file(),
            f"Install the locked renderer with npm ci --ignore-scripts --prefix tools/video (HyperFrames {HF_VERSION}).")
    chrome, _ = hyperframes("browser", "path", timeout=15, allow_failure=True)
    browser = Path(chrome.stdout.strip())
    require(chrome.returncode == 0 and browser.is_file(),
            "No local Chrome executable. Install Chrome or set HYPERFRAMES_BROWSER_PATH before rendering.")
    ENV["HYPERFRAMES_BROWSER_PATH"] = str(browser)
    browser_version, _ = run([browser, "--version"], timeout=10)
    versions.append(browser_version.stdout.strip())
    return versions


def preflight(project, workspace, args):
    manifest = read(project / "production.json")
    shape(manifest, ["version", "id", "brand", "platform", "template", "author", "sources",
                     "desired_duration", "fps", "audience", "objective"], [], "production manifest")
    require(manifest["version"] == 1 and manifest["id"] == project.name and manifest["template"] in TEMPLATES,
            "Invalid production manifest identity or template.")
    brand = brand_profile(workspace, manifest["brand"])
    creative = read(project / "creative.json")
    validate_creative(creative)
    sources = source_info(manifest["sources"])
    first_video = next((entry["video"] for entry in sources.values()
                        if not entry["image"] and entry["video"]), {})
    preset = settings(args.platform or manifest["platform"], manifest["fps"], first_video.get("avg_frame_rate"))
    timeline = read(project / "timeline.json")
    length = validate_timeline(timeline, sources, preset)
    brand_hash = {**brand, "logo": sha(brand["logo"]) if brand.get("logo") else None}
    production_hash = digest({"manifest": {**manifest, "sources": {k: v["sha256"] for k, v in sources.items()}},
                              "brief": sha(project / "brief.md"), "creative": creative, "timeline": timeline,
                              "renderer": asset_tree(Path(__file__).parent) | {"studio": sha(TOOL / "studio"),
                              "css": sha(STYLES), "npm": sha(TOOL / "package-lock.json")},
                              "brand": brand_hash, "preset": preset, "clean": args.clean, "crf": args.crf,
                              "runtime": environment_keys()})
    return manifest, brand, creative, sources, preset, timeline, length, production_hash


def history(project, action, state, detail):
    path = project / "execution.json"
    events = read(path) if path.exists() else {"project": project.name, "events": []}
    events["events"].append({"at_unix": time.time(), "stage": action, "status": state, "detail": detail})
    write(path, events)


def report_path(project, preset, clean, draft):
    kind = "clean" if clean else "captioned"
    return project / "renders" / f"{preset['platform']}-{kind}" / ("draft" if draft else "final")


def current_artifact(location, production_hash):
    path = location / "quality.json"
    video = location / "video.mp4"
    if path.is_file() and video.is_file():
        report = read(path)
        if (report.get("production_sha256") == production_hash and report["technical"]["status"] == "passed"
                and report["technical"]["sha256"] == sha(video)
                and report.get("editable_files") == asset_tree(location / "composition")):
            return report
    return None


def sampled_frames(video, timeline, directory, total, all_shots):
    cover = timeline.get("cover", min(total * .25, 4))
    ff("-v", "error", "-ss", str(cover), *input_args(video), "-frames:v", "1", "-q:v", "2",
       directory / "cover.jpg")
    if all_shots:
        frames = directory / "review-frames"
        frames.mkdir()
        times = sorted({round(max(0, shot["start"] - .055), 4) for shot in timeline["shots"]} |
                       {round(shot["start"] + min(.12, shot["duration"] / 3), 4) for shot in timeline["shots"]} |
                       {round(shot["start"] + shot["duration"] / 2, 4) for shot in timeline["shots"]})
        if len(times) > 42:
            times = [times[round(i * (len(times) - 1) / 41)] for i in range(42)]
        for i, second in enumerate(times):
            ff("-v", "error", "-ss", str(second), *input_args(video), "-frames:v", "1", "-q:v", "3",
               frames / f"{i + 1:02}-{second:07.3f}s.jpg")


def produce(project, workspace, args, config, draft, approval=None):
    manifest, brand, creative, sources, preset, timeline, total, key = config
    location = report_path(project, preset, args.clean, draft)
    existing = current_artifact(location, key)
    if existing:
        return existing | {"cache_hit": True, "directory": str(location)}
    versions = location.parent / "versions"
    versions.mkdir(mode=0o700, parents=True, exist_ok=True)
    started = time.monotonic()
    stage = Path(tempfile.mkdtemp(dir=versions, prefix="draft-" if draft else "final-"))
    try:
        composition = stage / "composition"
        build(composition, timeline, brand, sources, preset, total, draft, args.clean, manifest["template"])
        history(project, "composition", "complete", {"key": key, "draft": draft})
        seconds = inspect_composition(composition, timeline, stage, preset)
        history(project, "native-check", "complete", {"key": key, "seconds": seconds})
        raw = stage / "picture.mp4"
        render_seconds = render_video(composition, raw, preset, draft, 24 if draft else args.crf, args.workers)
        audio, audible = mix(stage, timeline, sources, total)
        audio.replace(composition / "audio.wav")
        audio = composition / "audio.wav"
        output = stage / "video.mp4"
        mux(raw, audio, output)
        attach_audio(composition, total)
        raw.unlink()
        w, h = dimensions(preset, draft)
        tests = technical(output, w, h, fps_value(preset["fps"]), total, audible, timeline)
        report = {"status": "technical_failure" if tests["errors"] else "requires_independent_review",
                  "production_sha256": key, "technical": tests, "draft": draft, "audible": audible,
                  "burned_captions": bool(timeline.get("captions") and not args.clean), "preset": preset,
                  "author": manifest["author"], "editable_files": asset_tree(composition), "performance": {
                      "elapsed_seconds": round(time.monotonic() - started, 3), "render_seconds": render_seconds,
                      "native_check_seconds": seconds, "peak_child_rss_bytes_observed": peak_memory(),
                      "model_invocations_in_render": 0, "revision": timeline.get("revision", 0), "token_usage": None}}
        write(stage / "quality.json", report)
        require(not tests["errors"], f"Export failed technical checks. See {stage / 'quality.json'}.")
        sampled_frames(output, timeline, stage, total, draft)
        for name in ("production.json", "creative.json", "timeline.json", "brief.md"):
            shutil.copyfile(project / name, stage / name)
        write(stage / "brand.json", {**brand, "logo": "composition/media/brand.png" if brand.get("logo") else None})
        if approval:
            write(stage / "creative-review.json", approval)
        if timeline.get("captions"):
            write(stage / "captions.srt", srt(timeline["captions"]))
        if creative.get("social_copy"):
            write(stage / "social-copy.txt", creative["social_copy"] + "\n")
        require(all(sha(src["path"]) == src["sha256"] for src in sources.values()),
                "A source changed during rendering. Retry with stable local files.")
        require(preflight(project, workspace, args)[-1] == key,
                "Production inputs changed during rendering. Resume against the updated project.")
        pointer = stage.parent.parent / f".{location.name}-{stage.name}"
        pointer.symlink_to(stage.relative_to(location.parent), target_is_directory=True)
        pointer.replace(location)
        return report | {"cache_hit": False, "directory": str(location)}
    except (StudioError, OSError, ValueError) as exc:
        write(stage / "failure.json", {"reason": str(exc), "production_sha256": key})
        raise StudioError(f"{exc} Logs and recovery evidence: {stage}") from exc


def review_draft(project, args, current, manifest, draft_dir):
    requested = reviewer_packet(project.name, current, manifest["author"])
    request_path = draft_dir.parent / "review-request.json"
    write(request_path, requested)
    result = {"status": "requires_independent_review", "request": str(request_path),
              "video": str(draft_dir / "video.mp4"), "frames": str(draft_dir / "review-frames"),
              "technical": str(draft_dir / "quality.json")}
    if args.evidence:
        evidence = verify_review(read(args.evidence), requested, current["audible"], current["burned_captions"])
        write(draft_dir.parent / "creative-review.json", evidence)
        result["status"] = "draft_approved"
        result["creative_score"] = evidence["total"]
    return result


def review_final(project, args, final_dir, final, draft, manifest):
    require(final, "The current final candidate is missing. Render it first.")
    requested = reviewer_packet(project.name, final, manifest["author"])
    request_path = final_dir.parent / "final-review-request.json"
    write(request_path, requested)
    result = {"status": "requires_independent_final_review", "request": str(request_path),
              "video": str(final_dir / "video.mp4"), "technical": str(final_dir / "quality.json")}
    if args.evidence:
        require(draft is not None, "Final delivery requires a current draft and draft approval.")
        review_file = final_dir.parent / "creative-review.json"
        require(review_file.is_file(), "Final delivery requires an approved draft review.")
        verify_review({k: v for k, v in read(review_file).items() if k != "total"},
                      reviewer_packet(project.name, draft, manifest["author"]), draft["audible"], draft["burned_captions"])
        evidence = verify_review(read(args.evidence), requested, final["audible"], final["burned_captions"])
        write(final_dir / "final-review.json", evidence)
        write(final_dir / "quality.json", final | {"status": "delivery_ready", "creative_score": evidence["total"]})
        result["status"] = "delivery_ready"
        result["creative_score"] = evidence["total"]
    return result


def handle_project(project, workspace, args):
    require(project.is_dir(), f"Project {project.name} is missing. Use studio create first.")
    with lock(project / ".studio.lock"):
        action = args.action
        history(project, action, "started", {})
        try:
            result = project_action(project, workspace, args)
        except (StudioError, ValueError, OSError) as exc:
            history(project, action, "failed", {"message": str(exc)})
            raise
        history(project, action, "complete", {"status": result.get("status"),
                "production_sha256": result.get("production_sha256"), "cache_hit": result.get("cache_hit")})
        return result


def project_action(project, workspace, args):
    action = args.action
    if action == "inspect-sources":
        manifest = read(project / "production.json")
        entries = source_info(manifest["sources"])
        summary = {}
        for key, entry in entries.items():
            if entry["image"]:
                continue
            model = args.model if entry["audio"] else None
            output = analyse(workspace, entry["path"], model, args.proxy, args.language, args.cpu)
            summary[key] = {k: v for k, v in output.items() if k != "analysis"}
        write(project / "sources-analysis.json", summary)
        return {"status": "sources_analysed", "sources": summary}
    config = preflight(project, workspace, args)
    manifest, _, _, _, preset, _, _, key = config
    draft_dir = report_path(project, preset, args.clean, True)
    final_dir = report_path(project, preset, args.clean, False)
    draft = current_artifact(draft_dir, key)
    final = current_artifact(final_dir, key)
    if action == "review":
        if args.final:
            return review_final(project, args, final_dir, final, draft, manifest)
        require(draft, "The current draft is missing. Run preview for this platform and caption option.")
        return review_draft(project, args, draft, manifest, draft_dir)
    if action == "preview" or (action == "resume" and not draft):
        return produce(project, workspace, args, config, True)
    if action == "resume" and final:
        return final | {"directory": str(final_dir), "cache_hit": True}
    approval = None
    approval_path = draft_dir.parent / "creative-review.json"
    if draft and approval_path.is_file():
        submitted = {k: v for k, v in read(approval_path).items() if k != "total"}
        try:
            approval = verify_review(submitted, reviewer_packet(project.name, draft, manifest["author"]),
                                     draft["audible"], draft["burned_captions"])
        except StudioError:
            if action != "resume" and not args.candidate:
                raise
    if action == "resume" and not approval:
        return review_draft(project, args, draft, manifest, draft_dir)
    require(approval or args.candidate,
            "Independent draft review is missing. Use preview and review, or render --candidate for local inspection.")
    return produce(project, workspace, args, config, False, approval)


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--workspace", type=Path, default=Path(os.getenv("STUDIO_WORKSPACE", DEFAULT_WORKSPACE)))
    subs = cli.add_subparsers(dest="action", required=True)
    subs.add_parser("doctor", help="check local versions and renderer readiness")
    scan = subs.add_parser("analyse", aliases=["analyze"], help="inspect a local video or audio file")
    scan.add_argument("--input", required=True, type=Path)
    scan_project = subs.add_parser("inspect-sources", help="analyse production sources and reuse shared caches")
    scan_project.add_argument("--project", required=True)
    for command in (scan, scan_project):
        command.add_argument("--model", type=Path, help="local whisper.cpp model; opt-in")
        command.add_argument("--language", default="auto")
        command.add_argument("--cpu", action="store_true", help="disable GPU for transcription")
        command.add_argument("--proxy", action="store_true")
    new = subs.add_parser("create", help="create a project from a local natural-language brief")
    new.add_argument("--project", required=True)
    new.add_argument("--brief", required=True, type=Path)
    new.add_argument("--brand", default="example")
    new.add_argument("--platform", choices=PRESETS, default="landscape")
    new.add_argument("--template", choices=TEMPLATES, default="product-reveal")
    new.add_argument("--author", required=True)
    new.add_argument("--duration", type=float, default=20)
    new.add_argument("--fps", help="integer, rational, or source")
    new.add_argument("--audience", default="")
    new.add_argument("--objective", default="")
    new.add_argument("--input", action="append", default=[], metavar="ID=PATH")
    for action in ("preview", "review", "render", "export", "resume"):
        cmd = subs.add_parser(action)
        cmd.add_argument("--project", required=True)
        cmd.add_argument("--platform", choices=PRESETS, required=action == "export")
        cmd.add_argument("--clean", action="store_true")
        cmd.add_argument("--crf", type=int, choices=range(12, 29), default=17, metavar="12–28")
        cmd.add_argument("--workers", type=int, choices=range(1, 9), default=2, metavar="1–8")
        cmd.set_defaults(candidate=False, evidence=None, final=False)
        if action in ("render", "export"):
            cmd.add_argument("--candidate", action="store_true")
        if action == "review":
            cmd.add_argument("--evidence", type=Path)
            cmd.add_argument("--final", action="store_true")
    subs.add_parser("presets", help="show configured sizes, frame rates and editorial safe areas")
    return cli


def main():
    os.umask(0o077)
    args = parser().parse_args()
    workspace = args.workspace.expanduser().resolve()
    try:
        require(not workspace.is_relative_to(ROOT) or workspace.is_relative_to(DEFAULT_WORKSPACE),
                "Use a workspace outside the checkout or the ignored .sparkles-studio directory.")
        if args.action == "doctor":
            result = doctor()
            emit(result)
            return 0 if result["ready"] else 1
        if args.action == "presets":
            emit([settings(name) for name in PRESETS])
            return 0
        workspace.mkdir(mode=0o700, parents=True, exist_ok=True)
        ENV["HYPERFRAMES_CACHE_DIR"] = str(workspace / "hyperframes-cache")
        ENV["HYPERFRAMES_EXTRACT_CACHE_DIR"] = str(workspace / "hyperframes-frames")
        if args.action in ("analyse", "analyze"):
            emit(analyse(workspace, args.input, args.model, args.proxy, args.language, args.cpu))
            return 0
        path = workspace / "projects" / slug(args.project, "project")
        if args.action == "create":
            brand_profile(workspace, args.brand)
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            create(path, args.brief, args.brand, args.platform, args.input, args.template, args.author,
                   args.duration, args.fps, args.audience, args.objective)
            history(path, "intake", "complete", {})
            emit({"status": "intake_complete", "project": str(path),
                  "next": "Inspect sources, then fill creative.json and timeline.json."})
            return 0
        emit(handle_project(path, workspace, args))
        return 0
    except (StudioError, OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
