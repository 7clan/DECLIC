"""Build a local searchable documentation index, not an execution allowlist.
Only curated public modules are inspected. Public names are discovery records,
and require a typed adapter before they can be invoked by an AI.
"""
import importlib,inspect,json,sqlite3,time
from pathlib import Path
MODULES=["sympy","sympy.geometry","sympy.matrices","sympy.physics.mechanics","sympy.physics.optics","sympy.physics.units","sympy.stats","scipy.integrate","scipy.linalg","scipy.optimize","scipy.interpolate","scipy.signal","scipy.special","scipy.stats","scipy.spatial","scipy.fft","scipy.ndimage","scipy.sparse.linalg","numpy.linalg"]
def build(path):
    start=time.perf_counter();records=[];errors=[]
    for name in MODULES:
        try:module=importlib.import_module(name)
        except ImportError as e:errors.append({"module":name,"reason":str(e)});continue
        for key in sorted(set(getattr(module,"__all__",dir(module)))):
            if not isinstance(key,str) or key.startswith("_"):continue
            obj=getattr(module,key,None)
            if not callable(obj):continue
            doc=(inspect.getdoc(obj) or "").splitlines()
            description=" ".join(line.strip() for line in doc[:6])[:700]
            try:signature=str(inspect.signature(obj))[:500]
            except (ValueError,TypeError):signature=""
            records.append((name+"."+key,name,signature,description,"discovery_only"))
    path=Path(path)
    if path.exists():path.unlink()
    with sqlite3.connect(path) as db:
        db.execute("CREATE VIRTUAL TABLE capabilities USING fts5(id,module,signature,description,status)")
        db.executemany("INSERT INTO capabilities VALUES(?,?,?,?,?)",records)
    return {"discovery_records":len(records),"modules":len(MODULES),"module_errors":errors,"index_bytes":path.stat().st_size,"build_seconds":time.perf_counter()-start,"execution_status":"discovery only; typed adapters required"}
if __name__=="__main__":
    report=build("scientific-library-index.sqlite")
    Path("library-index-report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report))
