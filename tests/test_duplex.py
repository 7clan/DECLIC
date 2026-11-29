import json
from test_api import client,auth

def test_continuous_socket_delivers_two_final_transcripts_without_reconnecting(client,auth,monkeypatch):
    from app import speech_stream
    monkeypatch.setattr(speech_stream,"available",lambda lang:True)
    monkeypatch.setattr(speech_stream,"recognizer",lambda lang:object())
    outputs=iter([{"type":"partial","text":"first"},{"type":"final","text":"first question"},{"type":"partial","text":"second"},{"type":"final","text":"second question"}])
    monkeypatch.setattr(speech_stream,"accept",lambda rec,data:next(outputs))
    monkeypatch.setattr(speech_stream,"finish",lambda rec:{"type":"final","text":""})
    with client.websocket_connect("/api/studio/listen",headers={"origin":"http://testserver"}) as ws:
        ws.send_json({"token":auth["Authorization"].split()[1],"lang":"en","continuous":True})
        assert ws.receive_json()["type"]=="ready"
        received=[]
        for _ in range(4):
            ws.send_bytes(b"\0\0"*100)
            received.append(ws.receive_json())
        assert [x["text"] for x in received if x["type"]=="final"]==["first question","second question"]
        ws.send_text("end")
        assert ws.receive_json()["type"]=="final"
