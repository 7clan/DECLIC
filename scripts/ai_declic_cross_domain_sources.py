"""Fresh controlled source documents and independent numerical checks.
These are synthetic physics/chemistry exercises, not academic PDF benchmarks.
They are test fixtures only; no topic-specific code is provided to the renderer.
"""
import hashlib,json,math,sys
from pathlib import Path
import fitz
import numpy as np

CASES={
 "rack-pinion":{
  "title":"Rack and pinion: reversible no-slip transmission",
  "text":"""A fixed-axis pinion engages a straight rack without slipping. The pinion pitch radius is 0.04 m. The pinion angle is theta(t) = (pi/3) sin(pi t/2) radians, over 0 <= t <= 4 seconds, with t in seconds. The rack displacement relative to its middle position is x(t) = 0.04 theta(t) metres. Positive angular motion corresponds to positive rack displacement by the chosen coordinate convention. The rack translates without rotating; the pinion rotates without translating. The model is ideal: no backlash, compliance or friction losses. Gear tooth shape may be schematic; the pitch radius and displacement law are exact. Show the coordinated reversal and keep the rack meshed with the pinion. Do not substitute independent decorative motions.""",
  "question":"Explain the selected PDF in English using one persistent interactive 3D model and narration. Show the meshed rack and pinion and both directions of motion. Compute and use the exact angle and displacement histories; mark simplified tooth geometry as schematic. Show both quantities using the available scientific tools."
 },
 "reversible-reaction":{
  "title":"Closed reversible reaction: first-order material balance",
  "text":"""A closed well-mixed vessel of constant volume contains species A and B. A converts reversibly into B with first-order forward rate kf = 0.6 s^-1 and reverse rate kr = 0.2 s^-1. Initial concentrations A(0)=1.0 mol/L and B(0)=0 mol/L. Total concentration is conserved: A+B=1 mol/L. The governing equations are dA/dt=-0.6 A+0.2 B and dB/dt=0.6 A-0.2 B. For t from 0 to 5 seconds, the exact solutions in mol/L are A(t)=0.25+0.75 exp(-0.8 t), B(t)=0.75-0.75 exp(-0.8 t). Equilibrium concentrations are 0.25 and 0.75 mol/L. Concentration is spatially uniform by the well-mixed assumption. No molecular geometry, spatial gradients or mixing velocity is specified. The animation should distinguish the two changing amounts inside the vessel without suggesting a change in total mass or volume. Any illustrative concentration marks are not individual molecules.""",
  "question":"Explain the selected PDF in English in one persistent interactive 3D lesson with narration. Use the existing scientific tools to calculate both concentrations across five seconds. Show their changing proportions and conserved total in the closed vessel. Distinguish illustrative marks from molecules; do not invent spatial gradients or mechanical stirring."
 }
}
def prepare(case):
    d=CASES[case];p=Path("cross-domain-source.pdf")
    doc=fitz.open();page=doc.new_page()
    page.insert_text((45,55),d["title"],fontsize=16)
    spare=page.insert_textbox(fitz.Rect(45,85,550,790),d["text"],fontsize=13)
    assert spare>=0;doc.save(p);doc.close()
    with fitz.open(p) as check:assert len(check[0].get_text())>400
    Path("cross-domain-question.txt").write_text(d["question"])
    print(hashlib.sha256(p.read_bytes()).hexdigest())

def review(case,path):
    r=json.loads(Path(path).read_text());lib=r["scientific_library"]
    tracks=lib["workspace"]["tracks"]
    used=set(lib.get("referenced_varying_track_ids",[]))
    p=np.linspace(0,1,81)
    if case=="rack-pinion":
        theta=math.pi/3*np.sin(2*math.pi*p)
        expected={"angle_rad":theta,"displacement_m":.04*theta}
    else:
        a=.25+.75*np.exp(-4*p)
        expected={"A_mol_L":a,"B_mol_L":1-a}
    matches={}
    for name,target in expected.items():
        matches[name]=[k for k,v in tracks.items() if k in used and len(v)==81 and np.allclose(v,target,rtol=2e-3,atol=2e-5)]
    out={"source_type":"fresh synthetic controlled PDF; not external academic source","case":case,"expected_tracks":list(expected),"matching_declared_bound_tracks":matches,"actual_81_phase_scene_telemetry":r["checks"].get("actual_81_phase_scene_telemetry",False),"visible_3d_motion":r["checks"].get("visible_3d_motion",False),"narration":r["checks"].get("english_neural_narration",False),"visual_scientific_acceptance":"requires independent frame and binding inspection"}
    Path(path).with_name("independent-numerical-review.json").write_text(json.dumps(out,indent=2))
    print(json.dumps(out))
    assert all(matches.values()),"Missing matching computed and declared bound tracks"
    assert out["actual_81_phase_scene_telemetry"] and out["visible_3d_motion"] and out["narration"]
if __name__=="__main__":
    if sys.argv[1]=="prepare":prepare(sys.argv[2])
    elif sys.argv[1]=="review":review(sys.argv[2],sys.argv[3])
    else:raise ValueError("Unknown command")
