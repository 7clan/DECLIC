"""Model-isolation experiment; preserve the historical generator and router.

Never route a single-model experiment to another model. The provider's
quota/error behavior remains authoritative. No additional retries or keys.
"""
import os
from scripts import studio3d_master_fresh_server as base
from scripts.gemini_quota_fallback import GeminiFallback
policy=os.environ["DECLIC_MODEL_EXPERIMENT"]
assert policy in ("primary-only","fallback-only","alternate-only")
class IsolatedModel(GeminiFallback):
    def __init__(self,models):
        selected={"primary-only":"gemini-3.5-flash-lite","fallback-only":"gemini-3.1-flash-lite","alternate-only":"gemini-3.6-flash"}[policy]
        super().__init__(models=(selected,))
base.GeminiFallback=IsolatedModel
# A narrowly scoped output-budget ablation; original prompts and source
# bytes are unchanged. No extra requests, retries, or credentials.
geometry_budget=int(os.getenv("DECLIC_GEOMETRY_BUDGET","0"))
assert geometry_budget in (0,12000)
original=base.providers.route
async def budget_route(prompt,validator,budget=3000,**kwargs):
    text=str(prompt)
    geometry=kwargs.get("role")=="custom3d" and text.startswith(("Construct a detailed, recognizable original model","Append ONLY missing declared components","Correct ONLY the failing component module"))
    if geometry and geometry_budget:budget=max(budget,geometry_budget)
    return await original(prompt,validator,budget,**kwargs)
base.providers.route=budget_route
app=base.app
