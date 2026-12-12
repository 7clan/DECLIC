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
 },
 "rc-discharge":{
  "title":"RC circuit: capacitor discharge through a resistor",
  "text":"""A capacitor C = 0.002 F initially has voltage V0 = 5 V. At t = 0 the switch closes and the capacitor discharges through a resistor R = 1000 ohms. There is no battery connected during discharge. Assume ideal lumped components and negligible wire resistance. The time constant RC is 2 seconds. During 0 <= t <= 6 seconds, the capacitor voltage V(t) = 5 exp(-t/2) volts. The conventional discharge current magnitude I(t) = 0.005 exp(-t/2) amperes and the stored electrostatic energy E(t) = 0.025 exp(-t) joules. Current travels around the closed external circuit from the positive plate through the resistor to the negative plate; conduction current does not cross the insulating dielectric. Represent the electrical circuit topology and decreasing quantities. Geometry and scale of the components may be schematic. The switch stays closed throughout this interval.""",
  "question":"Explain the selected PDF as one persistent narrated interactive 3D lesson. Show the complete closed discharge circuit, capacitor plates and resistor, with correct conventional current direction. Compute and visibly use the voltage, current and stored energy histories; do not animate electrons through the dielectric. Label the schematic and physical units."
 },
 "coupled-mass-spring":{
  "title":"Ideal horizontal spring and mass: free oscillation",
  "text":"""A mass of 0.5 kg slides on a horizontal frictionless guide and is attached to a spring of stiffness 8 N/m. The spring has equilibrium length 0.20 m. A fixed support is at x=0 and the centre of the mass is at x=0.20+q, with q measured from equilibrium in metres. At t=0 the displacement is q=0.05 m and velocity is zero. The ideal motion for 0 <= t <= pi seconds is q(t)=0.05 cos(4t), velocity u(t)=-0.20 sin(4t) m/s, and spring force F(t)=-8q(t) newtons. The mass translates along the guide, the support stays fixed, and the spring changes length between its attachments. The guide, spring cross section and mass dimensions are illustrative; do not change the source displacement or force. Show the restoring force acting toward equilibrium and zero force at equilibrium. The mechanical energy remains constant at 0.01 J. No friction or damping is present.""",
  "question":"Explain this PDF with one persistent narrated interactive 3D model. Compute and use the three time histories of displacement, velocity and force. Show the fixed support, attached spring and translating mass on the guide. Represent velocity and force with visibly distinct directional indicators, and explain the phase relationships. Keep schematic component dimensions separate from the exact physical displacement."
 },
 "moving-thin-lens":{
  "title":"Thin converging lens: image formation as object distance changes",
  "text":"""Consider an ideal thin positive lens at x = 0 with focal length f = 0.1 m. Light travels from left to right along the optical axis. An upright object of height 0.03 m sits at x = -s, with object distance s(t) = 0.2 + 0.02 t metres during 0 <= t <= 5 seconds. Use the paraxial approximation. The real image lies to the right at x = v(t), where 1/f = 1/s + 1/v and v = f*s/(s-f). Its signed height is h(t) = -0.03*v/s metres. The object translates away from the lens, which remains stationary. The inverted image becomes smaller and moves toward the focal plane. Trace two paraxial construction rays: the horizontal ray incident on the lens passes through the far focal point, and the ray through the lens centre is undeviated. They meet at the inverted image tip. The lens thickness is not part of the ideal calculation. Use one consistent physical length scale for the object, focal points, rays and image.""",
  "question":"Explain the selected source with one persistent narrated 3D model. Compute and visibly use the changing object distance, image distance and signed image height. Show both principal rays meeting at the actual inverted image tip as the object moves, with the lens and focal points stationary. Do not invent a separate decorative ray trajectory."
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
    elif case=="reversible-reaction":
        a=.25+.75*np.exp(-4*p)
        expected={"A_mol_L":a,"B_mol_L":1-a}
    elif case=="rc-discharge":
        expected={"voltage_V":5*np.exp(-3*p),"current_A":.005*np.exp(-3*p),"energy_J":.025*np.exp(-6*p)}
    elif case=="coupled-mass-spring":
        q=.05*np.cos(4*math.pi*p)
        expected={"displacement_m":q,"velocity_m_s":-.20*np.sin(4*math.pi*p),"force_N":-8*q}
    elif case=="moving-thin-lens":
        distance=.2+.1*p
        image=.1*distance/(distance-.1)
        expected={"object_distance_m":distance,"image_distance_m":image,"signed_height_m":-.03*image/distance}
    else:
        raise ValueError("Unknown controlled source")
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
