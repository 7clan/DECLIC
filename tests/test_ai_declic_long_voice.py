"""Bounded long-narration chunking and backend policy, no external calls."""
import asyncio
import re
import pytest
from app import voice

@pytest.mark.parametrize("lang,text",[
    ("en","The object moves while the image changes. "*24),
    ("fr","Le mouvement est déterminé par la distance. "*24),
    ("ar","يتغير موضع الصورة بينما يبقى الجسم في الحركة. "*23),
])
def test_long_text_retains_words_and_cues(lang,text):
    cues=[0,.13,.4,.65,.9]
    parts=voice.split_local_cues(text,cues)
    assert all(0<len(fragment)<=450 for fragment,_ in parts)
    assert " ".join(fragment for fragment,_ in parts).split()==text.split()
    assert sorted(f for _,positions in parts for f in positions)==sorted(cues)

def test_short_voice_path_unchanged():
    text="A short explanation about motion."
    assert voice.split_local_cues(text,[.2,.8])==voice.split_cues(text,[.2,.8])

def test_unbroken_token_preserved():
    text="A"*1100
    assert "".join(fragment for fragment,_ in voice.split_local_cues(text,[]))==text

def test_over_budget_rejected():
    with pytest.raises(ValueError):voice.split_local_cues("x"*1201,[])

def test_long_voice_keeps_local_backend_even_with_cloud_opt_in(monkeypatch):
    def local(text,lang,cues):
        assert len(text)>450
        return b"test", [{"at":0.,"time":0.}]
    async def no_cloud(*args,**kwargs):
        pytest.fail("Unexpected cloud speech request for bounded long narration")
    monkeypatch.setattr(voice,"_neural_render",local)
    monkeypatch.setattr(voice,"_gemini_render",no_cloud)
    monkeypatch.setattr(voice,"_openrouter_render",no_cloud)
    audio,marks,backend=asyncio.run(voice.synthesize_preferred("A moving part. "*65,"en",[],cloud=True))
    assert audio==b"test" and backend=="piper-neural" and marks==[{"at":0.,"time":0.}]
