"""Small CPU-only neural selector, trained from scratch on independently authored descriptions.

This prototype classifies construction operators, not arbitrary scientific PDFs.
Numbers and topology must be supplied explicitly by the source. No cloud inference,
subject templates, or dynamically generated executable code.
"""
import hashlib,json,math,re,time
from pathlib import Path
import numpy as np

GEOMETRY={
"box":["rectangular solid","flat rectangular plate","cuboid block","straight rectangular beam","six flat faces","square cross section bar"],
"sphere":["round ball","spherical bead","solid globe","round three dimensional ball","spherical particle","round solid with equal radius"],
"cylinder":["solid circular shaft","straight round rod","solid cylindrical pin","circular cross section solid","round axle","solid column with round ends"],
"hollowCylinder":["open tubular sleeve","hollow circular pipe","annular cylinder","straight round tube with bore","open ended hollow cylinder","pipe with inner and outer radius"],
"torus":["doughnut shaped ring","toroidal ring","circular loop with round section","closed annular ring with circular tube","rounded toroidal seal","round donut surface"],
"cone":["tapered circular cone","conical solid","circular base tapering to point","pointed cone","round pointed solid","conical tip"],
"sweep":["curved continuous tube","bent pipe along a path","tube following a curved centerline","curved tubular passage","swept round profile along points","nonstraight circular tube"],
}
MOTION={
"fixed":["stationary","remains fixed","does not move","anchored and unmoving","constant position","static support"],
"spin":["continuous rotation","turns around its own axis","revolves steadily","one full revolution","rotates continuously","constant angular rotation"],
"oscillate":["swings back and forth","oscillates about a pivot","alternating angular motion","reciprocating rotation","periodic angular swing","rocks about hinge"],
"slide":["translates back and forth","linear reciprocating motion","slides along straight guide","alternating linear displacement","moves periodically along line","straight line oscillation"],
}
# Hold out lexical formulations, not just randomized copies of training rows.
HELDOUT_GEOMETRY={"box":["rectangular beam with flat faces"],"sphere":["round spherical globe"],"cylinder":["cylindrical solid round axle"],"hollowCylinder":["annular hollow sleeve with bore"],"torus":["toroidal doughnut ring"],"cone":["conical tapered tip"],"sweep":["bent tubular passage following a centerline"]}
HELDOUT_MOTION={"fixed":["fixed static support"],"spin":["steady continuous revolution"],"oscillate":["periodic swing about pivot"],"slide":["reciprocating translation along guide"]}
WIDTH=384
HIDDEN=32

def features(text):
    words=re.findall(r"[a-z]+",text.lower())
    out=np.zeros(WIDTH,dtype=np.float32)
    for token in words+[a+"_"+b for a,b in zip(words,words[1:])]:
        i=int.from_bytes(hashlib.blake2s(token.encode(),digest_size=4).digest(),"little")%WIDTH
        out[i]+=1
    return out/max(1.,float(np.linalg.norm(out)))

def fit(table,seed):
    rng=np.random.default_rng(seed)
    names=list(table)
    # Generic descriptions only; no named scientific objects or benchmark PDFs.
    rows=[(features(prefix+phrase+suffix),i) for i,name in enumerate(names) for phrase in table[name] for prefix in ("","component is a ","visible part: ","source describes ") for suffix in (""," in the assembly"," in the diagram")]
    X=np.stack([x for x,_ in rows]);Y=np.eye(len(names),dtype=np.float32)[[y for _,y in rows]]
    W=rng.normal(0,.12,(WIDTH,HIDDEN)).astype(np.float32);b=np.zeros(HIDDEN,np.float32)
    V=rng.normal(0,.12,(HIDDEN,len(names))).astype(np.float32);c=np.zeros(len(names),np.float32)
    for _ in range(180):
        for ids in np.array_split(rng.permutation(len(X)),max(1,len(X)//32)):
            x=X[ids];y=Y[ids];h=np.tanh(x@W+b);z=h@V+c;z-=z.max(1,keepdims=True);q=np.exp(z);q/=q.sum(1,keepdims=True)
            d=(q-y)/len(ids);dh=(d@V.T)*(1-h*h)
            V-=.22*(h.T@d);c-=.22*d.sum(0);W-=.22*(x.T@dh);b-=.22*dh.sum(0)
    return {"names":names,"W":W,"b":b,"V":V,"c":c,"examples":len(rows)}

def predict(model,text):
    z=np.tanh(features(text)@model["W"]+model["b"])@model["V"]+model["c"]
    p=np.exp(z-z.max());p/=p.sum()
    i=int(p.argmax());return model["names"][i],float(p[i])

def train(path):
    start=time.perf_counter()
    shape=fit(GEOMETRY,7);motion=fit(MOTION,11)
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    np.savez_compressed(path,**{prefix+"_"+k:np.asarray(v) for prefix,model in (("shape",shape),("motion",motion)) for k,v in model.items()})
    return {"training_seconds":time.perf_counter()-start,"training_examples":shape["examples"]+motion["examples"],"weights_bytes":path.stat().st_size,"parameters":sum(model[k].size for model in (shape,motion) for k in ("W","b","V","c"))}

def load(path):
    with np.load(path,allow_pickle=False) as f:
        return {prefix:{k:f[prefix+"_"+k].tolist() if k=="names" else f[prefix+"_"+k] for k in ("names","W","b","V","c")} for prefix in ("shape","motion")}

def evaluate(models):
    rows=[]
    for key,table in (("shape",HELDOUT_GEOMETRY),("motion",HELDOUT_MOTION)):
        for expected,phrases in table.items():
            for phrase in phrases:
                actual,confidence=predict(models[key],phrase)
                rows.append({"head":key,"text":phrase,"expected":expected,"actual":actual,"confidence":confidence})
    return {"heldout_rows":rows,"accuracy":sum(r["expected"]==r["actual"] for r in rows)/len(rows),"scope":"held-out lexical formulations of supported operators, not novel science"}
