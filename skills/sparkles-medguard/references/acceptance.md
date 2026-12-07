# Acceptance and release protocol

All examples and testing in this public repository must use fictional, generated data. These are required test specifications, not claims of executed tests. No production release is granted by this file.

## Minimum evidence suite

| Test | Required result |
|---|---|
| Fixture coverage | Annotated synthetic names, contact details, local IDs, dates, addresses and rare attribute combinations across intended locales. Include long text, Unicode, OCR-like noise and mixed-language material. |
| Direct identifier leakage | Zero known direct identifiers survive in the approved synthetic release corpus, with results broken down by identifier class; report corpus size, false positives and recall. Zero observed misses is not proof of zero future misses. |
| Quasi-identifier review | Evaluate combinations, rare attributes and external linkage; block unrestricted release unless independently approved. |
| Clinical extraction | Evaluate entity spans, negation, temporality, experiencer, uncertainty, false positives and omissions against annotated synthetic fixtures; require use-case-specific acceptance thresholds set by responsible reviewers. |
| Network isolation | Inference succeeds with verified local model and deny-egress; absent/corrupt model fails closed. No DNS/HTTP, telemetry or network fallback on normal/error paths. |
| Artifact integrity | Alter one model file, lock digest or manifest entry: runtime refuses to initialize. Reject unapproved checkpoint/code format. |
| Input handling | Oversized, malformed, unsupported or instruction-bearing inputs cannot execute instructions or trigger unapproved tools; bounded failure quarantines instead of returning input. |
| Side channel | Synthetic sentinel absent from logs, traces, crash reports, cache, tmp, backups and response errors. |
| Isolation | Two independent users/jobs cannot observe one another's data or state, including concurrent failures. |
| Export gate | Default deny; missing authorization, validation or destination allowlist blocks all export. Schema rejects raw text or undeclared fields. |
| Dependency scanning | Exact final runtime and model provenance reviewed; no unresolved critical/high findings and no unapproved exceptions. |
| Performance | Record memory/latency on target platform, test timeouts/cancellation and verify failure behavior. |

## Evidence record (illustrative, not a passed run)

```json
{
  "status": "SYNTHETIC_ONLY",
  "adapter_commit": null,
  "upstream_commit": null,
  "dependency_lock_sha256": null,
  "model_revision": null,
  "model_manifest_sha256": null,
  "model_license_review": "pending",
  "policy_id": "irreversible-local-v1",
  "synthetic_suite": {"executed": false, "cases": 0},
  "dependency_scan": "pending",
  "egress_test": "pending",
  "artifact_test": "pending",
  "privacy_review": "pending",
  "export_authorized": false
}
```

Never put patient identifiers, source spans, patient-linked hashes, credentials or re-identification maps in this record. Missing or stale evidence blocks promotion. Record actual test results, independent reviewer, scope, deployment identity, allowed destinations, expiration and rollback plan in the organization's controlled release system. Any package, model, policy, platform or destination change invalidates relevant evidence and requires re-review.

## Example agent request

Use $sparkles-medguard to design a synthetic-only proof of concept for local de-identification and clinical entity extraction. Review a pinned OpenMed release without installing it, select one model, prepare its provenance manifest, propose an isolated adapter and synthetic acceptance suite. Do not load real data or enable network inference. Report blockers and actual evidence; stop before installation until the artifact review is approved.
