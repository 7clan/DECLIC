from scripts.local_motion_integrity_audit import audit
def test_local_fixed_child_and_scale_flag():
    def pose(id,x=0,s=1):
        return {"id":id,"position":[x,0,0],"quaternion":[0,0,0,1],"scale":[s,1,1],"visible":True}
    rest=[pose("parent"),pose("child")]
    rows=[{"graph":{"rest_local_transforms":rest,"local_transforms":[pose("parent",i/80,1+i/80),pose("child")]}} for i in range(81)]
    r=audit({"scientific_library":{"graph":{"parts":[{"id":"parent","parent_id":None},{"id":"child","parent_id":"parent"}]}},"scene_phase_samples":rows})
    assert r["status"]=="measured"
    assert r["components"][0]["local_scale_change_max"]==1
    assert r["components"][1]["local_translation_max"]==0
    assert not r["components"][1]["review_flags"]
def test_missing_report_is_not_success():
    assert audit({})["status"]=="unavailable"
