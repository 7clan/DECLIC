"""Data-only rigid assembly validation. No named-subject routing.

Measured geometry spans are in each body's local frame. A source length and a
mesh span are separate evidence. The solver cannot silently substitute one for
the other. AABB containment is not proof of endpoint identity.
"""
import math
import numpy as np
from app.declarative_rigid import pose,vector

def validate_spans(spans, expected, tolerance=1e-3):
    if not 0<tolerance<=.01:raise ValueError("Invalid relative tolerance")
    if set(spans)!=set(expected):raise ValueError("Source/geometry span inventory differs")
    rows=[]
    for k in sorted(spans):
        a,b=map(lambda v:vector(v,3),spans[k]);actual=float(np.linalg.norm(b-a));target=float(expected[k])
        if not math.isfinite(target) or not 0<target<=1e4 or actual<=1e-12:raise ValueError("Positive finite span required")
        rows.append({"body":k,"actual_length":actual,"source_length":target,"absolute_error":abs(actual-target),"relative_error":abs(actual-target)/target,"matches":abs(actual-target)/target<=tolerance})
    return {"spans":rows,"all_source_lengths_match":all(r["matches"] for r in rows),"relative_tolerance":tolerance}

def connection_errors(poses,connections):
    rows={}
    for r in connections:
        if r["id"] in rows:raise ValueError("Duplicate connection")
        a,qa=pose(poses[r["a"]]);b,qb=pose(poses[r["b"]])
        rows[r["id"]]=float(np.linalg.norm(a+qa.apply(vector(r["local_a"],3))-b-qb.apply(vector(r["local_b"],3))))
    return rows

def match_measured_span(receipts,body,endpoints,tolerance=1e-6):
    a,b=(vector(v,3) for v in endpoints)
    matches=[]
    for r in receipts:
        if r["id"]!=body:continue
        c,d=vector(r["a"],3),vector(r["b"],3)
        error=min(max(np.linalg.norm(a-c),np.linalg.norm(b-d)),max(np.linalg.norm(a-d),np.linalg.norm(b-c)))
        if error<=tolerance:matches.append(float(error))
    if len(matches)!=1:raise ValueError("No unique measured mesh endpoint pair for "+body)
    return matches[0]
