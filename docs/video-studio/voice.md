# Voice Studio (experimental local adapter)

This extends the existing Sparkles Studio pipeline rather than replacing its mixer or renderer. It is a reference-conditioned voice clone, not model training. No voice assets belong in Git. Use FileVault (or an encrypted volume), private local permissions and a dedicated environment; file permissions alone are not encryption. Never place private media under public source paths. The engine is offline by configuration, not a security sandbox.

## Dependency gate

Review the source, dependency lock, package provenance and exact model checkpoint license and hashes before installation. Use an isolated Python 3.11+ virtual environment on Apple Silicon, with audited versions of mlx-audio, numpy and soundfile plus FFmpeg. No automatic installer, network model loading or remote code trust is intended. Record package and model revisions locally. Do not mark a model approved until reviewed.

Upstream references: https://github.com/Neywa-Labs/mlx-audio/blob/main/docs/guides/voice-cloning.md and https://github.com/QwenLM/Qwen3-TTS and https://github.com/resemble-ai/chatterbox. Candidate Qwen base checkpoints: 0.6B and 1.7B. MLX Chatterbox is an alternative adapter to benchmark, not a verified fallback. API compatibility, model checkpoint license, real-time factor and accent similarity require on-device testing. Do not use CustomVoice as a clone model.

## Workflow

Run from repo root. First record a clean 5-15 second sample in your natural voice, with an exact matching transcript. Additional samples may be tested as separate versioned profiles. Keep files private. Example:

    python tools/video/voice_studio.py enroll --profile founder-v1 --reference ~/private/reference.m4a --transcript ~/private/reference.txt --consent
    python tools/video/voice_studio.py validate --cues ~/private/cues.json
    python tools/video/voice_studio.py render --profile founder-v1 --cues ~/private/cues.json --model ~/private/models/qwen-base --model-approved --output ~/private/voice-run-1
    python tools/video/voice_studio.py attach --project /absolute/private/project --output ~/private/voice-run-1

The cues use output timeline seconds, not unedited source seconds. The agent must inspect footage and author cue evidence using footage-analysis and voice-production skills. Use the sample cue structure under examples/video, copying it to a private path first. Short cues fit better; avoid overlapping intervals, avoid reading personal metrics and leave transition gaps empty. Render attempts fail rather than cut off an overlong cue; at most 12% time compression is allowed. Voice synthesis loads one model per run and generates cues sequentially. The output includes a full-duration mono WAV, approximate cue-level SRT and measurements. Caption timing is not independently aligned. Word alignment (e.g. WhisperX) is a future verified integration, not implemented here.

Attach writes candidate manifest/timeline files, not the originals. Inspect the patch, compare to project inputs and copy both into the project only if correct. Run existing Studio preview, review and render stages. Studio handles music ducking and mastering; do not double-normalize. Check voice likeness, pronunciation, intelligibility, silent gaps, caption sync, footage grounding and privacy in the actual draft. No publication without explicit approval. Disclose synthetic narration as appropriate.

## Acceptance gates

- Unit tests: python -m unittest discover -s tests/video -p test_voice_studio.py
- Test each approved model locally with several consented references; record latency, peak memory and failures.
- Compare recordings blindly with owner feedback; reject unnatural accent or identity drift.
- Test timing failures, no-overlap, consent refusal, captions, asset privacy, and independent Studio final review.
- No automatic publishing, no automatic training, no voice weights or recordings in Git.
