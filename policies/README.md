# Project release policies

One YAML file per project, loaded by `releasegate_core.policy.load_policy`. The schema is the `Policy` model in [`packages/core/src/releasegate_core/policy.py`](../packages/core/src/releasegate_core/policy.py); unknown keys are rejected and every error names the file and line.

| Section | What it controls | Rule |
|---|---|---|
| `notes` | Which review-note categories and keywords block release, and who may close a blocking note | R4 |
| `approvals` | Roles that must approve each package type and OFCI packages; whether For Record Only permits release | R3, R6 |
| `commercial` | Whether a confirmed price or deposit is required | R8 |
| `early_release` | Whether early or partial release is allowed, and who may authorize it | R9 |
| `configuration` | Per-type overrides of which catalog attributes are release-critical | R5 |
| `window` | Site buffer, default transit (an assumption), review cycle, week-type handling and the factory and site calendars | `compute_release_window` |
| `priority` | Cost of delay per day, overall and per package | `rank_release_priority` |
| `confidence` | OCR and decision confidence floors | Confidence model |
| `precedence` | Contract order of precedence, highest first | `resolve_controlling_records` |

Defaults are always the safe choice. A note whose category cannot be decided blocks; For Record Only does not permit release; and a quote that does not say calendar or working weeks needs a human unless `week_type_when_unstated` opts into an assumption, which is then cited as one.

Every project here is **synthetic**. Alpha, Beta and Gamma differ on purpose so that the rules are exercised under more than one policy. Delta, Epsilon and Zeta hold the adversarial case catalog and share one baseline policy, so each case has the outcome SPEC §18 gives it.
