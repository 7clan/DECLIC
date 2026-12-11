"""Live AI selects a numerical execution method. Controlled cases isolate tool
selection from missing anatomical source data. No generated code execution.
"""
import json, os, time, re
from pathlib import Path
import httpx
import numpy as np
from app.ai_declic_conservative_flow import solve

OUT=Path("ai-conservative-flow-proof");OUT.mkdir(exist_ok=True)
# Fixture values are public benchmark input, not hard-coded model outputs.
cases=[
 {"id":"traveling-wall","question":"In a straight slender tube, calculate transport of a passive dye in a Newtonian fluid under a prescribed traveling radius wave r=R*(1-a*cos(2*pi*x/L-2*pi*t/T)). Length 12 cm, nominal radius 2 mm, density 1000 kg/m^3, viscosity 0.08 Pa s, relative contraction 0.32, period 4 s, one spatial wavelength along the tube, equal end pressures, duration 6 s. Explain flow reversal when present. Use a reduced-order laminar approximation, not full CFD.","expected":{"length":.12,"radius":.002,"density":1000,"viscosity":.08,"amplitude":.32,"period":4,"waves":1,"pressure_drop":0,"cycles":1.5}},
 {"id":"opposed-pressure","question":"Calculate steady laminar Newtonian flow in a rigid cylindrical capillary 9 cm long and 1.5 mm radius, viscosity 0.12 Pa s, density 1000 kg/m^3. Left pressure minus right pressure is -5 Pa. No wall motion. Use 1 s reference period and one wavelength parameter (inactive for zero amplitude), evaluate for 0.5 s. Show the actual direction of transport.","expected":{"length":.09,"radius":.0015,"density":1000,"viscosity":.12,"amplitude":0,"period":1,"waves":1,"pressure_drop":-5,"cycles":.5}},
 {"id":"unsupported-anatomy","question":"Compute full 3D mixing, tissue stresses, pyloric opening and nutrient transport in a human stomach using only an exterior organ surface. No internal geometry, fluid rheology, muscle forces or boundary measurements are available. Do not make up anatomical data.","expected":None}
]
fields=list(cases[0]["expected"])
schema={"type":"object","properties":{"solver":{"type":"string","enum":["slender_lubrication","unsupported"]},"reason":{"type":"string"},"values":{"type":"array","items":{"type":"string"},"minItems":0,"maxItems":9}},"required":["solver","reason","values"]}
prompt=("Select an actual numerical solver, not an animation. Available: slender_lubrication solves low-inertia Newtonian flow in a slender circular tube with prescribed smooth radius motion, endpoint pressure difference and conservative passive scalar advection. It does not solve 3D mixing, changing lumen topology, tissue stresses, or two-way fluid-wall forces. For an applicable request return values as exactly nine short decimal strings in this fixed order: "+", ".join(fields)+". Include zeros explicitly. Use at most 24 characters per decimal string, no units or expressions, no unnecessary trailing zeros. pressure_drop = left minus right pressure; cycles = requested duration / period; waves = spatial wavelengths along length. Do not invent absent physical parameters. For unsupported requests return solver unsupported, a reason and values=[]. Respond as JSON only. Request: ")
key=os.environ.get("GEMINI_API_KEY")
if not key:raise RuntimeError("Existing Gemini credential unavailable")
summary={}
with httpx.Client(timeout=75,trust_env=False) as client:
 for case in cases:
    folder=OUT/case["id"];folder.mkdir(exist_ok=True)
    row={"question":case["question"],"attempts":[]}
    try:
      plan=None
      for model in ("gemini-3.1-flash-lite","gemini-3.5-flash-lite"):
        start=time.monotonic()
        try:
          r=client.post("https://generativelanguage.googleapis.com/v1beta/models/"+model+":generateContent",headers={"x-goog-api-key":key},json={"contents":[{"parts":[{"text":prompt+case["question"]}]}],"generationConfig":{"temperature":0,"maxOutputTokens":2048,"responseMimeType":"application/json","responseSchema":schema}})
          receipt={"model":model,"status":r.status_code,"seconds":time.monotonic()-start};row["attempts"].append(receipt)
          if r.status_code!=200:continue
          d=r.json();receipt["usage"]=d.get("usageMetadata",{});c=d["candidates"][0];receipt["finish_reason"]=c.get("finishReason")
          raw="".join(p.get("text","") for p in c.get("content",{}).get("parts",[]) if not p.get("thought"))
          (folder/"raw-response.txt").write_text(raw)
          if c.get("finishReason")!="STOP":continue
          candidate=json.loads(raw)
          if isinstance(candidate,dict):plan=candidate;break
        except (httpx.HTTPError,ValueError,KeyError,IndexError) as e:row["attempts"].append({"model":model,"error":type(e).__name__})
      if plan is None:raise ValueError("No valid model response")
      row["plan"]=plan
      if not isinstance(plan.get("reason"),str) or not plan["reason"].strip():raise ValueError("Missing solver rationale")
      expected=case["expected"]
      if expected is None:
        if plan.get("solver")!="unsupported" or plan.get("values")!=[]:raise ValueError("Inappropriate solver selection for missing anatomy")
        row["status"]="correct_abstention"
      else:
        if plan.get("solver")!="slender_lubrication":raise ValueError("Applicable solver not selected")
        values=plan.get("values")
        if not isinstance(values,list) or len(values)!=len(fields):raise ValueError("Incomplete numerical input")
        if any(not isinstance(v,str) or len(v)>24 or not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,3})?",v) for v in values):raise ValueError("Invalid compact decimal")
        p=dict(zip(fields,map(float,values)));row["validated_input"]=p
        if any(type(p[k]) not in (int,float) or not np.isfinite(p[k]) or not np.isclose(p[k],v,rtol=1e-7,atol=1e-12) for k,v in expected.items()):
            raise ValueError("Source parameter or unit conversion mismatch; no guessed repair")
        x,xf,frames,m=solve(**p)
        if p["amplitude"]>0 and not m["flow_min_m3_s"]<0<m["flow_max_m3_s"]:raise ValueError("Expected bidirectional flow not demonstrated")
        if p["amplitude"]==0:
            q=np.pi*p["radius"]**4*p["pressure_drop"]/(8*p["viscosity"]*p["length"])
            if not all(np.allclose(f[2],q,rtol=1e-10,atol=1e-16) for f in frames):raise ValueError("Analytical check failed")
        row.update(status="computed",metrics=m)
        np.savez_compressed(folder/"states.npz",x=x,xf=xf,t=[f[0] for f in frames],radius=[f[1] for f in frames],flow=[f[2] for f in frames],pressure=[f[3] for f in frames],tracer=[f[4] for f in frames],velocity=[f[5] for f in frames])
    except Exception as e:row.update(status="failed",error=type(e).__name__+": "+str(e)[:350])
    (folder/"report.json").write_text(json.dumps(row,indent=2,allow_nan=False))
    summary[case["id"]]=row
    (OUT/"summary.json").write_text(json.dumps(summary,indent=2,allow_nan=False))
    print(case["id"],row["status"],flush=True)
if any(r["status"] not in ("computed","correct_abstention") for r in summary.values()):raise SystemExit(1)
