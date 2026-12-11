"""Conservative quasi-steady 1-D laminar flow in a slender deforming tube.
Prescribed wall kinematics, not a coupled tissue solver or 3-D CFD.
All inputs SI; equal or specified endpoint pressures; passive tracer.
"""
import numpy as np

def solve(*,length=.12,radius=.002,viscosity=.08,density=1000.,amplitude=.32,period=4.,cycles=1.5,waves=1.,pressure_drop=0.,cells=240,fps=60):
    values=(length,radius,viscosity,density,amplitude,period,cycles,waves,pressure_drop)
    if any(type(v) not in (int,float) or not np.isfinite(v) for v in values):raise ValueError("Finite scalar SI inputs required")
    if type(cells) is not int or type(fps) is not int:raise ValueError("Integer resolution required")
    if not (0<length and 0<radius and 0<viscosity and 0<density and 0<=amplitude<.6 and period>0 and 0<cycles<=4 and 0<waves<=2 and 60<=cells<=480 and 24<=fps<=60):raise ValueError("Outside benchmark bounds")
    if radius/length>.05 or cycles*period>20:raise ValueError("Outside slender tube or timeline limits")
    dx=length/cells;x=(np.arange(cells)+.5)*dx;xf=np.linspace(0,length,cells+1)
    k=2*np.pi*waves/length;omega=2*np.pi/period
    def state(t):
        phase=k*x-omega*t;r=radius*(1-amplitude*np.cos(phase));rt=-radius*amplitude*omega*np.sin(phase)
        A=np.pi*r*r;At=2*np.pi*r*rt
        integral=np.r_[0,np.cumsum(At)*dx];res=8*np.pi*viscosity/A**2
        # Q[i+1]-Q[i] = -dx*dA[i]/dt; integrate hydraulic resistance to satisfy endpoint pressure difference.
        q0=(pressure_drop+dx*np.dot(res,(integral[:-1]+integral[1:])/2))/(dx*res.sum());Q=q0-integral
        pressure=np.r_[0,-np.cumsum(res*(Q[:-1]+Q[1:])/2)*dx]+pressure_drop
        return A,At,Q,pressure,r
    frames=int(round(cycles*period*fps))+1;times=np.linspace(0,cycles*period,frames)
    if frames<2:raise ValueError("Timeline too short")
    A,*_=state(0);c=.10+.80*np.exp(-((x/length-.28)/.11)**2);mass=A*c
    initial_mass=dx*mass.sum();net=0.;max_cont=0.;max_pressure=0.;max_cfl=0.;max_re=0.;min_q=np.inf;max_q=-np.inf;max_mass_err=0.;out=[];steps=0
    def record(t):
        nonlocal max_cont,max_pressure,max_re,min_q,max_q,max_mass_err
        A,At,Q,P,r=state(t);vel=(Q[:-1]+Q[1:])/(2*A);conc=mass/A
        max_cont=max(max_cont,float(np.max(np.abs(np.diff(Q)+At*dx))))
        max_pressure=max(max_pressure,abs(float(P[-1])))
        max_re=max(max_re,float(np.max(density*np.abs(vel)*2*r/viscosity)))
        min_q=min(min_q,float(Q.min()));max_q=max(max_q,float(Q.max()))
        max_mass_err=max(max_mass_err,abs(float(dx*mass.sum()-initial_mass-net)))
        out.append((t,r.copy(),Q.copy(),P.copy(),conc.copy(),vel.copy()))
    record(0)
    for ta,tb in zip(times[:-1],times[1:]):
        t=ta
        while t<tb-1e-12:
            steps+=1
            if steps>100000:raise ValueError("Numerical integration budget exceeded")
            A,At,Q,P,r=state(t);speed=np.max(np.abs(Q))/A.min();dt=min(tb-t,.25*dx/max(speed,1e-12),period/1000)
            Am,_,_,_,_=state(t+dt/2);Ae,*_=state(t+dt)
            # Time-integrated continuity uses the actual change in cell area.
            integral=np.r_[0,np.cumsum((Ae-A)/dt)*dx];res=8*np.pi*viscosity/Am**2
            Q=(pressure_drop+dx*np.dot(res,(integral[:-1]+integral[1:])/2))/(dx*res.sum())-integral
            c=mass/A;left=np.r_[.1,c];right=np.r_[c,.1]
            flux=Q*np.where(Q>=0,left,right)
            mass-=dt*np.diff(flux)/dx;net+=dt*(flux[0]-flux[-1]);t+=dt
            max_cfl=max(max_cfl,float(dt*np.max(np.abs(Q))/Am.min()/dx))
        record(tb)
    data=np.array([o[4] for o in out]);wom=radius*(1+amplitude)*np.sqrt(omega*density/viscosity)
    metrics=dict(frames=frames,fps=fps,physical_time_s=cycles*period,cell_count=cells,continuity_residual_m3_s=max_cont,endpoint_pressure_residual_pa=max_pressure,tracer_mass_balance_error_m3=max_mass_err,tracer_min=float(data.min()),tracer_max=float(data.max()),max_cfl=max_cfl,max_reynolds=max_re,womersley=wom,max_wall_slope=radius*amplitude*k,flow_min_m3_s=min_q,flow_max_m3_s=max_q,scope="Reduced-order prescribed-wall lubrication model; not validated anatomy, 3-D mixing, or two-way fluid-tissue coupling")
    if not (max_cont<1e-15 and max_pressure<1e-8 and max_mass_err<1e-13 and data.min()>=-1e-4 and data.max()<=1.001 and max_cfl<.35):raise ValueError("Conservation or numerical bound failed: "+str(metrics))
    return x,xf,out,metrics

if __name__=="__main__":
    import json
    x,xf,frames,m=solve();print(json.dumps(m,indent=2))
