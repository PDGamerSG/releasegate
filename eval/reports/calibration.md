# Evaluation run: calibration split

SYNTHETIC. Projects GAMMA, EPSILON; run at 2026-12-06 08:52 UTC.

- Cases: 18; scored against a frozen answer key: 18
- Decisions: blocked 6, needs_human 7, ready 3, ready_partial 2
- Decided without a person: 61.1%
- Citation accuracy: 100.0% of 1501 checked citations
- Latency per case: p50 3050 ms, p95 8566 ms; model cost USD 0.0000

## Against the answer keys

- Decision accuracy: 72.2% of 18
- False readies: 0
- Hand-off to the right role: 100.0%
- Release date error: n/a days mean over 0 cases

## Cases

| Case | Decision | Key | Failing | Unresolved | Hand-off | Citations |
|---|---|---|---|---|---|---|
| [GAMMA/ATS-G1](calibration/GAMMA/ATS-G1.json) | blocked ✓ | blocked | R6 | - | engineer_of_record, owner_representative | 96/96 |
| [GAMMA/GEN-G1](calibration/GAMMA/GEN-G1.json) | needs_human ✓ | needs_human | - | R2, R3, R4, R5, R6, R10 | document_controller, document_controller, document_controller, document_controller, document_controller, document_controller, document_controller | 8/8 |
| [GAMMA/SWGR-G1](calibration/GAMMA/SWGR-G1.json) | ready ✓ | ready | - | - | - | 127/127 |
| [GAMMA/UPS-G1](calibration/GAMMA/UPS-G1.json) | ready ✓ | ready | - | - | - | 107/107 |
| [GAMMA/XFMR-G1](calibration/GAMMA/XFMR-G1.json) | blocked ✓ | blocked | R6 | - | owner_representative | 94/94 |
| [EPSILON/ATS-E108](calibration/EPSILON/ATS-E108.json) | needs_human ✓ | needs_human | - | R10 | supplier | 67/67 |
| [EPSILON/GEN-E105](calibration/EPSILON/GEN-E105.json) | needs_human ✗ | ready | - | R5 | document_controller, document_controller | 95/95 |
| [EPSILON/GEN-E106](calibration/EPSILON/GEN-E106.json) | needs_human ✗ | ready | - | R5 | document_controller | 91/91 |
| [EPSILON/SWBD-E103](calibration/EPSILON/SWBD-E103.json) | blocked ✓ | blocked | R3, R4 | R2, R10 | supplier, engineer_of_record, engineer_of_record, document_controller | 92/92 |
| [EPSILON/SWBD-E112](calibration/EPSILON/SWBD-E112.json) | needs_human ✓ | needs_human | - | R2, R3, R4, R5, R6, R10 | document_controller, document_controller, document_controller, document_controller, document_controller, document_controller, document_controller | 9/9 |
| [EPSILON/SWGR-E101](calibration/EPSILON/SWGR-E101.json) | blocked ✗ | ready | R4 | R2, R3, R5 | engineer_of_record, document_controller, document_controller, document_controller, document_controller, document_controller, document_controller, document_controller, document_controller, document_controller, document_controller, document_controller, document_controller | 107/107 |
| [EPSILON/SWGR-E102](calibration/EPSILON/SWGR-E102.json) | ready_partial ✓ | ready_partial | - | - | - | 120/120 |
| [EPSILON/SWGR-E110](calibration/EPSILON/SWGR-E110.json) | blocked ✓ | blocked | R7 | - | engineer_of_record | 111/111 |
| [EPSILON/UPS-E107](calibration/EPSILON/UPS-E107.json) | ready ✓ | ready | - | - | - | 79/79 |
| [EPSILON/UPS-E111](calibration/EPSILON/UPS-E111.json) | needs_human ✗ | blocked | - | R2, R3, R4, R5, R6, R10 | engineer_of_record, document_controller, document_controller, document_controller, document_controller, document_controller, document_controller | 10/10 |
| [EPSILON/XFMR-E104](calibration/EPSILON/XFMR-E104.json) | ready_partial ✓ | ready_partial | - | - | - | 106/106 |
| [EPSILON/XFMR-E109](calibration/EPSILON/XFMR-E109.json) | needs_human ✗ | ready | - | R5, R6, R10 | document_controller, document_controller, document_controller, engineer_of_record, document_controller | 79/79 |
| [EPSILON/XFMR-E113](calibration/EPSILON/XFMR-E113.json) | blocked ✓ | blocked | R5 | - | engineer_of_record, buyer, document_controller, document_controller | 103/103 |

## Decisions that differ from the key

- [EPSILON/GEN-E105](calibration/EPSILON/GEN-E105.json): returned needs_human, key ready
- [EPSILON/GEN-E106](calibration/EPSILON/GEN-E106.json): returned needs_human, key ready
- [EPSILON/SWGR-E101](calibration/EPSILON/SWGR-E101.json): returned blocked, key ready
- [EPSILON/UPS-E111](calibration/EPSILON/UPS-E111.json): returned needs_human, key blocked
- [EPSILON/XFMR-E109](calibration/EPSILON/XFMR-E109.json): returned needs_human, key ready
