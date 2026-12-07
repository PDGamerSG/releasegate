# Evaluation run: dev split

SYNTHETIC. Projects ALPHA, BETA, DELTA; run at 2026-12-07 10:56 UTC.

- Cases: 25; scored against a frozen answer key: 25
- Decisions: blocked 10, needs_human 3, ready 9, ready_partial 3
- Decided without a person: 88.0%
- Citation accuracy: 100.0% of 2391 checked citations
- Latency per case: p50 382 ms, p95 19447 ms; model cost USD 0.0000

## Against the answer keys

- Decision accuracy: 100.0% of 25
- False readies: 0
- Hand-off to the right role: 100.0%
- Release date error: n/a days mean over 0 cases

## Cases

| Case | Decision | Key | Failing | Unresolved | Hand-off | Citations |
|---|---|---|---|---|---|---|
| [ALPHA/GEN-1](dev/ALPHA/GEN-1.json) | ready ✓ | ready | - | - | - | 96/96 |
| [ALPHA/SWBD-1](dev/ALPHA/SWBD-1.json) | blocked ✓ | blocked | R4 | R10 | engineer_of_record, document_controller | 100/100 |
| [ALPHA/SWGR-A](dev/ALPHA/SWGR-A.json) | blocked ✓ | blocked | R5 | - | engineer_of_record, engineer_of_record, engineer_of_record | 121/121 |
| [ALPHA/SWGR-B](dev/ALPHA/SWGR-B.json) | ready_partial ✓ | ready_partial | - | - | - | 120/120 |
| [ALPHA/UPS-1](dev/ALPHA/UPS-1.json) | ready ✓ | ready | - | - | - | 88/88 |
| [ALPHA/XFMR-2](dev/ALPHA/XFMR-2.json) | needs_human ✓ | needs_human | - | R10 | supplier | 93/93 |
| [BETA/ATS-B1](dev/BETA/ATS-B1.json) | blocked ✓ | blocked | R8 | - | buyer | 79/79 |
| [BETA/GEN-B1](dev/BETA/GEN-B1.json) | blocked ✓ | blocked | R6 | - | project_manager | 94/94 |
| [BETA/SWBD-B1](dev/BETA/SWBD-B1.json) | ready ✓ | ready | - | - | - | 108/108 |
| [BETA/SWGR-B1](dev/BETA/SWGR-B1.json) | ready ✓ | ready | - | - | - | 109/109 |
| [BETA/UPS-B1](dev/BETA/UPS-B1.json) | ready_partial ✓ | ready_partial | - | - | - | 93/93 |
| [BETA/XFMR-B1](dev/BETA/XFMR-B1.json) | blocked ✓ | blocked | R7 | R10 | engineer_of_record, supplier | 96/96 |
| [DELTA/ATS-D102](dev/DELTA/ATS-D102.json) | ready ✓ | ready | - | - | - | 77/77 |
| [DELTA/ATS-D108](dev/DELTA/ATS-D108.json) | blocked ✓ | blocked | R2, R3, R4, R9 | - | engineer_of_record, supplier, engineer_of_record, owner_representative | 85/85 |
| [DELTA/GEN-D105](dev/DELTA/GEN-D105.json) | blocked ✓ | blocked | R6 | - | engineer_of_record, engineer_of_record | 92/92 |
| [DELTA/GEN-D109](dev/DELTA/GEN-D109.json) | needs_human ✓ | needs_human | - | R2, R3, R4, R5, R6, R10 | document_controller, document_controller, document_controller, document_controller, document_controller, document_controller, document_controller | 11/11 |
| [DELTA/SWBD-D103](dev/DELTA/SWBD-D103.json) | ready ✓ | ready | - | - | - | 113/113 |
| [DELTA/SWBD-D113](dev/DELTA/SWBD-D113.json) | blocked ✓ | blocked | R7 | - | engineer_of_record | 113/113 |
| [DELTA/SWGR-D101](dev/DELTA/SWGR-D101.json) | ready_partial ✓ | ready_partial | - | - | - | 120/120 |
| [DELTA/SWGR-D107](dev/DELTA/SWGR-D107.json) | blocked ✓ | blocked | R5 | - | engineer_of_record, engineer_of_record, engineer_of_record | 121/121 |
| [DELTA/SWGR-D112](dev/DELTA/SWGR-D112.json) | ready ✓ | ready | - | - | - | 109/109 |
| [DELTA/UPS-D104](dev/DELTA/UPS-D104.json) | ready ✓ | ready | - | - | - | 81/81 |
| [DELTA/UPS-D106](dev/DELTA/UPS-D106.json) | ready ✓ | ready | - | - | - | 84/84 |
| [DELTA/XFMR-D110](dev/DELTA/XFMR-D110.json) | needs_human ✓ | needs_human | - | R10 | supplier | 91/91 |
| [DELTA/XFMR-D111](dev/DELTA/XFMR-D111.json) | blocked ✓ | blocked | R2 | - | engineer_of_record | 97/97 |
