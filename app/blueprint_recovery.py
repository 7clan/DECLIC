"""Conservative recovery of blueprint serialization errors, not scientific inference."""
import json,re
from .structural_scene3d import Blueprint,Component,System

def recover_blueprint(raw):
    if not isinstance(raw,str) or len(raw)>180000:raise ValueError("Invalid blueprint response size")
    notes=[]
    def unique(items):
        out={}
        for k,v in items:
            if k in out:raise ValueError("Duplicate JSON field: "+k)
            out[k]=v
        return out
    try:
        data=json.loads(raw,object_pairs_hook=unique)
    except json.JSONDecodeError:
        # Match complete quoted strings first; never modify their contents.
        tokens=re.compile(r'"(?:\\.|[^"\\])*"|([A-Za-z_][A-Za-z_0-9]*)\s*:')
        def quote(m):
            if m.group(1) is None:return m.group(0)
            name=m.group(1)
            allowed=set(Blueprint.model_fields)|set(Component.model_fields)|set(System.model_fields)|{"profile"}
            if name not in allowed:return m.group(0)
            notes.append("quoted_field:"+name)
            return json.dumps(name)+":"
        data=json.loads(tokens.sub(quote,raw),object_pairs_hook=unique)
    if not isinstance(data,dict):raise ValueError("Expected blueprint object")
    required={"systems","components","missing_if_omitted_critique"}
    if not required<=data.keys() and set(data)<={"$defs","additionalProperties","properties","required","title","type"}:
        inner=data.get("properties")
        if isinstance(inner,dict) and required<=inner.keys() and set(inner)<=set(Blueprint.model_fields) and all(isinstance(v,list) for v in inner.values()):
            data=inner
            notes.append("extracted_instance_from_schema_properties")
        else:raise ValueError("Schema returned instead of blueprint instance")
    def fields(obj,model,aliases=None):
        if not isinstance(obj,dict):return obj
        names={k.casefold():k for k in model.model_fields}
        names.update(aliases or {})
        out={}
        for k,v in obj.items():
            target=names.get(k.casefold(),k)
            if target in out:raise ValueError("Ambiguous normalized field: "+target)
            if target!=k:notes.append("field:"+k+"->"+target)
            out[target]=v
        return out
    data=fields(data,Blueprint)
    for name,model,aliases in [("systems",System,{}),("components",Component,{"profile":"silhouette_profile"})]:
        if isinstance(data.get(name),list):data[name]=[fields(x,model,aliases) for x in data[name]]
    return Blueprint.model_validate(data),notes
