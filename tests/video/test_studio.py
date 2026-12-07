import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "tools/video/studio"
sys.path.insert(0, str(CLI.parent))

from studio_core.common import StudioError
from studio_core.compose import dimensions
from studio_core.plan import settings, srt, validate_timeline
from studio_core.qa import reviewer_packet, verify_review


class ValidationTest(unittest.TestCase):
    def setUp(self):
        self.shot = {"layout": "device", "source": "screen", "start": 0, "duration": 2,
                     "in": 3, "out": 5}
        self.timeline = {"version": 1, "duration": 2, "shots": [self.shot]}
        self.sources = {"screen": {"duration": 5, "video": {1: True}}}

    def test_source_bounds_and_contiguous_edit(self):
        self.assertEqual(validate_timeline(self.timeline, self.sources, settings("instagram")), 2)
        self.shot["out"] = 5.1
        self.shot["in"] = 3.1
        with self.assertRaisesRegex(StudioError, "exceeds"):
            validate_timeline(self.timeline, self.sources, settings("instagram"))
        self.shot["start"] = .1
        with self.assertRaisesRegex(StudioError, "no gap"):
            validate_timeline(self.timeline, self.sources, settings("instagram"))

    def test_rejects_missing_asset_and_bad_caption(self):
        with self.assertRaisesRegex(StudioError, "unknown source"):
            validate_timeline(self.timeline, {}, settings("instagram"))
        self.timeline["captions"] = [{"start": .2, "end": 1.0, "text": "x" * 43}]
        with self.assertRaisesRegex(StudioError, "42 characters"):
            validate_timeline(self.timeline, self.sources, settings("instagram"))

    def test_captions_and_rational_frame_rate(self):
        self.assertEqual(settings("landscape", "source", "24000/1001")["fps"], "24")
        self.assertEqual(settings("landscape", "30000/1001")["fps"], "30000/1001")
        self.assertIn("00:00:00,200 --> 00:00:01,150", srt([{"start": .2, "end": 1.15, "text": "Example"}]))

    def test_draft_dimensions_are_h264_compatible(self):
        self.assertEqual(dimensions(settings("linkedin"), True), (540, 676))
        self.assertEqual(dimensions(settings("linkedin"), False), (1080, 1350))

    def test_independence_and_evidence_rubric(self):
        packet = reviewer_packet("demo", {"technical": {"sha256": "a"}, "production_sha256": "b"}, "Creator")
        evidence = dict(packet, reviewer="creator", watched_full_video=True, heard_full_audio=True,
                        privacy_checked=True, captions_checked=True, claims_checked=True, notes="Viewed.")
        with self.assertRaisesRegex(StudioError, "separate reviewer"):
            verify_review(evidence, packet, True, True)
        evidence["reviewer"] = "Reviewer"
        with self.assertRaisesRegex(StudioError, "below 85"):
            verify_review(evidence, packet, True, True)
        evidence["scores"].update(storytelling=14, editing=19, visual=18, audio=9, brand=14,
                                  accuracy=9, marketing=9)
        self.assertEqual(verify_review(evidence, packet, True, True)["total"], 92)
        evidence["draft_sha256"] = "other"
        with self.assertRaisesRegex(StudioError, "stale"):
            verify_review(evidence, packet, True, True)


class CLIIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)

    def cli(self, *args, expect=0):
        result = subprocess.run([CLI, "--workspace", self.root, *map(str, args)],
                                capture_output=True, text=True, timeout=240)
        self.assertEqual(result.returncode, expect, result.stdout + result.stderr)
        return json.loads(result.stdout if not expect else result.stderr)

    def test_brand_isolation_and_git_exclusions(self):
        brief = ROOT / "examples/video/brief.md"
        self.cli("create", "--project", "item", "--brief", brief, "--author", "example",
                 "--brand", "private-brand", expect=1)
        self.assertFalse((self.root / "projects/item").exists())
        for relative in (".sparkles-studio/brands/private.json", "private/brief.json",
                         "examples/video/example.mp4", "tools/video/node_modules/module.js"):
            result = subprocess.run(["git", "check-ignore", "-q", relative], cwd=ROOT, check=False)
            self.assertEqual(result.returncode, 0, relative)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_analysis_non_destructive_and_invalid_media(self):
        source = self.root / "source.mp4"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc2=size=160x90:rate=30", "-f", "lavfi", "-i", "sine=d=2",
                        "-t", "2", "-c:v", "libx264", "-c:a", "aac", source], check=True)
        content = source.read_bytes()
        first = self.cli("analyse", "--input", source, "--proxy")
        second = self.cli("analyse", "--input", source, "--proxy")
        self.assertFalse(first["cache_hit"])
        self.assertTrue(second["cache_hit"])
        self.assertEqual(first["analysis"]["sha256"], second["analysis"]["sha256"])
        self.assertTrue(Path(first["proxy"]).is_file())
        self.assertEqual(content, source.read_bytes())
        invalid = self.root / "broken.mp4"
        invalid.write_text("invalid media")
        self.cli("analyse", "--input", invalid, expect=1)

    @unittest.skipUnless(os.getenv("STUDIO_TEST_MODEL") and shutil.which("say"), "macOS local model fixture")
    def test_whisper_words_and_cache(self):
        speech = self.root / "source.aiff"
        subprocess.run(["say", "-v", "Samantha", "-o", speech,
                        "This workshop reviews the draft before sharing it."], check=True)
        args = ("analyse", "--input", speech, "--model", os.environ["STUDIO_TEST_MODEL"], "--cpu", "--language", "en")
        report = self.cli(*args)
        words = json.loads(Path(report["transcript"]["manifest"]).read_text())["words"]
        self.assertTrue(any("draft" in word["text"].casefold() for word in words))
        self.assertTrue(all(word["out"] >= word["in"] for word in words))
        self.assertTrue(self.cli(*args)["transcript"]["cache_hit"])

    @unittest.skipUnless(os.getenv("STUDIO_TEST_RENDER"), "opt-in Chrome and FFmpeg integration")
    def test_render_qa_resume_and_review_block(self):
        self.assertTrue(self.cli("doctor")["ready"])
        fixture = self.root / "clip.mp4"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=160x300:r=30",
                        "-t", "4", "-c:v", "libx264", fixture], check=True)
        self.cli("create", "--project", "demo", "--brief", ROOT / "examples/video/brief.md", "--author", "producer",
                 "--duration", "4", "--platform", "instagram", "--input", f"fixture={fixture}")
        project = self.root / "projects/demo"
        shutil.copyfile(ROOT / "examples/video/creative.json", project / "creative.json")
        self.cli("preview", "--project", "demo", expect=1)
        timeline = {"version": 1, "duration": 4, "shots": [
            {"start": 0, "duration": 1, "layout": "title", "title": "Fixture."},
            {"start": 1, "duration": 2, "layout": "device", "source": "fixture", "in": .5,
             "out": 2.5, "title": "Source clip.", "device": "android"},
            {"start": 3, "duration": 1, "layout": "end", "title": "Review."}
        ], "captions": [{"start": 1.3, "end": 2.6, "text": "Synthetic source footage"}]}
        (project / "timeline.json").write_text(json.dumps(timeline))
        first = self.cli("resume", "--project", "demo", "--workers", 1)
        self.assertEqual(first["technical"]["video_frames"], 120)
        self.assertTrue(first["burned_captions"])
        self.assertTrue(self.cli("preview", "--project", "demo")["cache_hit"])
        self.assertEqual(self.cli("resume", "--project", "demo")["status"], "requires_independent_review")
        self.cli("render", "--project", "demo", expect=1)
        report = self.cli("render", "--project", "demo", "--candidate", "--workers", 1)
        self.assertEqual(report["technical"]["dimensions"], [1080, 1920])
        self.assertEqual(report["status"], "requires_independent_review")
        self.assertEqual(self.cli("review", "--project", "demo", "--final")["status"],
                         "requires_independent_final_review")


if __name__ == "__main__":
    unittest.main()
