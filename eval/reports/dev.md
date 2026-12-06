# Evaluation run: dev split

SYNTHETIC. Projects ALPHA, BETA, DELTA; run at 2026-12-06 08:22 UTC.

- Cases: 25; scored against a frozen answer key: 0
- Decisions: blocked 12, needs_human 3, ready 8, ready_partial 2
- Decided without a person: 88.0%
- Citation accuracy: 100.0% of 2333 checked citations
- Latency per case: p50 364 ms, p95 5570 ms; model cost USD 0.0000

No case has a frozen answer key yet, so decision accuracy and false readies are not scored. Keys are written by someone who did not write the rules (`eval/README.md`).

## Cases

| Case | Decision | Key | Failing | Unresolved | Hand-off | Citations |
|---|---|---|---|---|---|---|
| [ALPHA/GEN-1](dev/ALPHA/GEN-1.json) | ready | no key | - | - | - | 94/94 |
| [ALPHA/SWBD-1](dev/ALPHA/SWBD-1.json) | blocked | no key | R4 | R10 | engineer_of_record, document_controller | 98/98 |
| [ALPHA/SWGR-A](dev/ALPHA/SWGR-A.json) | blocked | no key | R5 | - | engineer_of_record, engineer_of_record, engineer_of_record | 119/119 |
| [ALPHA/SWGR-B](dev/ALPHA/SWGR-B.json) | ready_partial | no key | - | - | - | 118/118 |
| [ALPHA/UPS-1](dev/ALPHA/UPS-1.json) | ready | no key | - | - | - | 86/86 |
| [ALPHA/XFMR-2](dev/ALPHA/XFMR-2.json) | needs_human | no key | - | R10 | supplier | 88/88 |
| [BETA/ATS-B1](dev/BETA/ATS-B1.json) | blocked | no key | R8 | - | buyer | 77/77 |
| [BETA/GEN-B1](dev/BETA/GEN-B1.json) | blocked | no key | R6 | - | project_manager | 92/92 |
| [BETA/SWBD-B1](dev/BETA/SWBD-B1.json) | ready | no key | - | - | - | 106/106 |
| [BETA/SWGR-B1](dev/BETA/SWGR-B1.json) | blocked | no key | R4 | - | engineer_of_record, engineer_of_record | 107/107 |
| [BETA/UPS-B1](dev/BETA/UPS-B1.json) | blocked | no key | R4 | - | engineer_of_record | 90/90 |
| [BETA/XFMR-B1](dev/BETA/XFMR-B1.json) | blocked | no key | R7 | R10 | engineer_of_record, supplier | 92/92 |
| [DELTA/ATS-D102](dev/DELTA/ATS-D102.json) | ready | no key | - | - | - | 75/75 |
| [DELTA/ATS-D108](dev/DELTA/ATS-D108.json) | blocked | no key | R2, R3, R4, R9 | - | engineer_of_record, supplier, engineer_of_record, owner_representative | 83/83 |
| [DELTA/GEN-D105](dev/DELTA/GEN-D105.json) | blocked | no key | R6 | - | engineer_of_record, engineer_of_record | 90/90 |
| [DELTA/GEN-D109](dev/DELTA/GEN-D109.json) | needs_human | no key | - | R2, R3, R4, R5, R6, R10 | document_controller, document_controller, document_controller, document_controller, document_controller, document_controller, document_controller | 9/9 |
| [DELTA/SWBD-D103](dev/DELTA/SWBD-D103.json) | ready | no key | - | - | - | 111/111 |
| [DELTA/SWBD-D113](dev/DELTA/SWBD-D113.json) | blocked | no key | R7 | - | engineer_of_record | 111/111 |
| [DELTA/SWGR-D101](dev/DELTA/SWGR-D101.json) | ready_partial | no key | - | - | - | 118/118 |
| [DELTA/SWGR-D107](dev/DELTA/SWGR-D107.json) | blocked | no key | R5 | - | engineer_of_record, engineer_of_record, engineer_of_record | 119/119 |
| [DELTA/SWGR-D112](dev/DELTA/SWGR-D112.json) | ready | no key | - | - | - | 107/107 |
| [DELTA/UPS-D104](dev/DELTA/UPS-D104.json) | ready | no key | - | - | - | 79/79 |
| [DELTA/UPS-D106](dev/DELTA/UPS-D106.json) | ready | no key | - | - | - | 82/82 |
| [DELTA/XFMR-D110](dev/DELTA/XFMR-D110.json) | needs_human | no key | - | R10 | supplier | 87/87 |
| [DELTA/XFMR-D111](dev/DELTA/XFMR-D111.json) | blocked | no key | R2 | - | engineer_of_record | 95/95 |
