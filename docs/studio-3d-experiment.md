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
option. This revision does NOT execute generated code. Measure actual output
quality, cost and interaction; do not infer superiority from a successful API
request. Do not merge without owner approval.
