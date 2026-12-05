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
app=base.app
