"""Domain-independent dependency inference for declarative physical previews."""
from itertools import combinations

SPATIAL = {"position", "rotation", "scale"}

def scc(nodes):
    index, low, stack, active, groups = {}, {}, [], set(), []
    def visit(v):
        index[v] = low[v] = len(index)
        stack.append(v)
        active.add(v)
        for w in sorted(nodes[v]):
            if w not in nodes:
                continue
            if w not in index:
                visit(w)
                low[v] = min(low[v], low[w])
            elif w in active:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            group = []
            while True:
                w = stack.pop()
                active.remove(w)
                group.append(w)
                if w == v:
                    break
            if len(group) > 1 or v in nodes[v]:
                groups.append(sorted(group))
    for v in sorted(nodes):
        if v not in index:
            visit(v)
    return sorted(groups)

def infer_dependencies(data, parents, explicit):
    """Infer edges from anchor reads and actual transform writes.

    Cycles are diagnostic; a sequential preview is not a coupled solver.
    Explicit edges are preserved, even when they cannot be executed.
    """
    def ancestry(x):
        chain = []
        while x is not None and x not in chain:
            chain.append(x)
            x = parents.get(x)
        return chain
    anchors = {a["id"]: a["component_id"] for a in data["anchors"]}
    actors = {c["id"]: c for c in data["constraints"] + data["events"]}
    writes, reads, inversions = {}, {}, []
    for i, c in actors.items():
        target = c["target_component_id"]
        p = c.get("params", c.get("effect_params", {}))
        kind = c.get("type", c.get("effect"))
        channels, refs = [], []
        if kind == "driven_rotation":
            channels = ["rotation"]
        elif kind == "guided_translation":
            channels = ["position"]
            refs = [(k, p.get(k)) for k in ("guide_origin", "target_anchor_id", "driver_anchor_id")]
        elif kind == "two_anchor_connection":
            channels = ["position", "rotation", "scale"]
            refs = [(k, p.get(k)) for k in ("anchor_a_id", "anchor_b_id")]
        elif kind == "fixed_distance" and p.get("mode") == "move_target":
            channels = ["position"]
            refs = [(k, p.get(k)) for k in ("anchor_a_id", "anchor_b_id")]
        elif kind == "directed_transport":
            channels = ["position", "visible"]
            refs = [("waypoint_anchor_ids", a) for a in p["waypoint_anchor_ids"]]
        elif kind in ("state_dependent_activation", "custom_property", "custom_expression"):
            channels = [p.get("property", p.get("target_property"))]
        elif kind == "spatial_expression":
            channels = ["geometry.position"]
        elif kind in ("phase_scale", "phase_hinge"):
            channels = ["scale" if kind=="phase_scale" else "rotation"]
            if any(p.get("local_pivot", (0,0,0))):channels.append("position")
        elif kind == "phase_translation":
            channels = ["position"]
        elif kind == "phase_transport":
            channels = ["position"]
            refs = [("waypoint_anchor_ids", a) for a in p["waypoint_anchor_ids"]]
        elif kind == "visibility_toggle":
            channels = ["visible"]
        elif kind == "color_shift":
            channels = ["material.color"]
        elif kind == "emissive_pulse":
            channels = ["material.emissive", "material.emissiveIntensity"]
        # Observe-only distances are measured after all transforms execute.
        writes[i] = {(target, ch) for ch in channels if ch}
        reads[i] = []
        for field, a in refs:
            if a not in anchors:
                continue
            owner = anchors[a]
            chain = ancestry(owner)
            reads[i].append({"field": field, "anchor_id": a, "owner_component_id": owner, "ancestry": chain})
            if field == "driver_anchor_id" and target in chain:
                inversions.append({"constraint_id": i, "target_component_id": target, "anchor_id": a,
                                   "owner_component_id": owner, "ancestry": chain})
        if kind in ("guided_translation", "two_anchor_connection", "directed_transport", "phase_transport") or (
                kind == "fixed_distance" and p.get("mode") == "move_target"):
            parent = parents.get(target)
            if parent is not None:
                reads[i].append({"field": "target_parent", "anchor_id": None,
                                 "owner_component_id": parent, "ancestry": ancestry(parent)})
    merged = {k: set(v) for k, v in explicit.items()}
    edges = []
    for dst in sorted(actors):
        for src in sorted(actors):
            if src == dst:
                continue
            reasons = []
            for r in reads[dst]:
                for component, ch in sorted(writes[src]):
                    if component in r["ancestry"] and ch.split(".")[0] in SPATIAL:
                        reasons.append({**r, "writer_component_id": component, "writer_channel": ch})
            if reasons:
                edges.append({"from": src, "to": dst, "reasons": reasons, "explicit": src in merged[dst]})
                merged[dst].add(src)
    cycles = []
    hierarchy_induced=[]
    for members in scc(merged):
        group = set(members)
        inside = [e for e in edges if e["from"] in group and e["to"] in group]
        suspects = [v for v in inversions if v["constraint_id"] in group]
        for edge in inside:
            if edge["explicit"]:continue
            for reason in edge["reasons"]:
                writer=reason["writer_component_id"]
                child=actors[edge["to"]]["target_component_id"] if reason["field"]=="target_parent" else reason["owner_component_id"]
                chain=ancestry(child)
                if writer==child or writer not in chain[1:]:continue
                entry={"code":"hierarchy_induced_cycle","component_id":child,"current_parent_id":parents.get(child),
                       "ancestor_writer_component_id":writer,"ancestry":chain,"from_constraint_id":edge["from"],"to_constraint_id":edge["to"],
                       "cycle_constraint_ids":members,
                       "hint":"If the source requires independent motion, explicitly request reparent_requests to a physically suitable independent reference frame. Preserve world rest pose; do not delete a genuine closed-loop constraint."}
                if entry not in hierarchy_induced:hierarchy_induced.append(entry)
        cycles.append({"cycle_constraint_ids": members,
                       "cycle_component_ids": sorted({actors[i]["target_component_id"] for i in group if i in actors}),
                       "responsible_anchors": [e for e in inside if any(r["anchor_id"] is not None for r in e["reasons"])],
                       "classification": "anchor_ownership_inversion" if suspects else "coupled_closed_loop",
                       "classification_status": "suspected_not_scientifically_verified",
                       "ownership_inversions": suspects})
    def reaches(start, target):
        pending, seen = [start], set()
        while pending:
            x = pending.pop()
            if x == target:
                return True
            if x not in seen:
                seen.add(x)
                pending.extend(merged.get(x, ()))
        return False
    # Windows are half-open except at the final endpoint 1. Events are
    # conservatively treated as always writing (they may write an inactive value).
    def windows(actor):
        return actor.get("active_windows") or [(0.,1.)]
    def overlap(a,b):
        return [[max(i,k),min(j,l)] for i,j in windows(actors[a]) for k,l in windows(actors[b]) if max(i,k)<min(j,l)]
    conflicts = []
    disjoint_writers=[]
    for a, b in combinations(sorted(actors), 2):
        for ca, pa in sorted(writes[a]):
            for cb, pb in sorted(writes[b]):
                if ca == cb and (pa == pb or pa.startswith(pb + ".") or pb.startswith(pa + ".")):
                    row={"component_id":ca,"channels":[pa,pb],"writers":[a,b],"ordered":reaches(a,b)!=reaches(b,a)}
                    shared=overlap(a,b)
                    if shared:conflicts.append({**row,"overlap_windows":shared})
                    else:disjoint_writers.append({**row,"reason":"disjoint_source_windows"})
    absolute={"driven_rotation","guided_translation","two_anchor_connection","directed_transport","spatial_expression","phase_scale","phase_hinge","phase_translation","phase_transport"}
    channel_conflicts=[]
    for row in conflicts:
        a,b=row["writers"];pa,pb=row["channels"]
        kinds=[actors[x].get("type",actors[x].get("effect")) for x in (a,b)]
        # Ordering alone does not compose two absolute writers. Keep ordered
        # mixed writer cases advisory where composition could be intentional.
        overwrite=all(k in absolute for k in kinds)
        if not row["ordered"] or overwrite:
            channel_conflicts.append({"code":"conflicting_channel_writers",**row,"writer_types":kinds,
                "reason":"absolute_overwrite" if overwrite else "unordered_overlapping_writes",
                "hint":"Consolidate into one source-grounded writer per overlapping channel, or use disjoint channels. Do not remove required rigid links or locked readers."})
    preview = {k: set(v) for k, v in merged.items()}
    suppressed = []
    for e in edges:
        if not e["explicit"] and any(e["from"] in c["cycle_constraint_ids"] and e["to"] in c["cycle_constraint_ids"] for c in cycles):
            preview[e["to"]].discard(e["from"])
            suppressed.append(e)
    self_anchors=[]
    for i,c in actors.items():
        if c.get("type")!="two_anchor_connection":continue
        for read in reads[i]:
            if c["target_component_id"] in read["ancestry"]:
                self_anchors.append({"constraint_id":i,"target_component_id":c["target_component_id"],"anchor_id":read["anchor_id"],"reason":"bridge_endpoint_driven_by_its_own_target","hint":"Verify whether the source needs a rigid two-external-anchor link, or an independently moving object with an attachment phase. Do not invent an anchor or phase."})
    repair = bool(cycles or inversions or channel_conflicts or self_anchors)
    report = {"inferred_edges": edges, "dependency_cycles": cycles, "multiple_writers": conflicts,"conflicting_channel_writers":channel_conflicts,
              "ownership_inversions": inversions, "hierarchy_induced_cycles":hierarchy_induced,"disjoint_channel_writers":disjoint_writers,"self_referential_bridge_anchors":self_anchors, "suppressed_preview_edges": suppressed,
              "read_signatures": reads, "write_signatures": {k: sorted(v) for k, v in writes.items()},
              "requires_repair": repair, "execution_status": "unresolved_preview" if repair else "acyclic"}
    return {k: sorted(v) for k, v in preview.items()}, report
