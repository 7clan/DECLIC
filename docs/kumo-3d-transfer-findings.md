# 3D transfer investigation: evidence and remaining gaps

## Why this review exists

The goal is to carry DÉCLIC's more advanced structural 3D work into the Kumo/student architecture without assuming that a successful render means the scene is complete or physically correct.

Source branch reviewed: `experiment/structural-3d-refinement`.

## Evidence reviewed

- The structural workflow's 3 December 2026 run is [run 47010454507](https://github.com/7clan/DECLIC/actions/runs/47010454507).
- Its Stanford planar two-link manipulator compile/inspection matrix completed successfully. That was a compile-and-runtime-phase inspection artifact, not a proof of general 3D understanding.
- Its four-stroke engine case failed during the independent declarative preflight. The PDF was retrieved and the frontend/runtime compiled; the failure was in the generated mechanism description and its validation, not in downloading the source or building Three.js.
- The structural branch's deterministic physical-behavior test workflow had successful runs, including [run 47010067629](https://github.com/7clan/DECLIC/actions/runs/47010067629). This is useful evidence for individual contracts, not a guarantee that a new source-to-scene generation will pass.

## Failure classes from the four-stroke engine case

The audit reported several distinct classes:

1. **Functional transport was not grounded in physical anchors.** Flow relationships referred to a component ID where the compiler required an explicit waypoint anchor.
2. **Spatial rest pose was inconsistent.** Valve and piston guide anchors were off their declared axes; several pin/joint anchors were separated in the assembled rest pose.
3. **Transform hierarchy conflicted with coupled bodies.** A connecting rod and piston inherited transforms from other independently constrained bodies.
4. **Equation representation exceeded the executable scalar grammar.** Symbolic thermodynamic notes such as constant-entropy/constant-volume statements were incorrectly represented as executable expressions.
5. **Actuator expressions were rejected.** Intake/exhaust valve motion expressions did not conform to the bounded expression language.

These are important because a scene can look plausible while its physical connections, motion, or equations are wrong. The correct response is localized repair plus a fresh audit—not lowering validation thresholds.

## Porting decision

The following two updated contracts have now been ported to this Kumo branch:

- `app/structural_scene3d.py` — richer source-aware scene graph, component coverage, geometry/anchor audits and scoped patch primitives.
- `app/physical_behavior.py` — richer typed behavior representation and bounded expression handling.

They were copied as individual source files from the structural experiment; no branch merge, cherry-pick or modification to the source branch was performed.

A dedicated regression workflow now builds the local 3D runtime and runs Python and JavaScript scene/behavior tests. The first baseline run, [51519598471](https://github.com/7clan/DECLIC/actions/runs/51519598471), passed before the updated contracts were ported. The post-port run is [51519689382](https://github.com/7clan/DECLIC/actions/runs/51519689382); its result must be checked before treating this port as validated.

## Next dependency-aware integration sequence

1. Run the post-port regression and repair any compatibility break before porting more code.
2. Port canonical spatial interfaces and motion/endpoint diagnostics as a coherent tested slice.
3. Add the coincident-joint audit and its regression fixtures; never infer a physical joint from a visually close pair of parts.
4. Port the mechanism declaration compiler and scoped repair only after its dependencies and historical replay tests are available.
5. Add the source-to-3D engine and robot fixtures as separate capability cases, each with source hashes and held-out inputs.
6. Keep generation, geometry, assembly, behavior and source-grounding metrics separate. A case passes only when all required gates pass.

## Boundaries

- Existing 3D branch remains untouched.
- No merge or pull request is created.
- Do not claim universal 3D understanding from one robot or engine example.
- Do not label a scene physically accurate unless the source constraints and domain-specific checks support that conclusion.
