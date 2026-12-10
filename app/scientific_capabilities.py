"""Shared route-aware guide derived from the recovered provider catalogue.
Document what is executable in this route; never advertise dormant engines as tools.
"""
import json
from app.model_source_guide import SOURCE_GUIDE,ROUTING_GUIDANCE

PROVIDERS={
    **SOURCE_GUIDE,
    "pubchem":{
        "repository":"NCBI PubChem Compound",
        "best_for":"Computed 3D conformers of uniquely identified small molecules",
        "representation":"Static atom positions and bond graph; independently bound atom and bond geometry",
        "limits":"No chemical reaction, measured electron density, lone-pair geometry or molecular dynamics. Bond orders recorded as metadata; single cylinders depict connectivity.",
        "search":"One short public compound name; refine ambiguous matches; inspect returned compound ID."
    }
}
ROUTES={
    "native":{"menagerie":["search_cached","search_models","inspect_model","load_model"]},
    "specialist":{"atlas":["search_atlas","inspect_atlas","load"],"pubchem":["search_molecule","inspect_molecule","load"]},
    "workspace":{"menagerie":["retrieve"]}
}
CONSTRUCTION={
    "native_mjcf":{"implementation":"scripts/native_mjcf_author.py","ability":"Native MuJoCo geometry, joints, constraints and supported dynamics","status":"existing separate experiment; not invoked from current PDF reference route"},
    "linear_elastic":{"implementation":"app/construction_skills.py","ability":"Linear generalized mass/stiffness model, fixed tendons and small-displacement visual interpolation","status":"existing separate experiment; not a stress or finite-element solver"},
    "solver_author":{"implementation":"app/solver_author.py","ability":"Rigid body, 1D diffusion and linear dynamics schemas","status":"separate opt-in solver-author route; not a discovery tool"}
}
POLICY=(
    "Separate geometry, internal detail and actual behavior. Preserve useful compatible geometry; disclose gaps, never invent coverage. "
    "A source's coverage is not the same as the engine's theoretical capability. Use only enabled tools. "
    "Search, inspect, load, then decide. Search hits are not loaded models. Source IDs, inspected assembly IDs, and rendered component IDs are different types. "
    "Never claim an unavailable constructor has executed. No subject-specific presets or fabricated motion."
)
def route_guide(route,tools):
    if route not in ROUTES:raise ValueError("Unknown scientific route")
    available={}
    routes=dict(ROUTES[route])
    if route=="specialist" and "search_commons" in tools:routes["commons"]=["search_commons","load"]
    for provider,names in routes.items():
        if not set(names)<=set(tools):raise ValueError("Provider advertises disconnected tool")
        row={k:v for k,v in PROVIDERS[provider].items() if k!="tool"}
        row["tools"]=names+(["select_reference"] if route=="specialist" and "select_reference" in tools else []);available[provider]=row
    return {"route":route,"providers":available,"policy":POLICY,"construction_catalogue_not_callable_here":CONSTRUCTION,"other_provider_not_callable_here":({} if "commons" in available else {"commons":"Existing external adapter; not exposed on this route."})}
def guide_text(route,tools):
    return json.dumps(route_guide(route,tools),ensure_ascii=False)
def next_stage(atlas,molecules,loaded):
    """Actual state, not an invented example or a subject-routing table."""
    return {"searched":{"atlas":list(atlas.seen),"pubchem":list(molecules.seen)},
            "inspected":{"atlas":[{"id":mid,"members":[r["id"] for r in rows]} for mid,rows in atlas.inspected.items()],"pubchem":list(molecules.inspected)},
            "loaded":{mid:inv["bodies"] for mid,inv in loaded.items()},
            "workflow":"Search with public terms. Select returned IDs. Inspect and load, or select_reference to perform both for explicitly selected compatible components. Extend using the exact base ID. Finish reuse using loaded ID and actual bodies. Finish unresolved only after evaluating useful partial geometry."}
