# Architecture

```mermaid
flowchart LR
    B[Brief and local brand] --> C[Codex creative plan]
    S[Authorised footage] --> A[FFmpeg and optional Whisper]
    A --> H[Content hash cache]
    H --> C
    C --> E[Validated edit decision list]
    E --> F[Local HyperFrames composition]
    F --> D[Draft and technical report]
    D --> R[Independent creative review]
    R --> M[Full-resolution master]
    M --> V[Final review and delivery]
```

One agent makes editorial decisions through concise skills and JSON. The Python CLI validates and materialises those decisions. The HyperFrames adapter creates an offline HTML timeline, clips and seekable GSAP motion. FFmpeg handles source decode and staging, mix and mux, and full final validation. Editable output lives alongside motion, style and media files.

Source SHA-256 keys version the analysis and transcript cache. Transcript identity includes the source container digest, model digest, local recogniser binary, language and CPU/auto mode. A production digest keys validation and review to the brief, source digests, exact timeline and brand assets, export preset, renderer code, toolchain versions and caption option. Cached renders are reused after checking the MP4 and editable tree hashes. Atomic files and advisory locks protect concurrent local commands and eliminate partially published render pointers. The execution manifest records starts, completions and failures for recovery. Changes after rendering invalidate the affected digest and require current review.

Technical gates cover exact frame count, stream format, dimensions, duration, timebase continuity, full decode, track start/end alignment, true peak, loudness, black and freeze indicators, unexpected metadata, asset paths, caption spans and sampled native layout/motion checks. Visual privacy, subjective quality, perceptual sync and caption fidelity need independent playback. The separate review record binds which draft and master were evaluated.

## Scope and current limitations

- Full decode and 2 Hz visual samples narrow down candidate intervals. Scene, silence, repeated-frame and motion signals can propose false positives. The system does not semantically identify exercise repetitions or private information.
- Whisper words and confidence are approximate. The agent or editor groups, corrects and places captions. Speech and source content stay local.
- The device shell preserves recorded pixels and uses simple depth from shadow and lighting. The renderer supports static crop, mild grade, per-shot speed, animated layouts and cuts with optional entrance fades. Curved speed ramps, perspective tracking, dynamic redaction and editorial interchange formats are potential extensions.
- Project resumption reuses successful stages and verifies output hashes. An interrupted individual render starts a new attempt. Long jobs can require significant temporary disk for extracted source frames. Studio targets macOS first. Native batch and snapshot commands are available directly in pinned HyperFrames. The wrapper uses native checks and samples the actual exported file.
- The normal workflow is local and generated HTML uses a restrictive content policy. It uses the local operating-system process boundary and stock Chrome sandbox behavior. This is not a hostile media sandbox or a guarantee of system-level network isolation. Run unknown media with additional OS isolation, keep decoders patched, and avoid opening third-party HTML as a Studio project.
- FFmpeg checks timestamps, not perceptual A/V sync. The metadata gate covers container and stream tags plus chapters, not pixels, spoken names or in-bitstream steganography. Keep the review status truthful when playback is unavailable.
