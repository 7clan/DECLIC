"""Attribution-first selection for the disputed source-review request."""
def select_source_review_model(primary,models,configured=None):
    def clean(s):return s.removeprefix("models/").strip()
    primary=clean(primary)
    eligible=sorted({clean(m["name"]) for m in models if isinstance(m.get("name"),str)
                     and "generateContent" in m.get("supportedGenerationMethods",[])
                     and clean(m["name"]).startswith("gemini-")
                     and clean(m["name"])!=primary})
    if configured and configured.strip():
        name=clean(configured)
        return name if name in eligible else None
    # Flash alternatives only by default, not a quality ranking. Actual
    # image and schema support must be established by a live request.
    flash=[m for m in eligible if "flash" in m and not any(s in m for s in ("image","tts","audio","embedding","robotics","live","experimental","exp-","-exp"))]
    for name in ("gemini-2.5-flash","gemini-3-flash-preview","gemini-3.5-flash","gemini-2.5-flash-lite"):
        if name in flash:return name
    return next((m for m in flash if not m.startswith(primary+"-") and not primary.startswith(m+"-")),None)
