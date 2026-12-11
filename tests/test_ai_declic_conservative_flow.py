"""Independent model checks, not anatomical validation."""
import numpy as np
import pytest
from app.ai_declic_conservative_flow import solve

def test_analytical_stationary_tube():
    l,r,mu,dp=.09,.0015,.12,-5.
    _,_,frames,m=solve(length=l,radius=r,viscosity=mu,amplitude=0,pressure_drop=dp,period=1,cycles=.5,cells=120)
    q=np.pi*r**4*dp/(8*mu*l)
    assert all(np.allclose(f[2],q,rtol=1e-10,atol=1e-16) for f in frames)
    assert m["flow_max_m3_s"]<0
    assert m["endpoint_pressure_residual_pa"]<1e-9

def test_no_driving_force():
    _,_,frames,m=solve(amplitude=0,pressure_drop=0,cycles=.25)
    assert m["flow_max_m3_s"]==m["flow_min_m3_s"]==0
    assert all(np.array_equal(f[4],frames[0][4]) for f in frames)

def test_moving_wall_conservative_transport_and_grid_refinement():
    x,_,frames,m=solve()
    assert len(frames)==361 and m["fps"]==60
    assert m["flow_min_m3_s"]<0<m["flow_max_m3_s"]
    assert m["continuity_residual_m3_s"]<1e-15
    assert m["tracer_mass_balance_error_m3"]<1e-13
    assert m["tracer_min"]>=.1-1e-12 and m["tracer_max"]<=.9+1e-12
    xl,_,lo,_=solve(cells=120);xh,_,hi,_=solve(cells=480)
    a=np.mean(np.abs(np.interp(xh,xl,lo[-1][4])-hi[-1][4]))
    b=np.mean(np.abs(np.interp(xh,x,frames[-1][4])-hi[-1][4]))
    assert b<a

@pytest.mark.parametrize("args",[{"radius":.09},{"amplitude":1},{"pressure_drop":float("nan")},{"period":100},{"cells":200.5}])
def test_invalid_model_inputs(args):
    with pytest.raises(ValueError):solve(**args)
