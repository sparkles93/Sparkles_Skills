# Security assessment and required controls

Status: preliminary public-source design review, not a penetration test or a verified dependency audit. No upstream code was installed or executed and no release or model digest has been qualified. Initial disposition: SYNTHETIC_ONLY.

## Evidence reviewed

- [Upstream repository](https://github.com/maziyarpanahi/openmed): local-first NLP/de-identification, Apache-2.0 SDK and multiple runtimes.
- [Security policy](https://github.com/maziyarpanahi/openmed/security): private reporting of redaction defects and supply-chain issues.
- [Threat model](https://github.com/maziyarpanahi/openmed/blob/master/docs/security/threat-model.md): residual linkage risk, hostile input, artifact leakage and model-code boundary; upstream permits certain publisher-scoped custom model code. Sparkles policy prohibits that path.
- [Dependency policy](https://github.com/maziyarpanahi/openmed/blob/master/docs/security/dependency-policy.md): documented audit gates and time-limited exceptions. Documentation is not evidence of the resolved deployment's status.
- [Advisories](https://github.com/maziyarpanahi/openmed/security/advisories): retrieved public page showed no published advisories; this is not a clean bill of health and must be rechecked against the exact selected version.
- [FAQ](https://github.com/maziyarpanahi/openmed/blob/master/docs/faq.md): model licensing is separately governed.

## Threat and control register

| Risk | Priority | Required control and evidence |
|---|---|---|
| Missed identifiers or linkage via rare attributes | Critical | Independent synthetic gold labels, locale-specific detectors, residual leakage check, human disclosure approval and explicit quasi-identifier assessment. |
| Supply-chain compromise or executable checkpoints | Critical | Reviewed immutable package/model revisions, SHA-256 verification, per-artifact license, SBOM, vulnerability scans, no custom remote code or unsafe deserialization. |
| Inference or errors send data to a network destination | Critical | OS/container deny-egress, offline backend settings, no inherited tokens, instrumented negative tests including errors and cache misses. Environment variables alone are insufficient. |
| Logs, traces, backups, crash reports, clipboard or temp files expose data | High | Suppress payloads, restrict storage and backups, disable external crash reporting, inspect synthetic sentinel across all artifacts. |
| Document prompt injection or malicious parser input | High | Data/instruction separation, no shell/agent execution from text, strict format allowlist and bounded parsing, hostile-input regression tests. |
| Cross-tenant or cross-user leakage | High | Isolated worker/cache, scoped identity, separate storage, reset state and test concurrent isolation. |
| Surrogate mapping or weak hash enables linkage | High | Irreversible masking default; no maps or deterministic identifiers in exported material. Separate approved key custody if reversible pseudonymization is necessary. |
| Model output interpreted as clinical decision | High | Evidence/uncertainty schema, independent domain validation, human review; no automatic diagnosis or treatment. |
| Public or remotely callable service exposes raw records | Critical | Disabled by default, separate authorization and threat review; TLS, least privilege, explicit network boundary, rate limits and audit. |

## Provisioning checklist

Record upstream source commit, package version and lock digest; model repository and immutable revision, SHA-256 per file and license; runtime OS, dependency inventory, SBOM and scanner timestamp; independently reviewed adapter commit; signer/reviewer and expiry for any approved exceptions. Verify exact artifacts before loading, after promotion, and when cache contents change. Scan final runtime and container, not just top-level requirements. No downloads in inference process. Use local cache read-only, unprivileged process, restricted filesystem and resource bounds. Do not downgrade vulnerable dependencies to fix installation.

## Data governance

Keep raw text, clinical facts and re-identification material sensitive throughout. Do not treat de-identification, masking or HIPAA-oriented profiles as proof of Australian Privacy Act compliance or authorization to export. Determine applicable jurisdiction, purpose, permissions, retention, privacy impact, and clinical/regulatory obligations with the responsible organization. No patient data in public issues, CI, repository history, telemetry, cloud prompts or examples. Test with generated data only until an authorized controlled validation protocol exists.

Report suspected upstream privacy bypasses privately following its security policy using only synthetic evidence. Do not publish actionable findings before coordinated disclosure.
