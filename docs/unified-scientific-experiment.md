# Unified scientific simulation — experimental checkpoint 1

Base: 058537a492b3b04f6b546fe52db97c22aba36429. Existing runtime, UI and branch history unchanged.
Protected heads observed before branch creation: main 20df1ff2e9b5fbb2461693abdfe988a8cb45eee0;
main-default 57255499e633e8feb47faee54ed92e05dbb77a6a;
improve/learning-quality 7d95831acbe2deeda4acf6f133f47a92602b35db;
experiment/structural-3d-refinement 058537a492b3b04f6b546fe52db97c22aba36429.
The older inventory main SHA differs; no old branch is changed.

## Evidence at base
Compile-only #102, https://github.com/7clan/DECLIC/actions/runs/47010454507:
Stanford passed the job, Purdue failed before lowering (six schema/reference errors, seven reviews).
Artifacts: 15674796912 (Stanford), 15674516308 (Purdue).
These are compile-only, not video or scientific verification.

## Checkpoint scope
Bounded AST-to-SymPy translation, SI dimensional checks, scaled simultaneous
SciPy residual solving and rank reporting; MuJoCo kinematics with explicit site
connections and SciPy numerical closure. No source-specific repair rules.
No arbitrary MJCF or generated Python execution. The MuJoCo prototype uses
inertial placeholders solely for forward kinematics, not dynamic predictions.

## Not yet implemented
The source extraction / canonical interface / mechanism graph adapter,
quantity conversion and wider symbolic syntax, dynamics, existing renderer
81-phase telemetry mapping, debug cards, live matrix with the new kernel,
frozen 16-PDF benchmark, and video/scientific review. Synthetic unit tests
do not establish any live PDF improvement. The existing regression suite
is rerun independently. Do not promote this experiment.

References:
- https://docs.sympy.org/latest/modules/physics/units/dimensions.html
- https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.least_squares.html
- https://mujoco.readthedocs.io/en/3.3.4/XMLreference.html
