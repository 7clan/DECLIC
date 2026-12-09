"""Versioned public model registry and persistent official archive cache.
No Git, GitHub REST, account or access token is needed for this backend.
"""
import re,os
from pathlib import Path
import mujoco_menagerie as mm
from app.online_model_discovery import words,ALLOWED
BASE_URL="https://github.com/google-deepmind/mujoco_menagerie/releases/download/assets"
def cache():
    c=mm.Cache(base_url=BASE_URL)
    if c.root is not None:raise ValueError("MENAGERIE_ROOT override is not supported in this verified download backend")
    return c
def registry_rows():
    c=cache()
    for r in mm.robots():
        for entry in dict.fromkeys(e for e in (r.default_scene,r.default_model,*r.entry_names) if e and "mjx" not in e.lower()):
            ep=r.entry(entry)
            yield {"id":r.name+"/"+ep.file,"model":r.name,"name":r.display_name,"entry":entry,"entry_kind":ep.kind,"category":r.category,"license":r.license,"oid":r.oid,"revision":mm.commit(),"archive_sha256":r.sha256,"download_bytes":r.download_size,"installed_bytes":r.installed_size,"cached":c.is_cached(r),"source":"google-deepmind/mujoco_menagerie","package_version":mm.__version__}
class Discovery:
    def __init__(self):
        self.rows=list(registry_rows());self.seen={};self.inspected={}
    def cached_inventory(self):
        # One entry per cached package in prompt; no file network I/O.
        rows={}
        for row in self.rows:
            if row["cached"] and row["model"] not in rows:rows[row["model"]]=row
        return list(rows.values())
    def search(self,query,cached_only=False):
        if not isinstance(query,str) or not 2<=len(query)<=160:raise ValueError("Use short public search terms")
        q=words(query);ranked=[]
        for row in self.rows:
            if cached_only and not row["cached"]:continue
            names=words(row["name"]+" "+row["model"].replace("_"," "))
            score=3*len(q&names)+len(q&words(row["category"]))
            # Exact words retain priority. A low-weight compound-name match
            # helps queries such as a word separated in a publisher's title
            # but concatenated in its registry identifier.
            if not score:
                score=sum(1 for term in q if len(term)>=3 and any(term in name and term!=name for name in names))
                score=min(score,1)
            if score:ranked.append((score,row))
        ranked.sort(key=lambda x:(-x[0],not x[1]["cached"],x[1]["entry_kind"]!="scene",x[1]["id"]))
        hits=[dict(r,score=s) for s,r in ranked[:16]]
        self.seen.update({r["id"]:r for r in hits})
        return {"curated_models":hits,"catalogue_size":len(self.rows),"catalogue_origin":"bundled versioned registry; no API request","scope":"Cached status is availability, not proof of scientific compatibility."}
    def search_and_inspect(self,queries):
        """Metadata only: retain the strongest match across query variants."""
        if not isinstance(queries,list) or not 1<=len(queries)<=4:
            raise ValueError("Provide 1–4 short public queries")
        hits={}
        for query in queries:
            for row in self.search(query)["curated_models"]:
                prior=hits.get(row["id"])
                if prior is None or row["score"]>prior["score"]:
                    hits[row["id"]]=row
        ordered=sorted(hits.values(),key=lambda r:(-r["score"],not r["cached"],r["entry_kind"]!="scene",r["id"]))
        # Metadata is not proof of completeness. Model loading verifies actual inventory.
        return {"inspected_candidates":[self.inspect(r["id"]) for r in ordered[:16]],
                "scope":"Metadata only; compare variants for relevant source detail, compile before selection, never infer detail from archive size."}
    def inspect(self,model_id):
        if model_id not in self.seen:raise ValueError("Inspect an ID returned by search")
        row=self.seen[model_id];r=mm.get(row["model"]);c=cache()
        allowed=row["license"] in ALLOWED and bool(r.sha256) and isinstance(r.download_size,int) and 0<r.download_size<=150_000_000 and 0<r.installed_size<=150_000_000
        result=dict(row,loadable=allowed,cached=c.is_cached(r),source_url="https://github.com/google-deepmind/mujoco_menagerie/tree/"+mm.commit()+"/"+r.name,scope="Publisher registry metadata; verify actual license, files and compiled inventory after retrieval")
        if result["cached"]:
            root=c.model_path(r)
            if (root/"README.md").is_file():result["readme"]=(root/"README.md").read_text(encoding="utf-8")[:9000]
        self.inspected[model_id]=result;return result
def lookup(model_id):
    matches=[r for r in registry_rows() if r["id"]==model_id]
    if len(matches)!=1:raise ValueError("Unknown or ambiguous registry model entry")
    return matches[0]
