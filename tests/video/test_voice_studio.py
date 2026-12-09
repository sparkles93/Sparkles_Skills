import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

path=Path(__file__).resolve().parents[2]/"tools/video/voice_studio.py"
spec=importlib.util.spec_from_file_location("voice_studio",path)
voice=importlib.util.module_from_spec(spec)
spec.loader.exec_module(voice)

class VoiceTests(unittest.TestCase):
    def validate(self, rows):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/"cues.json"
            p.write_text(json.dumps({"version":1,"duration":10,"cues":rows}))
            return voice.cues(p)
    def row(self,start,end):
        return {"start":start,"end":end,"text":"Hello there.","evidence":"Screen visible."}
    def test_gaps(self):
        self.assertEqual(len(self.validate([self.row(0,2),self.row(4,6)])["cues"]),2)
    def test_overlap(self):
        with self.assertRaises(ValueError):
            self.validate([self.row(0,3),self.row(2,4)])
    def test_outside(self):
        with self.assertRaises(ValueError):
            self.validate([self.row(0,11)])
    def test_silence(self):
        with self.assertRaises(ValueError):
            voice.quality(bytes(48000))
    def test_public_path(self):
        with self.assertRaises(ValueError):
            voice.private(voice.REPO/"examples/voice.wav")
    def test_stamp(self):
        self.assertEqual(voice.stamp(61.25),"00:01:01,250")
