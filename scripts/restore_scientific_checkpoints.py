"""Restore the newest checkpoint bundle for this exact branch and commit."""
import json,os,subprocess
from pathlib import Path
repo=os.environ["GITHUB_REPOSITORY"];sha=os.environ["GITHUB_SHA"]
run=int(os.environ["GITHUB_RUN_ID"]);attempt=int(os.environ["GITHUB_RUN_ATTEMPT"])
root=Path(os.environ["DECLIC_CHECKPOINT_DIR"])
def gh(*args):return subprocess.check_output(["gh",*args],text=True)
runs=json.loads(gh("run","list","--repo",repo,"--workflow","scientific-workspace-video.yml","--branch","experiment/scientific-agent-workspace","--commit",sha,"--limit","20","--json","databaseId,headSha"))
for item in runs:
    if item["headSha"]!=sha:continue
    rid=item["databaseId"]
    response=json.loads(gh("api",f"repos/{repo}/actions/runs/{rid}/artifacts?per_page=100"))
    candidates=[a for a in response["artifacts"] if a["name"].startswith("DECLIC-scientific-workspace-checkpoints-attempt-") and not a["expired"] and (rid!=run or int(a["name"].rsplit("-",1)[-1])<attempt)]
    if candidates:
        a=max(candidates,key=lambda x:x["created_at"])
        root.mkdir(parents=True,exist_ok=True)
        gh("run","download",str(rid),"--repo",repo,"--name",a["name"],"--dir",str(root))
        print("Restored checkpoint artifact",a["id"],"from run",rid)
        break
else:print("No compatible prior checkpoint artifact")
