"""Attribution-first availability routing for disputed source review only."""
import httpx

def select_source_review_models(primary,models,configured=None):
    def clean(s):return s.removeprefix("models/").strip()
    primary=clean(primary)
    eligible=sorted({clean(m["name"]) for m in models if isinstance(m.get("name"),str)
                     and "generateContent" in m.get("supportedGenerationMethods",[])
                     and clean(m["name"]).startswith("gemini-")
                     and clean(m["name"])!=primary})
    flash=[m for m in eligible if "flash" in m and not any(s in m for s in ("image","tts","audio","embedding","robotics","live","experimental","exp-","-exp"))
           and not m.startswith(primary+"-") and not primary.startswith(m+"-")]
    preferred=("gemini-2.5-flash","gemini-3-flash-preview","gemini-3.5-flash","gemini-2.5-flash-lite")
    ranked=[m for m in preferred if m in flash]+[m for m in flash if m not in preferred]
    if configured and configured.strip():
        name=clean(configured)
        if name not in eligible:return []
        ranked=[name]+[m for m in ranked if m!=name]
    return ranked

def select_source_review_model(primary,models,configured=None):
    ranked=select_source_review_models(primary,models,configured)
    return ranked[0] if ranked else None

def unavailable_model_response(response):
    """404 or explicit model-unavailable 400; not malformed input, auth or quota."""
    if response.status_code==404:return True
    if response.status_code!=400:return False
    try:
        error=response.json().get("error",{})
        message=str(error.get("message","")).lower()
        status=str(error.get("status","")).upper()
    except (ValueError,AttributeError):return False
    return status=="NOT_FOUND" or ("model" in message and any(x in message for x in ("not found","does not exist","not supported for generatecontent","not available","is not supported for api version")))

def try_source_review_models(candidates,request,limit=4):
    """One explicitly attributed review request per candidate. Only availability
    errors advance the cascade. No primary-model or provider substitution.
    """
    attempts=[]
    for model in candidates[:limit]:
        try:
            result=request(model)
            attempts.append({"model":model,"http_status":200,"status":"response_validated"})
            return result,{"status":"response_validated","selected_model":model,"attempts":attempts}
        except httpx.HTTPStatusError as exc:
            retry=unavailable_model_response(exc.response)
            attempts.append({"model":model,"http_status":exc.response.status_code,
                             "status":"model_unavailable" if retry else "request_failed","error":type(exc).__name__})
            if not retry:return None,{"status":"request_failed","selected_model":None,"attempts":attempts}
        except Exception as exc:
            attempts.append({"model":model,"status":"request_failed","error":type(exc).__name__})
            return None,{"status":"request_failed","selected_model":None,"attempts":attempts}
    return None,{"status":"unavailable","selected_model":None,"attempts":attempts,
                 "reason":"No successful alternate model within bounded availability cascade"}
