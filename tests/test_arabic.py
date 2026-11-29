from app.main import StudioRequest
from app.course_tools import QuizRequest
from app.formative import NewTask
from app.ai import search_sources,fallback_help
from app.studio import local_lesson
from app.engine import Beam
from app.concept_quiz import conceptual_questions
from app.voice import _VOICE_NAMES
from app.speech_stream import model_path,capabilities

def test_arabic_requests():
    assert StudioRequest(question="اشرح قانون نيوتن",lang="ar").lang=="ar"
    assert QuizRequest(lang="ar").lang=="ar"
    assert NewTask(document_id="d",page=0,lang="ar").lang=="ar"

def test_arabic_retrieval_and_local_guides():
    pages=[{"document_id":"d","title":"الميكانيكا","page":0,"content":"اتزان العارضة يتطلب توازن القوى والعزوم."}]
    assert search_sources(pages,"اشرح اتزان العارضة")[0]["page"]==0
    assert "عزم" in fallback_help("اشرح العزم",Beam(),"ar",[])["answer"]
    assert "العزم" in local_lesson("اشرح العزوم","ar",[])["steps"][1]["title"]
    assert all("عارضة" in q["prompt"] for q in conceptual_questions(4,lang="ar"))

def test_arabic_voice_configuration():
    assert _VOICE_NAMES["ar"]=="ar_JO-kareem-medium"
    assert "ar" in capabilities()
