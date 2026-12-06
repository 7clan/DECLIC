import pytest
from app.ai_declic_geometry_codes import decode_geometry_codes
def test_positive_discrete_dimensions():
    assert decode_geometry_codes({"size":[1,16,2],"offset":[-8,0,8],"amount":-12})==([.5,8.,1.],[-4.,0.,4.],-6.)
@pytest.mark.parametrize("size",[[0,1,2],[-1,1,2],[1.5,2,3],[True,1,2],[1,2,17]])
def test_bad_geometry_still_rejected(size):
    with pytest.raises(ValueError):decode_geometry_codes({"size":size,"offset":[0,0,0],"amount":0})
