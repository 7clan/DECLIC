# Experimental 3D Studio

The existing 2D and interactive experiment flows remain available. The initial
3D/automatic presentation override is in Studio Live advanced settings. Build
the optional locally served bundle with `cd frontend3d && npm install && npm run build`.
No CDN at runtime. 3D tool output is inert JSON; unsupported objects are omitted
without discarding usable explanations. 3D is illustrative, not validated CAD,
collision simulation or numerical analysis.

## Next experiment: arbitrary model-authored JavaScript
Compare the same models and prompts with 2D, tool-based 3D, and custom Three.js
code. Custom code must never run inside the application page or a process
holding provider credentials. Use a disposable isolated graphics environment,
no app tokens, cookies, private browser storage, network, imports or filesystem;
bound execution time and memory and terminate runaway code. Validate these
isolation properties with adversarial tests before enabling code execution.
A procedural geometry worker or an isolated OffscreenCanvas renderer is an
option. The initial implementation did not execute generated code; see the subsequent experimental prototype below. Measure actual output
quality, cost and interaction; do not infer superiority from a successful API
request. Do not merge without owner approval.

## Procedural code prototype
A manual Custom 3D code option is available only when DECLIC_ENABLE_CUSTOM_3D=1 is set in the test environment and the frontend bundle is built. The API treats code as data. The sandbox route serves only a trusted nonce-protected bootstrap, with an opaque-origin iframe, a disposable worker, blocked network and script imports, and startup/frame timeouts. The worker uses Three.js and OffscreenCanvas. This is experimental isolation, not a hardened production sandbox: browser memory exhaustion and other browser-level resource risks remain. Do not enable publicly before independent security review. Automated checks include visible composited pixels, actual motion, blocked network requests and runaway code termination. They are not scientific accuracy or human audiovisual review.

The motion comparison includes an Arabic Earth–Moon lesson with Arabic Piper narration and RTL UI. Custom playback advances from the actual audio clock at up to 30 updates/second, with worker backpressure. Fixed-camera pixel comparisons at several narration phases and live rendered-progress traces test object animation independently of orbit controls. Motion metrics do not certify scientific accuracy; visual review is still necessary.

Shared-world mode optionally defines a single procedural program and several narration chapters. The browser reuses the isolated renderer across adjacent chapters and maps local narration progress to a continuous world timeline. Independent detail scenes are still supported. A short AI-authored visual plan guides generation without adding a separate AI call or an educational rejection gate. Tests check phase partitioning and renderer reuse. The unseen induction lesson extends cross-domain evaluation.

Optional spatial helpers: `api.alignY`, `api.segment`, `api.cylinder`, `api.hollowCylinder`, `api.pointOn` use shared endpoint coordinates; the segment has a separate mounted spin group. These are ordinary geometry construction aids, not subject-specific rules, restrictions or educational validators. The prompt now requests an object-by-object construction blueprint and consistent use of identifiers in code. Unit tests exercise vertical, horizontal, oblique and reversed axes, a truly hollow tube, rotation and moving endpoints. The live comparison is still required to determine if AI-generated educational quality improves.

The isolated custom renderer now supports reversible student-controlled section view, and optional `api.cutaway(object,normal,point)` clips just a chosen enclosure using cloned materials. Sections are uncapped schematic inspection views. `api.phase` and `api.chapter` map animation to narration intervals. The normal rendering mode is unchanged by default. Regression checks use two distinct enclosures and visible internal pixels, material isolation and multiple chapter counts. A neutral loading board replaces unrelated previous geometry during a fresh question. These tools cannot guarantee that generated code depicts the correct scientific process; live evidence remains necessary.

## Visible mechanism follow-up
The failed restored-tree recording 46503471192 showed five chapters and functioning progress, but an opaque enclosure, omitted parts, and no continuous visible motion. A shorter generation contract prioritizes actual component geometry and visible before/during/after events. Optional `api.expose(enclosure,worldPoint)` tracks the camera with a selective clipping plane (internal parts must be separate objects); `api.track(object,keyframes)` makes deterministic transforms and holds easier. Direct code remains unrestricted within the existing worker sandbox. These are reusable tools, not a subject-specific correction or extra AI approval gate. Independent browser fixtures cover motion, seeking and orbit visibility. Trimmed recordings are now produced before the motion acceptance assertion, retaining raw evidence even when visual quality fails. Live improvement is not established until recording review.

## Controlled helper comparison
The latest failure was a generated-call signature mismatch, not quota. The dedicated Arabic PDF workflow now executes three sequential pinned-model arms: standard Three.js geometry/animation (common labels/bounds retained), unchanged optional-helper prompt, and unchanged prompt plus executable helper examples. The production generator and sandbox remain unchanged. The same supplied PDF, local vision mode, question, narration backend and model are used. Context hashes, actual helper use, motion evidence, errors, and raw/trimmed videos are recorded for each arm. One attempt per arm is exploratory, not a statistically reliable ranking. No new AI reviewer. All arms run even when earlier arms fail; overall workflow fails if any arm fails.

## Unfamiliar PDF — approach C only
Public source: https://engineering.purdue.edu/~wassgren/teaching/ME20000/NotesAndReading/Lec38_LectureNotes.pdf (Purdue ME 200, Otto/Diesel/Dual Cycles). Page 2 shows the actual four-stroke engine and page 3 the ideal Otto cycle. A dedicated workflow downloads and verifies the 7-page lecture, records its SHA-256, uploads it through the real application, selects page 2, uses local vision and the same pinned Gemini 3.1 Flash Lite / approach C examples / Arabic Piper narration as the prior comparison. The learner requests a persistent animated model with connected piston, rod, crankshaft, valve motion and gas flow, distinguishing real and ideal cycles. Source material is downloaded at test time, not committed. This is an unfamiliar-source test, not an engine-specific production rule. The old comparison workflow and production generator are unchanged. Video acceptance and source checks remain intact. Scientific review is pending until actual evidence exists.

## Separate structural architecture prototype
Branch experiment/structural-3d-refinement is based on approach C without changing improve/learning-quality or main. The live audit separates a functional BOM/self-critique from geometry construction, validates declared component coverage and dependency order, automatically assembles declarative shapes and isolated optional native Three.js modules, supports relative AABB and anchor attachment, fits sampled animation bounds, and uses the same pinned Gemini model for source-vs-render visual critique and one refinement. It retrieves exact public PDF text and images before planning, not external taxonomy trees. AABB overlap and volume are diagnostic only; no inferred missing connectors or forced hole filling. The original and refined graphs, images, diagnostics and API stage results are retained. Normal-speed narrated recordings replay exact live-generated code through the actual app; they are not fresh generation calls. First test repeats the engine for comparability; generalization requires unfamiliar sources. The schema guarantees declared component coverage, not semantic completeness. No claim of permanent correctness.

The same-model critic now receives the original numbered PDF pages, exact blueprint and graph, a labelled render contact sheet and four individual full-resolution midpoint views. It produces an evidence-linked feature mapping (source page/region, component IDs, observed view/phase, matched/partial/missing/occluded/incorrect/unverifiable/not-in-source, proposed fix). Mapping coverage, unknown IDs and invalid page references are reported independently as advisory diagnostics; the original model is retained. This reduces unsupported approval claims but does not guarantee unbiased or exhaustive semantic verification.
