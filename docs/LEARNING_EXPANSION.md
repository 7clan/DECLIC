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

## Parallel follow-up (awaiting acceptance)
Added a general 2D pin-jointed truss editor and monotonic bilinear material response (not frame bending or cyclic plasticity); local photo transcription with editable text (printed fixture only, real handwriting unvalidated); source-page review priority with observed MCQ attempts and separately labeled AI rubric feedback (heuristic, not a calibrated concept graph); opt-in Vosk listening during narration and automatic interruption on recognized speech (not full-duplex model streaming). No new AI content gates. Real-device, actual handwritten samples, independently measured learning outcomes and acoustic echo tests remain external acceptance requirements. Do not merge without explicit user approval.

## Quality continuation (current integrated development branch)
The original 15-branch review prioritizes scientific correctness, generalizable simulation, provider reliability, responsiveness, natural speech, unfamiliar PDF diagrams, simpler controls and independent acceptance testing. The current branch retains the existing manual visual engines and introduces a single-request automatic choice across 2D, data-only 3D and procedural 3D when the experimental code engine is explicitly enabled. Default 2D behavior is unchanged. No AI reviewer, second inference, or new educational rejection gate is introduced. This is an implementation milestone, not a proven educational-quality improvement. Live unfamiliar-subject evidence and the wider voice/simulation/PDF/assessment roadmap remain open. Subagent-based visual refinement is a separate future experiment.
