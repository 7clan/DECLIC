import fitz
import pytest
from fastapi.testclient import TestClient
from app.main import app

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setenv("DECLIC_DB_PATH",str(tmp_path/"db.sqlite3"))
    with TestClient(app) as c:yield c

def test_reading_replay_sessions_and_privacy(client):
    def auth():return {"Authorization":"Bearer "+client.post("/api/auth/demo").json()["token"]}
    owner=auth(); other=auth()
    pdf=fitz.open();p=pdf.new_page();p.insert_text((50,50),"Reading activity.");data=pdf.tobytes();pdf.close()
    did=client.post("/api/documents",headers=owner,files={"file":("read.pdf",data,"application/pdf")}).json()["id"]
    base="/api/documents/"+did
    event={"page":0,"activity":"active","seconds":20,"event_id":"a"*32,"session_id":"b"*32}
    assert client.post(base+"/events",headers=owner,json=event).status_code==201
    assert client.post(base+"/events",headers=owner,json=event).json()["duplicate"]
    assert client.post(base+"/events",headers=owner,json={**event,"seconds":40}).status_code==409
    assert client.post(base+"/events",headers=other,json=event).status_code==404
    assert client.post(base+"/events",headers=owner,json={**event,"event_id":"c"*32,"session_id":"d"*32}).status_code==201
    result=client.get(base+"/analytics",headers=owner).json()
    assert result["total_seconds"]==40
    assert len(result["sessions"])==2
    assert client.get(base+"/analytics",headers=other).status_code==404
