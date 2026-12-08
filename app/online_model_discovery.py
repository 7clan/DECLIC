"""Opt-in online scientific model discovery; agent chooses queries and tool calls.
Online search is separate from offline inference. Only curated Menagerie models
may be fetched/compiled by this prototype; generic GitHub results are leads.
Never execute downloaded Python, shell scripts, or repository workflows.
"""
import json, re, urllib.request, urllib.parse, hashlib
from pathlib import Path

REPO="google-deepmind/mujoco_menagerie"
API="https://api.github.com"
RAW="https://raw.githubusercontent.com"
ALLOWED={"Apache-2.0","BSD-3-Clause","BSD-2-Clause","MIT","CC-BY-4.0"}
def get(url, cap=2_000_000):
    req=urllib.request.Request(url,headers={"User-Agent":"DECLIC-model-discovery/0.1","Accept":"application/json, text/plain, */*"})
    with urllib.request.urlopen(req,timeout=25) as r:
        data=r.read(cap+1)
    if len(data)>cap: raise ValueError("Response exceeds discovery budget")
    return data.decode("utf-8")
def words(s):
    return set(re.findall(r"[a-z0-9]+",s.lower()))-{"the","a","an","for","of","with","model","mujoco","and","to","in"}
def parse_gallery(markdown):
    rows={}
    for line in markdown.splitlines():
        m=re.search(r"github:google-deepmind/mujoco_menagerie/main/([a-zA-Z0-9_/-]+\.xml)",line)
        if not m:continue
        path=m.group(1)
        if "/" not in path or ".." in path.split("/"):continue
        fields=line.split("|")
        if len(fields)<5:continue
        name=fields[2].strip()
        license_match=re.search(r"\[([^\]]+)\]\([^)]*/LICENSE\)",fields[4])
        license_id=license_match.group(1) if license_match else "unknown"
        rows[path]={"id":path,"name":name,"license":license_id,"xml":path,"directory":path.split("/")[0],"source":REPO}
    return list(rows.values())
class Discovery:
    def __init__(self, fetch=get):
        self.fetch=fetch;self.index=None;self.revision=None;self.seen={};self.inspected={}
    def load_index(self):
        if self.index is None:
            self.revision=json.loads(self.fetch(API+"/repos/"+REPO+"/commits/main"))["sha"]
            if not re.fullmatch(r"[0-9a-f]{40}",self.revision):raise ValueError("Invalid revision")
            self.index=parse_gallery(self.fetch(RAW+"/"+REPO+"/"+self.revision+"/README.md"))
            if not self.index:raise ValueError("Official catalogue format changed; no substitute")
    def search(self,query):
        if not isinstance(query,str) or not 2<=len(query)<=160:raise ValueError("Short public search terms required")
        self.load_index()
        q=words(query)
        ranked=[]
        for row in self.index:
            w=words(row["name"]+" "+row["directory"].replace("_"," "))
            score=len(q&w)
            if score:ranked.append((score,row))
        ranked.sort(key=lambda x:(-x[0],x[1]["id"]))
        hits=[dict(row,revision=self.revision,score=score) for score,row in ranked[:12]]
        self.seen.update({x["id"]:x for x in hits})
        # Public repository discovery only; do not execute/download arbitrary projects.
        leads=[];error=None
        try:
            url=API+"/search/repositories?"+urllib.parse.urlencode({"q":query+" mujoco in:name,description,readme","per_page":5})
            for item in json.loads(self.fetch(url)).get("items",[]):
                leads.append({"name":item["full_name"],"description":item.get("description"),"url":item["html_url"],"license":(item.get("license") or {}).get("spdx_id"),"scope":"unverified external lead; not loadable"})
        except Exception as exc:error=str(exc)
        return {"curated_models":hits,"external_repository_leads":leads,"external_search_error":error,"catalogue_size":len(self.index)}
    def inspect(self,model_id):
        if model_id not in self.seen:raise ValueError("Inspect an ID returned by search")
        row=self.seen[model_id]
        prefix=RAW+"/"+REPO+"/"+row["revision"]+"/"+row["directory"]+"/"
        readme=self.fetch(prefix+"README.md")
        lic=self.fetch(prefix+"LICENSE")
        result=dict(row,readme=readme[:9000],license_text=lic[:18000],license_sha256=hashlib.sha256(lic.encode()).hexdigest(),loadable=row["license"] in ALLOWED and bool(lic.strip()))
        self.inspected[model_id]=result
        return result
