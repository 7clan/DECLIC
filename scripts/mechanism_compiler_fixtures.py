"""Export actual compiler output for cross-language runtime tests, not hand-written IR."""
import json,sys
from pathlib import Path
from app.mechanism_compiler import compile_relationships
from test_mechanism_compiler import fixture

if __name__=="__main__":
    output={}
    for k in ("slider","fourbar","articulated","civil","pulse"):
        raw,anchors,parents,frames=fixture(k)
        _,ir,report=compile_relationships(raw,anchors,parents,frames)
        output[k]={"declaration":raw,"ir":ir,"report":report,"frames":frames}
    if len(sys.argv)>2:
        from scripts.run84_joint_actuator_replay import replay
        output["run84_corrected_kinematic_subset"]=replay(sys.argv[2])
    if len(sys.argv)>3:
        from scripts.run86_body_role_replay import replay
        output["run86_corrected_kinematic_subset"]=replay(sys.argv[3])
    if len(sys.argv)>4:
        from scripts.run89_declarative_preflight_replay import replay
        output["run89_corrected_kinematic_fixture"]=replay(sys.argv[4])
    if len(sys.argv)>5:
        from scripts.run91_scoped_repair_replay import replay
        output["run91_corrected_kinematic_subset"]=replay(sys.argv[5])
    if len(sys.argv)>6:
        from scripts.run94_partial_patch_replay import replay
        output["run94_corrected_serial_fixture"]=replay(sys.argv[6])
    if len(sys.argv)>7:
        from scripts.run97_interface_binding_replay import replay
        output["run97_projected_serial_fixture"]=replay(sys.argv[7])
    if len(sys.argv)>8:
        from scripts.run99_symbolic_replay import replay
        output["run99_symbolic_serial_fixture"]=replay(sys.argv[8])
    Path(sys.argv[1]).write_text(json.dumps(output,indent=2))
