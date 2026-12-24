# 3D transfer investigation: evidence and remaining gaps

## Why this review exists

The goal is to carry DÉCLIC's more advanced structural 3D work into the Kumo/student architecture without assuming that a successful render means the scene is complete or physically correct.

Source branch reviewed: `experiment/structural-3d-refinement`. It remains untouched.

## Evidence reviewed

The structural workflow's 3 December 2026 run is [run 47010454507](https://github.com/7clan/DECLIC/actions/runs/47010454507).

- Its Stanford planar two-link manipulator compile/inspection matrix completed successfully. This was a compile-and-runtime-phase inspection artifact, not proof of general 3D understanding.
- Its four-stroke engine case failed during independent declarative preflight. The PDF was retrieved and the frontend/runtime compiled; the failure was in the generated mechanism description and its validation, not source download or Three.js build.
- The four-stroke artifact is preserved by GitHub as `DECLIC-compile-only-four-stroke-engine` (artifact 15674516308). Its report records six blocking errors and seven review findings; lowering was correctly not attempted.

## Four-stroke engine failure classes

The audit reported:

1. **Functional transport was not grounded in physical anchors.** Flow relationships referred to a component ID where the compiler required an explicit waypoint anchor.
2. **Spatial rest pose was inconsistent.** Valve and piston guide anchors were off their declared axes; several pin/joint anchors were separated in the assembled rest pose.
3. **Transform hierarchy conflicted with coupled bodies.** A connecting rod and piston inherited transforms from other independently constrained bodies.
4. **Equation representation exceeded the executable scalar grammar.** Symbolic thermodynamic notes were represented as executable expressions.
5. **Actuator expressions were rejected.** Intake/exhaust valve motion expressions did not conform to the bounded expression language.

These are important because a scene can look plausible while its physical connections, motion or equations are wrong. The correct response is localized repair plus a fresh audit—not lowering validation thresholds.

## Ported into the Kumo branch

The following dependency-aware slices have been ported individually from the structural experiment:

- Scene and behavior contracts: `app/structural_scene3d.py`, `app/physical_behavior.py`.
- Typed references and joints: `app/behavior_reference_graph.py`, `app/coincident_joints.py`.
- Source and motion review: `app/causal_diagnostics.py`, `app/behavioral_review.py`.
- Declarative mechanism compilation and repair: `app/mechanism_compiler.py`, `app/mechanism_repair.py`, `app/behavior_patch.py`.
- Candidate, kinematic and geometry audits: `app/candidate_selection.py`, `app/kinematic_chain.py`, `app/rigid_geometry_repair.py`.
- Browser execution contracts: `app/static/anchor-network-solver.mjs`, `app/static/physical-behavior-runtime.mjs`, `app/static/studio3d-graph.mjs`.
- Source-to-3D research pipeline: `scripts/structural_3d_audit.py`, `scripts/browser_wait.py`, and updated Gemini retry / telemetry helpers.

No branch merge, cherry-pick or change to the source branch was performed.

## Regression evidence and fixes

A dedicated CI workflow now compiles the source-to-3D audit, imports its dependencies without invoking external providers, builds the local 3D runtime, and runs Python and JavaScript tests.

- [51519598471](https://github.com/7clan/DECLIC/actions/runs/51519598471): initial 3D baseline passed.
- [51519689382](https://github.com/7clan/DECLIC/actions/runs/51519689382): first contract port exposed a missing typed-reference-graph dependency; this was fixed by porting that module.
- [51519889692](https://github.com/7clan/DECLIC/actions/runs/51519889692), [51520018683](https://github.com/7clan/DECLIC/actions/runs/51520018683), [51520128459](https://github.com/7clan/DECLIC/actions/runs/51520128459), [51520184299](https://github.com/7clan/DECLIC/actions/runs/51520184299), [51520365448](https://github.com/7clan/DECLIC/actions/runs/51520365448), and [51520453263](https://github.com/7clan/DECLIC/actions/runs/51520453263): successive dependency slices passed the regression suite.
- [51520235563](https://github.com/7clan/DECLIC/actions/runs/51520235563): mechanism compiler tests exposed the missing scoped mechanism-repair module; it was ported and the next run passed.
- [51520725035](https://github.com/7clan/DECLIC/actions/runs/51520725035): a CI smoke test incorrectly imported the opt-in CLI, which reads required environment variables at module load. This was a test-harness error, not an audit failure. It was replaced by a side-effect-free import smoke test.
- [51520906677](https://github.com/7clan/DECLIC/actions/runs/51520906677): source-to-3D dependency import, build, Python tests and browser-runtime tests all passed.\n- [51521678396](https://github.com/7clan/DECLIC/actions/runs/51521678396): after extending the historical spatial-interface replay to assert the additional self-referential bridge finding, the complete regression gate passed: 237 Python tests plus the JavaScript assembly/runtime tests.

The successful tests validate the ported contracts and runtime tests. They do **not** mean the four-stroke engine artifact has been repaired or that arbitrary source documents can now be converted correctly.

## Next integration sequence

1. Add the four-stroke failure as a sealed replay fixture and test scoped repairs against its original findings.
2. Port any missing source-timing / equation / actor-coverage contracts only when their regression tests are included.
3. Connect local Kumo as the proposer. The current cloud CI cannot access the GGUF on the user's offline desktop.
4. Generate a new engine scene from the source and compare it with the archived failure using the same independent checks.
5. Keep source grounding, geometry, assembly, behavior and equation metrics separate. Accept only after all required gates pass.

## Boundaries

- Existing 3D branch remains untouched.
- No merge or pull request is created.
- Do not claim universal 3D understanding from one robot or engine example.
- Do not label a scene physically accurate unless source constraints and domain-specific checks support that conclusion.
