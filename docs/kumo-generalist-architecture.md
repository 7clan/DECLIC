# Kumo → DÉCLIC: generalist AI foundation

## Objective

Build an independently testable AI system that can understand, reason about, create, inspect and revise work across subjects and modalities. Kumo is the teacher/proposer when its local model is available; it is not the student being fine-tuned. A separate student learns from accepted examples. Deterministic and domain-specialist verifiers decide whether outputs satisfy explicit constraints.

This is a research architecture, not a claim that the current model is a general intelligence.

## Non-negotiable system boundaries

1. **Teacher/proposer:** Kumo proposes explanations, decompositions, scene graphs, candidate solutions and repair plans. Teacher output is untrusted.
2. **Evidence layer:** retain source passages, page/region references, units, assumptions, image crops, and provenance. Distinguish source facts from inference.
3. **Typed intermediate representation:** translate requests into a task graph with entities, relationships, units, constraints, operations, dependencies and expected outputs. Do not let free-form prose become executable code.
4. **Tool and specialist layer:** route tasks to math, code, PDF/OCR, image, physics, geometry, simulation and other subject tools. A domain plugin owns its own schema and verifier.
5. **Verification layer:** check schema, numeric invariants, source grounding, geometry, topology, behavior, cross-view consistency and execution evidence. A language model judging its own answer is not sufficient.
6. **Student model:** train a separate checkpoint on accepted examples, including correction traces and counterexamples. Keep the base model, adapter, dataset and evaluation report versioned.
7. **Blind evaluation:** preserve test examples by source, template, object family and concept. Never use holdout results for prompt tuning, checkpoint selection or training.

## General task lifecycle

```text
Request + files + images
        ↓
Task classification and evidence extraction
        ↓
Typed task graph + explicit constraints + uncertainty
        ↓
Teacher proposes plan / explanation / artifact
        ↓
Specialist tools execute and render
        ↓
Independent validators inspect evidence
        ↓
Critique identifies localized violations
        ↓
Scoped repair (only affected graph nodes)
        ↓
Re-validate → accept, reject, or ask for missing evidence
        ↓
Store provenance + outcome for student training
```

A failed verification must not be converted into a confident explanation. If the source is ambiguous or a validator cannot decide, preserve that uncertainty and request review.

## 3D capability pipeline

The structural 3D experiments on `experiment/structural-3d-refinement` contain substantially more advanced work than the compact Studio primitive renderer. They should be reused as a source of tested designs, not blindly merged into this branch.

The intended pipeline is:

1. **Source understanding:** read PDF pages, diagrams and captions; extract source-backed systems and components.
2. **Bill of materials / functional blueprint:** identify physical parts, their functions, source basis and functional connections.
3. **Scene graph:** separate functional relationships from transform-parent relationships; require unique IDs and acyclic spatial dependencies.
4. **Geometry construction:** use meaningful primitives, profiles or meshes; record assumptions and distinguish schematic parts from source-supported parts.
5. **Anchors and assembly:** attach by actual anchors or geometry, not guessed visual proximity. Keep joints and transform hierarchy distinct.
6. **Behavior and kinematics:** express motion as typed state, constraints and bounded mathematical expressions. A successful animation is not proof of physical correctness.
7. **Rendering and inspection:** render multiple views and motion phases; inspect actual geometry, part counts, endpoints and visibility.
8. **Critique and scoped repair:** patch only the affected declaration, geometry, anchor, behavior or motion component, then rerun the relevant audits.

Useful existing modules in the structural experiment include `app/structural_scene3d.py`, `app/physical_behavior.py`, `app/mechanism_compiler.py`, `app/spatial_interfaces.py`, `app/endpoint_consistency.py`, `app/causal_diagnostics.py`, and `scripts/structural_3d_audit.py`. Their contracts explicitly distinguish representation checks from scientific truth. Port them in dependency-aware slices with tests; do not copy the whole divergent branch or change that branch.

Generated code must never execute in the application process or a context holding credentials. Keep rendering in a disposable, restricted worker with no network, filesystem, tokens or cookies; enforce time and memory limits and test adversarial inputs before enabling it.

## Generalizing beyond beams

The current 360-example corpus is a narrow pipeline smoke test for simply-supported beam reactions. It is not evidence of general subject understanding. Future datasets must be stratified by domain and task, not generated by varying only numeric beam parameters.

Initial capability families:

- Mathematics and physics: symbolic/numeric reasoning, units, conservation laws and independently computed answers.
- Biology and chemistry: source-grounded concept explanations, structures, processes and safe bounded calculations.
- Software: code generation, tests, static analysis, execution in a sandbox and repair.
- Documents and diagrams: page/region grounding, OCR uncertainty, table/figure relations and citations.
- 3D: text-to-scene, image/PDF-to-scene, assembly, geometry inspection, motion and revision.

Each family needs a specialist validator. The shared core should manage task graphs, evidence, uncertainty, tool selection, repair history and evaluation—not pretend that one generic score verifies every discipline.

## Evaluation standard

Track each capability separately. At minimum report:

- **Understanding:** entity/attribute/relationship precision and recall; source-grounded answer accuracy; page/region citation correctness.
- **Reasoning:** exact answer accuracy, numeric tolerance, unit correctness, invariant residuals and reasoning-step validity.
- **3D generation:** executability, geometric fidelity, topology, explicit constraint satisfaction, multi-view semantic alignment, component coverage and part-level structure.
- **3D behavior:** joint closure, endpoint residuals, constraint violations over sampled phases, repeatability and motion continuity.
- **Creation quality:** requirement coverage, completeness, editability, and expert review where automatic checks cannot establish correctness.
- **Reliability:** calibration, abstention quality, contradiction rate, repair success, regressions and performance by domain.

For 3D, use public benchmark designs such as P3D-Bench for parametric text/image/assembly generation, Eval3D for interpretable multi-view asset evaluation, and 3DVerifierBench-style tests for evidence-grounded verification. Do not treat one benchmark as a universal 3D score.

## Training strategy and the phrase "from scratch"

The present SmolLM2 experiment is supervised fine-tuning of a pretrained student using LoRA. It is useful to validate the dataset, trainer, artifact and blind-evaluation pipeline; it is not pretraining from random initialization and it is not Kumo teaching yet.

Recommended sequence:

1. Prove reproducible fine-tuning and compare base vs adapter on untouched holdout.
2. Connect local Kumo and capture its proposed worked examples, with provenance and deterministic/specialist verification.
3. Build diverse, source-licensed, expert-reviewed datasets and hard negatives across the capability matrix.
4. Train the separate student on accepted examples; retain failed proposals as rejection/repair supervision only when their labels are trustworthy.
5. Add preference optimization only after collecting reliable pairwise preferences and defining domain-specific reward checks.
6. Run transfer tests on unseen sources, templates, objects and domains.
7. If "from scratch" remains a goal, separately train a small research model from random initialization with a documented tokenizer, architecture, data budget, compute budget and scaling baseline. Do not confuse this experiment with the pretrained-student path.

## Acceptance gates

- No model output is considered correct solely because it is valid JSON or renders.
- No teacher-generated label enters training without provenance and an appropriate independent check.
- No holdout data is used for tuning or checkpoint selection.
- No 3D artifact is called physically accurate without domain-specific validation.
- Every training run records base model revision, tokenizer, data hashes, split manifest, code revision, hyperparameters, metrics and artifacts.
- Every integration from another branch is ported selectively, tested on this branch, and never merged without explicit owner approval.
