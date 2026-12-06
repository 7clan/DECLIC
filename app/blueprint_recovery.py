"""Conservative recovery of blueprint serialization errors, not scientific inference."""
import json,re
from .structural_scene3d import Blueprint,Component,System

def recover_blueprint(raw,*,preserve_unresolved=False):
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
            allowed=set(Blueprint.model_fields)|set(Component.model_fields)|set(System.model_fields)|{"profile","label"}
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
    # Some models copy schema metadata beside actual instance fields.
    # Drop only recognized schema-shaped metadata, never scientific fields.
    if required<=data.keys() and all(isinstance(data[k],list) for k in required):
        extras=set(data)-set(Blueprint.model_fields)
        if extras and extras<={"$defs","additionalProperties"}:
            defs=data.get("$defs",{})
            safe_defs=isinstance(defs,dict) and set(defs)<={"Component","System"} and all(isinstance(v,dict) and v.get("type")=="object" and isinstance(v.get("properties"),dict) and v.get("title")==k for k,v in defs.items())
            if safe_defs and data.get("additionalProperties",False) is False:
                data={k:v for k,v in data.items() if k not in extras}
                notes.extend("removed_schema_metadata:"+k for k in sorted(extras))
    def fields(obj,model,aliases=None):
        if not isinstance(obj,dict):return obj
        # A duplicate display label may be removed only if it is identical
        # to the existing name. Conflicting labels still fail strict validation.
        if model is Component and "label" in obj and isinstance(obj["label"],str) and obj.get("name")==obj["label"]:
            obj={k:v for k,v in obj.items() if k!="label"}
            notes.append("removed_identical_display_label")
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
    if preserve_unresolved and isinstance(data.get("components"),list):
        components=data["components"]
        if all(isinstance(c,dict) and isinstance(c.get("id"),str) for c in components):
            ids={c["id"] for c in components}
            if len(ids)==len(components):
                # Preserve every existing valid directed reference. Unresolved
                # links remain in the archived raw response and explicit notes;
                # this does not establish blueprint completeness.
                for c in components:
                    links=c.get("connects_to")
                    if not isinstance(links,list) or not all(isinstance(x,str) for x in links):continue
                    good=[x for x in links if x in ids and x!=c["id"]]
                    for x in links:
                        if x not in ids or x==c["id"]:notes.append("unresolved_functional_reference:"+json.dumps({"owner":c["id"],"target":x,"reason":"self" if x==c["id"] else "unknown"},sort_keys=True))
                    c["connects_to"]=good
    return Blueprint.model_validate(data),notes
