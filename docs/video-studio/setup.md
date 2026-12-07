# Local setup

The tested reference machine was macOS arm64 with Apple M3 Pro, 12 CPU cores, 18 GB unified memory, an 18-core Metal GPU and approximately 342 GiB available at discovery. The core uses Python's standard library. No API key is required.

| Component | Tested version | Purpose |
|---|---|---|
| Python | 3.14.8 | CLI and orchestration. Python 3.11+ is the compatibility target. |
| Node / npm | 26.10.0 / 11.19.1 | Install and run the pinned composition engine. HyperFrames requires Node 22.19+. |
| FFmpeg and FFprobe | 9.0.2, Homebrew arm64 | Analyse, preprocess, mix and validate. Requires libx264 and the standard filters in the decision inventory. |
| HyperFrames / GSAP | 0.10.17 / 3.15.1 | HTML compositions, timed motion, Chromium preview and MP4 rendering. |
| Chrome | Installed stable Chrome on macOS arm64 | Local headless capture. Use a patched browser. Its resolved version contributes to cache identity. |
| whisper.cpp | 1.9.6 | Optional local speech recognition. |

Install Python, Node, FFmpeg and Chrome using packages you trust. Homebrew is one option for macOS. For managed hosts use your version manager to match the tested versions. Package managers may serve newer builds. `doctor` reports installed versions and expected references. Studio's Node dependency graph is locked in `tools/video/package-lock.json`.

```sh
npm ci --ignore-scripts --no-audit --no-fund --prefix tools/video
tools/video/studio doctor
```

Chrome is mandatory for composition checks and renders. On a system with Chrome installed in a custom location, set `HYPERFRAMES_BROWSER_PATH` to the local binary before running Studio. Studio resolves that binary before rendering and passes it explicitly to the engine. Use single-worker rendering if memory is tight.

## Optional speech recognition

Install `whisper-cli` from [whisper.cpp v1.9.6](https://github.com/ggml-org/whisper.cpp/tree/v1.9.6), for example the Homebrew `whisper-cpp` formula when it supplies that version. Download the base English model only for English speech. For other languages provide an audited multilingual GGML model and the language code or `auto`.

```sh
mkdir -p .sparkles-studio/models
curl --fail --location \
  'https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1/ggml-base.en.bin' \
  -o .sparkles-studio/models/ggml-base.en.bin
printf '%s  %s\n' a03779c86df3323075f5e796cb2ce5029f00ec8869eee3fdfb897afe36c6d002 \
  .sparkles-studio/models/ggml-base.en.bin | shasum -a 256 -c -
tools/video/studio analyse --input /absolute/path/footage.mp4 \
  --model .sparkles-studio/models/ggml-base.en.bin --language en --cpu
```

The CPU option was marginally faster than the two alternative CPU or MPS measurements on one short macOS fixture. Benchmark representative clips before changing a hardware default.

## Codex and directories

Open the checkout as a Codex project. The `.agents/skills` entries point to the versioned skill folders. For a copied checkout without symlink support, install the complete descriptions in a project-visible skill directory and keep the repo and CLI accessible. [Codex skill discovery](https://developers.openai.com/blog/skills-agents-sdk)

Use the default ignored `.sparkles-studio/` or pass `--workspace /absolute/local/path` before the subcommand. `STUDIO_WORKSPACE` is the equivalent environment setting. Keep the workspace local and outside any sync folder for sensitive media.

```text
workspace/
  brands/        private JSON profiles and raster brand assets
  cache/         content-hashed local media analysis
  projects/      briefs, editable timelines, execution history, draft and final renders
  models/        optional locally verified weights
  hyperframes-cache/ and hyperframes-frames/   native execution caches
```

Brand IDs resolve to `workspace/brands/<id>.json` apart from the reserved public example. Copy the [example profile](../../examples/video/example-brand.json) to create a private one. Provide approved colours and optionally an approved local PNG, JPG or WebP logo. Use transparent PNG where appropriate. Keep raw sources outside Git. Studio references and hashes the originals and writes staged copies of only what the composition uses. Treat all generated media, transcripts and configs as locally private unless cleared for sharing.

## Acceptance commands

```sh
python3 -m unittest discover -s tests/video -v
STUDIO_TEST_RENDER=1 STUDIO_TEST_MODEL="$PWD/.sparkles-studio/models/ggml-base.en.bin" \
  python3 -m unittest discover -s tests/video -v
```
