#!/usr/bin/env bash
# The workflow checks out both actual historical commits; no application
# changes or subject-specific prompt transformation are made here.
set -euo pipefail
root="$PWD"
evidence="$root/evidence"
record(){
  local variant="$1" label="$2" replay="${3:-}"
  local out="$evidence/$label"
  mkdir -p "$out"
  (
    cd "$root/$variant"
    export DECLIC_PROOF_OUT="$out"
    unset DECLIC_LIBRARY_REPLAY_RESPONSE
    if [ -n "$replay" ]; then export DECLIC_LIBRARY_REPLAY_RESPONSE="$replay"; fi
    printf '%s\n' "$(git rev-parse HEAD)" > "$out/runtime-commit.txt"
    printf '%s\n' "${replay:-fresh_generation}" > "$out/recording-mode.txt"
    python -m uvicorn scripts.studio3d_pinned_server:app --host 127.0.0.1 --port 8000 > "$out/server.log" 2>&1 &
    pid=$!
    trap 'kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true' EXIT
    ready=0
    for i in $(seq 1 80); do
      if curl -fsS http://127.0.0.1:8000/api/health > "$out/health.json"; then ready=1; break; fi
      sleep .5
    done
    if [ "$ready" != 1 ]; then echo "server_not_ready" > "$out/recording-exit.txt"; exit 0; fi
    set +e
    xvfb-run -a -s "-screen 0 1920x1080x24" env PYTHONPATH=. python scripts/library_video_proof.py > "$out/recording.log" 2>&1
    status=$?
    echo "$status" > "$out/recording-exit.txt"
    PYTHONPATH=. python scripts/hybrid_motion_audit.py "$out" > "$out/hybrid-audit.log" 2>&1
    echo "$?" > "$out/audit-exit.txt"
    set -e
    tail -n 15 "$out/recording.log"
  )
}
candidate(){
  python "$root/harness/scripts/paired_visibility_compare.py" extract "$1/results.json" "$2"
}
record baseline baseline-fresh
if candidate "$evidence/baseline-fresh" "$evidence/shared-response.json"; then
  record corrected corrected-replay "$evidence/shared-response.json"
else
  # If provider/blueprint failed before producing a usable response,
  # still test the corrected renderer, then reverse the matched comparison.
  record corrected corrected-fresh
  if candidate "$evidence/corrected-fresh" "$evidence/shared-response.json"; then
    record baseline baseline-replay "$evidence/shared-response.json"
  fi
fi
