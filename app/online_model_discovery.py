"""Opt-in online scientific model discovery; agent chooses queries and tool calls.
Online search is separate from offline inference. Only curated Menagerie models
may be fetched/compiled by this prototype; generic GitHub results are leads.
Never execute downloaded Python, shell scripts, or repository workflows.
"""
import json, re, urllib.request, urllib.parse, urllib.error, hashlib, os, time, subprocess
from pathlib import Path

REPO="google-deepmind/mujoco_menagerie"
API="https://api.github.com"
RAW="https://raw.githubusercontent.com"
ALLOWED={"Apache-2.0","BSD-3-Clause","BSD-2-Clause","MIT","CC-BY-4.0"}
def get(url, cap=2_000_000):
    req=urllib.request.Request(url,headers={"User-Agent":"DECLIC-model-discovery/0.1","Accept":"application/json, text/plain, */*"})
    token=os.getenv("DECLIC_GITHUB_READ_TOKEN","")
    # Never forward credentials to raw content, other hosts, or redirected URLs.
    if token and urllib.parse.urlsplit(url).netloc=="api.github.com" and urllib.parse.urlsplit(url).scheme=="https":
        req.add_unredirected_header("Authorization","Bearer "+token)
        req.add_header("X-GitHub-Api-Version","2022-11-28")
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
def git_revision():
    # Read-only Git protocol, not a second REST search; fixed public repository.
    env={k:v for k,v in os.environ.items() if k not in ("DECLIC_GITHUB_READ_TOKEN","GITHUB_TOKEN","GEMINI_API_KEY","GEMEINI")}
    env["GIT_TERMINAL_PROMPT"]="0"
    value=subprocess.check_output(["git","ls-remote","https://github.com/"+REPO+".git","refs/heads/main"],text=True,timeout=30,env=env).split()
    if len(value)!=2 or value[1]!="refs/heads/main" or not re.fullmatch(r"[0-9a-f]{40}",value[0]):raise ValueError("Invalid Git revision")
    return value[0]

class Discovery:
    def __init__(self, fetch=get, revision_fetch=git_revision, cache_path=None):
        self.fetch=fetch;self.revision_fetch=revision_fetch;self.index=None;self.revision=None;self.seen={};self.inspected={}
        self.cache_path=Path(cache_path) if cache_path else None
        self.catalogue_origin=None;self.external_blocked=False;self.external_cache={}
    def load_index(self):
        if self.index is not None:return
        if self.cache_path:
            try:
                cached=json.loads(self.cache_path.read_text())
                age=time.time()-float(cached["saved_at"]);revision=cached["revision"]
                if 0<=age<=86400 and re.fullmatch(r"[0-9a-f]{40}",revision):
                    rows=parse_gallery(cached["readme"])
                    if rows:
                        self.index=rows;self.revision=revision;self.catalogue_origin="cached immutable public catalogue";return
            except (OSError,ValueError,KeyError,TypeError):pass
        try:
            self.revision=json.loads(self.fetch(API+"/repos/"+REPO+"/commits/main"))["sha"]
            self.catalogue_origin="GitHub REST revision"
        except (urllib.error.URLError,ValueError,KeyError,TypeError):
            self.revision=self.revision_fetch();self.catalogue_origin="Git protocol revision"
        if not re.fullmatch(r"[0-9a-f]{40}",self.revision):raise ValueError("Invalid revision")
        readme=self.fetch(RAW+"/"+REPO+"/"+self.revision+"/README.md")
        self.index=parse_gallery(readme)
        if not self.index:raise ValueError("Official catalogue format changed; no substitute")
        if self.cache_path:
            try:
                self.cache_path.parent.mkdir(parents=True,exist_ok=True)
                temp=self.cache_path.with_suffix(".tmp");temp.write_text(json.dumps({"saved_at":time.time(),"revision":self.revision,"readme":readme}));temp.replace(self.cache_path)
            except OSError:pass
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
        # The locally indexed official catalogue is sufficient for curated hits.
        # External repository discovery is optional and never blocks those hits.
        if hits:return {"curated_models":hits,"external_repository_leads":[],"external_search_error":None,"external_search_skipped":"curated matches available","catalogue_size":len(self.index),"catalogue_origin":self.catalogue_origin}
        key=" ".join(query.lower().split())
        if key in self.external_cache:return self.external_cache[key]
        if self.external_blocked:return {"curated_models":[],"external_repository_leads":[],"external_search_error":"Earlier external API limit; not retried in this discovery session","catalogue_size":len(self.index),"catalogue_origin":self.catalogue_origin}
        try:
            url=API+"/search/repositories?"+urllib.parse.urlencode({"q":query+" mujoco in:name,description,readme","per_page":5})
            for item in json.loads(self.fetch(url)).get("items",[]):
                leads.append({"name":item["full_name"],"description":item.get("description"),"url":item["html_url"],"license":(item.get("license") or {}).get("spdx_id"),"scope":"unverified external lead; not loadable"})
        except urllib.error.HTTPError as exc:
            error="HTTP "+str(exc.code)
            if exc.code in (403,429):self.external_blocked=True
        except Exception as exc:error=type(exc).__name__
        result={"curated_models":hits,"external_repository_leads":leads,"external_search_error":error,"catalogue_size":len(self.index),"catalogue_origin":self.catalogue_origin}
        self.external_cache[key]=result
        return result
    def inspect(self,model_id):
        if model_id not in self.seen:raise ValueError("Inspect an ID returned by search")
        if model_id in self.inspected:return self.inspected[model_id]
        row=self.seen[model_id]
        prefix=RAW+"/"+REPO+"/"+row["revision"]+"/"+row["directory"]+"/"
        readme=self.fetch(prefix+"README.md")
        lic=self.fetch(prefix+"LICENSE")
        result=dict(row,readme=readme[:9000],license_text=lic[:18000],license_sha256=hashlib.sha256(lic.encode()).hexdigest(),loadable=row["license"] in ALLOWED and bool(lic.strip()))
        self.inspected[model_id]=result
        return result
