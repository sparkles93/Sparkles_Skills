# Discovery and benchmark

The initial Sparkles_Skills repository contained a README and a single release-management skill. Existing local marketing material was in a separate checkout. The build plan was to verify local tools, prove intake through render, add composition and review gates, then exercise three production styles against authorised or synthetic assets.

## Speech and cache

Runs used the same 11.8-second locally synthesised English sample and arm64 M3 Pro Mac. The recognisers detected the same sentences. For example, both missed the final “s” in the project name on this one clip. This sample compares setup and short-run speed. It gives no general accuracy ranking.

| Transcript backend | Wall seconds | Maximum RSS | Result |
|---|---:|---:|---|
| whisper.cpp 1.9.6, Metal | 8.35 | 388,481,024 bytes | Word output, including Metal initialisation |
| whisper.cpp 1.9.6, CPU | 2.08 | 392,904,704 bytes | Word output, reference path |
| Faster Whisper 1.2.1, CTranslate2 4.9.2 CPU INT8 | 2.19 | 514,326,528 bytes | Word output using local audio array |
| Faster Whisper 1.2.1, CTranslate2 4.9.2 MPS FP16 | 2.38 | 272,973,824 bytes | Word output via experimental MPS |

Runner selection was based on the evidence above and single-binary installation. The actual Studio cold run including analysis and one CPU transcription took 2.559 s, with 0.271 s measured inside media analysis and 2.074 s inside transcription. A repeat with the same source, recogniser and mode took 0.101 s and reused both caches. There was no remote model inference. Model-call metrics in a render cover render subprocess activity. Codex prompt and completion usage was unavailable to the CLI.

## Baseline comparison

The local prior app comparison clips used upper and lower text surrounding dark app screens at social resolution. Their production times and hands-on editing history were unavailable. Studio exercised an equivalent app-use story with a persistent editable timeline, local brand file, controlled device frame, verified codec and timing, and review gates. The banner or CTA decisions can change without rewriting the raw file. Production draft and final measurements live beside the local render packages. Resources from unrelated prior jobs were unavailable.

## Next iteration candidates

1. Add reviewed word-to-caption grouping, transcript selections, and an alt-caption editing diff.
2. Add per-shot privacy masks with tracked redaction and a protected-motion interval editor.
3. Extend per-shot speed changes to validated ramps and add a neutral interchange format for external editors.
4. Add reproducible offline browser and FFmpeg provisioning with a sandboxed media worker and cache quotas.
5. Benchmark full-length device and gym footage, playback on target phones, and compare independently scored cuts over multiple real projects.

## Acceptance run

Nine automated tests passed with the real Chrome renderer and a locally verified Whisper model enabled. The end-to-end fixture exercised valid source windows, an Android-style frame, authored captions, draft reuse, recovery after invalid intake, a blocked unreviewed delivery, and a technically valid full-resolution candidate. Separate checks exercised a clean LinkedIn export with mixed dialogue and music and deliberately rejected a black, frozen fixture carrying an unexpected title tag. The production runs checked two 1080 × 1920 candidates and one 1920 × 1080 candidate, with exact frame counts and independent sampled visual review. The public checkout contains the reusable example and tests. Actual production assets and review packets are maintained locally.
