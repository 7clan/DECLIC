# Learning platform expansion — acceptance ledger

This draft is separate from Studio PR #7 and does not change main. Use existing Actions secrets only in the job environment; no key values are printed or committed.

| Area | Implementation in this draft | Still open |
|---|---|---|
| Static lab | Linear prismatic beam FEM, multiple point loads, horizontal loads, couples, overhangs, pin/roller/fixed supports, self-weight, deflection, normal stress/strain, independent API and UI | Nonlinear materials, buckling, shear deformation, 2D frames/trusses, direct graphical modeling, formal validation; never structural safety/design certification |
| Voice | More conservative adaptive acoustic interruption and per-playback startup guard | True full duplex, streaming voice, natural quality comparison, noisy room/echo and real device acceptance, more languages and optional model installation |
| Quiz | Up to 30 requested in bounded batches; spread excerpts, report actual coverage/shortfalls; observed difficulty, missed-question retry with immutable original | Conceptual source reasoning beyond exact phrases, teacher rubric/open responses, handwriting, plagiarism/proctoring (privacy review), independent reviewer availability, item calibration |
| Adaptive learning | Per-course first-attempt evidence and simple spaced review dates, separate from statics heuristic | Concept-level subject mapping, semantic rubric, calibrated learning/forgetting models, educational efficacy study |
| Reading | Daily activity totals across authenticated devices; no claim of attention or comprehension | Durable event retry/idempotence, session boundaries, passive reading estimation, optional comprehension check-ins, empirical validation |

Acceptance gates: full regression; independent analytic beam benchmarks; real browser interaction with recording; live AI quiz across multiple sections with actual provider and source coverage; no synthetic success claims. Physical-device tests and educational research are separate, not replaceable by CI. No merge without review.

The UI proof video has no audio; voice acceptance must separately record actual app audio and test microphone input, without dubbed voiceover.

## Follow-up tranche (pending verification)
Account-scoped persistent reading-event outbox and idempotent server replay, session summaries and AI formative open response with exact-source rubric evidence. Browser acceptance now includes induced network failure, reload/recovery and genuine AI-generated question/feedback. These changes are not accepted until the workflow and video evidence pass; reading receipt times are not actual session start times, and stored AI feedback is advisory, not validated assessment.
