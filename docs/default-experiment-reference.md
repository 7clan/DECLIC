# Default experimental visual reference (frozen)

Reference branch: experiment/default. Exact runtime commit: bbbcb4237632847b8afbd25a00d3c7a116a65d9d. Do not advance, rebase, force-push or merge into that branch without explicit approval. This is the user-selected best visual style, not a claim of scientific correctness. Main and main-default are unchanged.

- Recording: https://github.com/7clan/DECLIC/actions/runs/47292680995
- Artifact: 15821305768, archive SHA-256 4af7ad4ad2d2be9e162ad314d3cd4c1e7259b06116235beaa0813e39027f86d1
- Trimmed video SHA-256 e9c0bc7ea4722e0a90eea01cc91c78bfff2b4a2f9f0088039ad58cda0514456f
- Original world SHA-256 74bf3fa0038cd01226e528c0bb5385b0ede00d2822ab1732c87ab13c5ff27eef
- Motion SHA-256 ea606f5978dbba6de3d1dcb3f53ae6f0352d6c2d5601ff57dc7239c311209fb6
- Original AI response from artifact 15818998029; no fresh AI generation in selected recording.

Working branch experiment/global-visibility changes only automatic inspection policy: initial normal materials for every model; user may opt into the reversible shell view. Existing explicit local cutaway/expose and section mode remain available. AABB shell candidates are not proof of true enclosures. The regression includes a moving core and misclassified solid objects. Replay verifies unchanged world code, 81 phases, geometry inventory, rest frames and transform trajectories. Compare actual video before claiming improvement. This fixes automatic transparency, not every possible source of invisibility (explicit clipping, authored visibility, occlusion, etc.). Artifact retention is finite; keep a local copy of the original archive.

## Second visibility issue (observed after run 47372852877)
The first fix eliminated temporary transparency, but sampled frames still showed early links missing. Graph assembly separately called api.expose automatically for each metadata expose flag. The generated metadata flagged four solids; this registered persistent camera-facing clipping planes independent of the shell button. Treat these flags as inspection hints only. Explicit authored local clipping remains supported. Add real clipped-mesh and exposure counters and require zero for every sampled phase of the unchanged grey-arm replay. This is not a general ban on deliberate section views. Frozen experiment/default remains at its original SHA.