"""Opt-in local Kumo/PDF Studio endpoint."""
import asyncio
import os

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from .kumo_lessons import make_lesson
from .storage import one
from .pdf_limits import MAX_PAGE_INDEX

_busy = asyncio.Lock()


class KumoRequest(BaseModel):
    document_id: str = Field(min_length=1, max_length=100)
    page: int | None = Field(default=None, ge=0, le=MAX_PAGE_INDEX)
    lang: str = Field(default="en", pattern="^(fr|en|ar)$")
    use_kumo: bool = True


def install(app, user_from_token):
    @app.get("/api/studio/kumo/status")
    async def kumo_status(user=Depends(user_from_token)):
        path = os.getenv("DECLIC_KUMO_GGUF", "")
        return {"enabled": os.getenv("DECLIC_ENABLE_KUMO") == "1",
                "model_configured": bool((path and os.path.isfile(path)) or
                    (os.path.isdir(os.getenv("DECLIC_KUMO_HF_BASE", "")) and
                     os.path.isfile(os.getenv("DECLIC_KUMO_LORA", "")))),
                "scope": "local supported-beam PDF lessons"}

    @app.post("/api/studio/kumo/lesson")
    async def kumo_lesson(payload: KumoRequest, user=Depends(user_from_token)):
        if os.getenv("DECLIC_ENABLE_KUMO") != "1":
            raise HTTPException(403, "Local Kumo Studio is disabled on this server.")
        row = one("SELECT data FROM documents WHERE id=? AND user_id=?",
                  (payload.document_id, user["id"]))
        if not row:
            raise HTTPException(404, "Document not found")
        if _busy.locked():
            raise HTTPException(409, "A local lesson is already being prepared.")
        model = os.getenv("DECLIC_KUMO_GGUF") if payload.use_kumo else None
        async with _busy:
            try:
                return await asyncio.to_thread(make_lesson, row["data"], payload.page,
                                               payload.lang, model, payload.use_kumo)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
