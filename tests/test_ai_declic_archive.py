from io import BytesIO
from zipfile import ZipFile
import pytest
from scripts.ai_declic_archive import member

def test_failed_candidate_and_control_with_same_basename():
    with ZipFile(BytesIO(),"w") as z:
        z.writestr("home/runner/project/scalar-revision/revised-response.json","candidate")
        z.writestr("home/runner/project/archived-axis-control/revised-response.json","control")
        assert member(z,"scalar-revision/revised-response.json")==b"candidate"
        assert member(z,"archived-axis-control/revised-response.json")==b"control"
        with pytest.raises(ValueError,match="found 2"):member(z,"revised-response.json")
        with pytest.raises(ValueError,match="found 0"):member(z,"scalar-revision/absent.json")
        with pytest.raises(ValueError):member(z,"../revised-response.json")

def test_duplicate_full_relative_path_is_not_silently_selected():
    with ZipFile(BytesIO(),"w") as z:
        z.writestr("run-a/scalar-revision/source.pdf","a")
        z.writestr("run-b/scalar-revision/source.pdf","b")
        with pytest.raises(ValueError,match="found 2"):member(z,"scalar-revision/source.pdf")
