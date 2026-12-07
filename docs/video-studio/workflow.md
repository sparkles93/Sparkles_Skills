# CLI and production workflow

Run commands from the repo root, using `tools/video/studio` wherever the examples say `studio`. Use `--help` for flags. Every CLI invocation returns JSON. Structured failures go to standard error. Each project keeps its execution events in `execution.json`.

| Stage | Command or file | Result |
|---|---|---|
| Environment | `studio doctor` | Local tool versions, architecture, Chrome readiness and workspace capacity |
| Intake | `studio create --project demo --brief brief.md --brand example --platform instagram --template product-reveal --duration 18 --author producer --input recording=/absolute/clip.mov` | Starts production, creative and timeline JSON with a local copy of the brief |
| Analysis | `studio inspect-sources --project demo --proxy` | SHA-256 cache paths, source summary, optional previews |
| Single source | `studio analyse --input /absolute/clip.mov --model /absolute/model.bin --language en --cpu` | Full decode, scene and motion signals, reference frames, audio characteristics and optional word records |
| Edit | `creative.json`, `timeline.json` | Claims, audience, selected ranges, captions, audio and motion decisions |
| Draft | `studio preview --project demo` | Approximately half-size MP4 with even pixel dimensions, native and export checks, cover and sampled transition frames |
| Independent review | `studio review --project demo` | SHA-bound creative review request. A reviewer returns a completed copy with `--evidence /absolute/review.json` |
| Master | `studio render --project demo` | Full-size, technically verified render, following an approved draft |
| Final sign-off | `studio review --project demo --final` | Full-resolution review request. Submit it with `--final --evidence /absolute/final-review.json` |
| Variants | `studio preview --project demo --platform linkedin`, then review and `studio export --project demo --platform linkedin` | Recompose for the target ratio and verify the new render. Keep platform, `--clean` and CRF consistent across commands |
| Recovery | `studio resume --project demo` | Reuse a valid render, make the missing draft, request review, or render the approved version |

An operator can render with `--candidate` to inspect full resolution before sign-off. It carries a review-required status. Run `studio review --final` only after establishing the current draft. Submitting an approved final still requires verified draft evidence. The CLI checks digests and reviewer attribution. The reviewer's judgement and identity come from the review process.

## Timeline and edit model

Read the [schemas](../../tools/video/schemas/) and [worked example](../../examples/video/). Use seconds for all fields. Contiguous shots are quantized to the chosen frame clock. The required equality for a media shot is `(out − in) / speed = duration`. `crop` is a fraction of each edge after orientation handling. `fit: contain` preserves the entire cropped picture. `fit: cover` fills its composition slot and may trim the sides. Adjust cuts after watching protected movement and transitions. Constant speed per shot is supported.

For transcript-assisted cuts, use the returned word intervals to choose a source window and map each corrected caption to timeline seconds using `shot.start + (wordTime - shot.in) / shot.speed`. Group phrases into at most two lines, up to 42 characters per line. Move or trim captions if a cut removes words. Read marked low-confidence words against the audio. The local workflow separates word inference from editorial choices.

Audio tracks use the same window arithmetic. Assign `voice`, `music`, or `effects`. Supply original gains and optional fade lengths. Use `denoise: true` selectively to apply a high-pass and conservative FFT noise reduction. Audio for a shot is muted by default. An explicit shot gain enables it. An audible programme is normalised to -15 LUFS with -2 dBTP headroom before AAC encoding, then measured at export.

A finished package includes the video, composition, prepared media and mixed audio, manifest, creative brief, timeline, native and technical diagnostics, and cover. Authored captions also produce SRT. `--clean` makes a variant without caption burn-in. `creative.social_copy` adds optional post copy. The editable HTML package includes the same trimmed clips. The manifest continues to reference original local sources for future timeline edits.

A stale review, tampered source, failed decode or missing asset blocks delivery. An interrupted attempt leaves a version directory with diagnostic evidence and the last verified render remains reachable via the project render pointer. Run `resume` after addressing the reported issue. Large captures can be retried with `--workers 1`. Still shots and black are disallowed by default when the detectors find them. Deliberate holds can use `allow_freeze` or `allow_black` and require playback review.

## Platform presets

| Preset | Output | Default |
|---|---:|---:|
| Instagram, TikTok, Shorts | 1080 × 1920 | 30 fps |
| LinkedIn, portrait feed | 1080 × 1350 | 30 fps |
| Square | 1080 × 1080 | 30 fps |
| Landscape | 1920 × 1080 | 30 fps |

Use `--fps source` during intake to prefer the first video stream's measured rate with the preset floor. User-defined rational rates work on supported exports. Instagram holds a 30 fps Studio floor. TikTok and Shorts use conservative defaults. Shorts duration is limited to 180 seconds and LinkedIn desktop exports to a minimum of 3 seconds. Safe margins are editorial settings and should be verified against the current placement. These presets were checked against published [Meta Reels publishing guidance](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media/), [TikTok In-Feed guidance](https://ads.tiktok.com/resources/help/article/tiktok-auction-in-feed-ads?lang=en-GB-5), [YouTube Shorts guidance](https://support.google.com/youtube/answer/15424877?hl=en) and [LinkedIn video guidance](https://www.linkedin.com/help/linkedin/answer/a7494039). These are editing and manual delivery presets. Meta’s API also specifies a container edit-list constraint and a 128 kbps audio profile. API packaging and uploads are outside this local workflow.
