import sys,json
from pathlib import Path
sys.path.insert(0,"tests")
from test_shared_node_assembly import fixture
from app.shared_node_assembly import compile_assembly
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image
from io import BytesIO
out=Path("shared-node-proof");out.mkdir(exist_ok=True)
f=compile_assembly(fixture());frames=[];images=[]
for i in range(81):
    r=f(i/80);frames.append(r)
    fig,ax=plt.subplots(figsize=(5,5),dpi=110)
    for m in r["members"].values():
        ax.plot(*zip(*[(p[0],p[1]) for p in m["points"]]),lw=5,color="#456780",solid_capstyle="round")
    for x,y,z in r["nodes"].values():ax.plot(x,y,"o",color="#c28a30",ms=6)
    ax.set(xlim=(-.5,3.2),ylim=(-.5,2.6),aspect="equal",title=f"Controlled shared-node interpolation | phase {i/80:.2f}")
    ax.text(-.45,-.4,"Prescribed nodal states - not solved structural loads",fontsize=8)
    fig.tight_layout();b=BytesIO();fig.savefig(b,format="png");plt.close(fig);b.seek(0);images.append(Image.open(b).convert("RGB"))
images[0].save(out/"actual-centerline-animation.gif",save_all=True,append_images=images[1:],duration=65,loop=0)
for i in (0,40,80):images[i].save(out/f"phase-{i}.png")
(out/"phase-samples.json").write_text(json.dumps({"scope":"controlled prescribed interpolation, not source FEM","phases":frames,"scientific_certification":False},indent=2))
