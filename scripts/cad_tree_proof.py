import json,time,resource
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import numpy as np
from app.cad_feature_tree import compile_tree
out=Path("cad-tree-proof");out.mkdir(exist_ok=True)
d={"features":[{"id":"block","op":"box","size":[4,4,2]},{"id":"tool","op":"cylinder","radius":.7,"height":3},{"id":"bore","op":"subtract","inputs":["block","tool"]},{"id":"side","op":"box","size":[1,4,2]},{"id":"sidepos","op":"translate","input":"side","offset":[1.8,0,.6]},{"id":"finished","op":"union","inputs":["bore","sidepos"]}],"roots":["bore","finished"]}
d["features"].extend([{"id":"plate","op":"box","size":[5,5,1]},{"id":"smallcutter","op":"cylinder","radius":.25,"height":2},{"id":"cutterpos","op":"translate","input":"smallcutter","offset":[1.5,0,0]},{"id":"ringholes","op":"circular_pattern","input":"cutterpos","center":[0,0,0],"axis":"z","count":8,"sweep_degrees":360},{"id":"patternedplate","op":"subtract","inputs":["plate","ringholes"]}]);d["roots"].append("patternedplate")
d["features"].extend([{"id":"tapered","op":"twisted_profile","profile":[[-1,-1],[1,-1],[1,1],[-1,1]],"height":3,"twist_degrees":0,"divisions":4,"scale_top":[.5,.5]},{"id":"twisted","op":"twisted_profile","profile":[[-1,-1],[1,-1],[1,1],[-1,1]],"height":3,"twist_degrees":90,"divisions":16,"scale_top":[.8,.8]}])
d["roots"].extend(["tapered","twisted"])
d["features"].extend([{"id":"radial","op":"revolve_profile","profile":[[.7,-1],[1.5,-1],[2,-.4],[1.8,.6],[1.1,1],[.7,1]],"segments":48,"degrees":360},{"id":"radial_cut","op":"revolve_profile","profile":[[.7,-1],[1.5,-1],[2,-.4],[1.8,.6],[1.1,1],[.7,1]],"segments":48,"degrees":240}])
d["roots"].extend(["radial","radial_cut"])
d["features"].append({"id":"asymmetric_loft","op":"loft_sections","sections":[{"z":z,"profile":[[float(cx+rx*np.cos(2*np.pi*i/12)),float(cy+ry*np.sin(2*np.pi*i/12))] for i in range(12)]} for z,cx,cy,rx,ry in [(-2,0,0,.35,.45),(-1,-.25,.1,1.1,.7),(0,.1,.2,1.45,.95),(1,.55,-.15,.95,.65),(2,.7,-.2,.4,.3)]]});d["roots"].append("asymmetric_loft")
t=time.perf_counter();r=compile_tree(d)
r["elapsed_seconds"]=time.perf_counter()-t;r["peak_rss_mib"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
(out/"feature-tree-meshes.json").write_text(json.dumps(r,indent=2))
fig=plt.figure(figsize=(16,11))
for i,(key,m) in enumerate(r["roots"].items()):
    ax=fig.add_subplot(3,3,i+1,projection="3d")
    v=np.asarray(m["vertices"]);tri=np.asarray(m["triangles"])
    ax.add_collection3d(Poly3DCollection(v[tri],edgecolors="#536577",linewidths=.18,facecolors="#9ab1c7"))
    ax.set(xlim=(-2.5,2.5),ylim=(-2.5,2.5),zlim=(-2.5,2.5),title=key+" - actual mesh");ax.set_box_aspect((1,1,1));ax.view_init(28,-55)
fig.suptitle("Controlled CAD feature tree - not a PDF reconstruction");fig.tight_layout();fig.savefig(out/"actual-cad-meshes.png",dpi=150)
print([(x["id"],x["volume"],x["triangles"]) for x in r["receipts"]])
