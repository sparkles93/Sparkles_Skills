# Sparkles_Skills
A place for all to learn from an Enterprise Architect with over a decades experience. 

## Available skills

- [Agent release management](skills/agent-release-management/SKILL.md): Prepare, review, approve, and verify a release without bypassing gates or duplicating a deployment.

- [Sparkles MedGuard](skills/sparkles-medguard/SKILL.md): Design and review local-first clinical NLP and sensitive-text privacy boundaries with fail-closed security and synthetic-only defaults.

## Roadmap

This is a public home for developer skills, small reference implementations, and lessons from building dependable AI workflows for Queensland businesses.

The first examples are planned to cover:

- **Source-linked reporting:** Turn site records into a draft report and show where each key figure came from.
- **Conflicting inputs:** Flag disagreements and leave unresolved figures for a person to review rather than guessing.
- **Human sign-off:** Make it clear what an agent can draft and what someone must approve before it goes out.

Examples will use synthetic data. Client records, proprietary code, and private app repositories will stay private.

## Sparkles Studio

Sparkles Studio turns a creative brief and local recordings into an editable video project, a reviewable draft, and a finished export after independent review. It uses local HyperFrames, FFmpeg and optional Whisper transcription. Start with the [setup guide](docs/video-studio/setup.md).

Open this repository in Codex and give it one request:

> Use $video-production to make a 20-second Instagram Reel from the local recording and brand profile I provided. Show one complete interaction, keep the real UI legible, and give me the draft, editable source, and quality report.

Codex turns that request into a creative brief and timeline, then runs the deterministic stages. Use [CLI and workflow](docs/video-studio/workflow.md) to run individual steps or resume a project. The [fictional workflow example](examples/video/README.md) runs with public-safe material.
