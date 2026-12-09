"""Shared capability guide for discovery and source-bound follow-ups.
No subject-to-provider routing table: the model chooses from real capabilities.
Source choice is not scientific validation; do not imply unavailable sources exist.
"""
SOURCE_GUIDE={
    "menagerie":{
        "tool":"search_models / search_cached",
        "repository":"MuJoCo Menagerie (versioned registry, not a general 3D search engine)",
        "best_for":"Primary native-model search for all mechanical and physical-system lessons, including machines, gears, linkages, pumps, engines, robots, mechanisms, structural mechanics and dynamics. Reuse only a scientifically suitable model actually listed.",
        "representation":"MJCF with geometry and native bodies, joints, actuators; load and compile before planning motion.",
        "limits":"No universal machinery, gear, building, anatomical organ, cell, or molecular catalogue. MuJoCo can simulate a suitable model but its engine capabilities do not imply the registry contains one.",
        "search":"Use the short model name, manufacturer/model family, or mechanism noun. Inspect matching entries and actual joint/actuator inventory."
    },
    "atlas":{
        "tool":"search_external with source=atlas",
        "repository":"BodyParts3D human anatomical atlas",
        "best_for":"Human organs, anatomical regions, bones, muscles, vessels, and named substructures when present.",
        "representation":"Licensed static OBJ meshes with anatomical names; compatible parts from the same coordinate frame may be selected together.",
        "limits":"Not a general biology catalogue: no assumption of cells, molecular detail, plants, nonhuman organisms, microscopic structures, physiological motion, or internal components not indexed. A whole organ does not prove its internal parts are available.",
        "search":"Use short anatomical names, alternate scientific terms, and separate queries for important missing parts. Prefer sufficient actual substructures over a whole-organ shell alone."
    },
    "commons":{
        "tool":"search_external with source=commons",
        "repository":"Wikimedia Commons (public licensed 3D files)",
        "best_for":"Supplementary static geometry, particularly biological, natural history and other non-mechanical objects not covered by the anatomical atlas. Engineering meshes may be supplementary references, never a replacement for the primary MuJoCo physics route.",
        "representation":"Currently supported standalone STL only, imported to GLB; mesh geometry but not verified joint or simulation data.",
        "limits":"Coverage is opportunistic and not a complete CAD/engineering catalogue. License, attribution, size, file format and relevance must pass checks. Single STL may lack named independently manipulable parts.",
        "search":"Start with a short distinctive object or part name (one to three terms). Try a real synonym or a constituent part if exact assembly returns nothing. Do not repeatedly append generic terms like model, assembly, geometry or mechanical to an unsuccessful query."
    },
}
SOURCE_CHOICES=frozenset((*SOURCE_GUIDE,"all"))

ROUTING_GUIDANCE=(
    "Choose by required representation and actual publisher coverage, not by rigid subject keywords. "
    "Separate the requested geometry, internal detail and motion. A robotics hand may need native physics while an anatomical hand may need static atlas geometry. "
    "Primary engine policy: MuJoCo FIRST for all mechanical engineering and physical-system lessons, not just robotics or named models. This includes gears, engines, mechanisms, pumps, linkages, mechanical structures, statics and dynamics, even when the first question asks only about parts or geometry. Begin with native cache/registry discovery using search_models unless a suitable cached native source is already identified. "
    "For biology, anatomy and biological structures, use relevant external providers first (atlas for indexed human anatomy; Commons or future appropriate specialist repositories for other available biological geometry). For a biological question specifically about rigid-body movement or biomechanics, MuJoCo may be the appropriate physics engine; keep anatomical fidelity and actual solver capability separate. "
    "For mechanical or physical systems with no compatible native entry, prefer native construction in MuJoCo rather than repeatedly searching unrelated static collections. Return construct with null ID to invoke the existing native MuJoCo author when the requested behavior is supported; describe required geometry, joints, constraints, physical parameters and limitations. The native author executes after discovery; do not claim it has already run. External geometry may help as reference material, but must not be treated as a native physical model. "
    "MuJoCo is the preferred mechanical simulation environment, not a universal scientific solver. For physical phenomena outside its verified capabilities (such as optical fields, electromagnetic fields, thermal transport, continuum stresses or fluid flow), disclose the limitation and require an appropriate validated solver; never fabricate MuJoCo results. "
    "Menagerie is not a search of every model that the MuJoCo engine could theoretically simulate. "
    "Choose one relevant source per search when possible. Search additional sources only if useful, not automatically; source=all is an explicit external cross-source search, not an instruction to merge results. "
    "If no hits, simplify the object name, try a scientific synonym or look for required constituent parts. Do not repeat equivalent queries against an unsuitable source. "
    "Inspect identity, license, actual component coverage, coordinate compatibility and motion capabilities before load. "
    "If important parts are absent, search for them explicitly; do not mislabel a surface as an internal part. "
    "A useful partial static model can be reused for biology or an explicitly requested static-only supplementary reference with missing parts and motion disclosed. For a mechanical or physical-system lesson requiring native behavior, do not replace the native route with static reuse. If no suitable geometry exists, report the missing capability honestly. "
    "Only the listed providers are connected; do not invent a CAD repository, solver, downloadable asset or completed integration."
)

def validate_source(value):
    if not isinstance(value,str) or value not in SOURCE_CHOICES:
        raise ValueError("Choose source: menagerie, atlas, commons or all")
    return value

def retrieve_candidates(query,source="all",native_factory=None,external_factory=None):
    """Candidate-only follow-up. No source replacement, download, or assembly."""
    source=validate_source(source);rows=[];errors={}
    if source in ("menagerie","all"):
        try:
            if native_factory is None:
                from .package_model_discovery import Discovery
                native_factory=Discovery
            d=native_factory()
            for candidate in d.search(query)["curated_models"][:6]:
                r=d.inspect(candidate["id"])
                rows.append({**{k:r[k] for k in ("id","name","source_url","license","loadable") if k in r},"source":"MuJoCo Menagerie","kind":"native"})
        except (OSError,ValueError,RuntimeError) as e:
            errors["menagerie"]=type(e).__name__
    if source in ("atlas","commons","all"):
        try:
            if external_factory is None:
                from .external_reference import ExternalDiscovery
                external_factory=ExternalDiscovery
            d=external_factory()
            result=d.search(query,source)
            errors.update({k:str(v)[:160] for k,v in result.get("source_errors",{}).items()})
            # Keep source-specific candidate coverage; atlas must not crowd out Commons.
            counts={}
            for r in result["external_models"]:
                key=r["source"]
                if counts.get(key,0)>=6:continue
                counts[key]=counts.get(key,0)+1
                rows.append({**{k:r[k] for k in ("id","name","source_url","license","source","kind") if k in r},"loadable":None})
        except (OSError,ValueError,RuntimeError) as e:
            errors[source]=type(e).__name__
    return {"candidates":rows,"source_errors":errors,"searched_source":source,"retrieval_status":"Candidates only; missing geometry, loadability and compatibility not verified. Original model retained."}
