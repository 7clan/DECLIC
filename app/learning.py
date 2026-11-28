"""Evidence-based, intentionally simple rules: no unsupported risk prediction."""
from collections import defaultdict
from datetime import date,datetime,timedelta,timezone
import json
from .engine import CONCEPTS
from .storage import all_rows

RESOURCES = [
    {"id":"mit", "topic":"support_reactions", "title":"MIT OpenCourseWare — Engineering Mechanics: Statics", "publisher":"MIT OpenCourseWare", "type":"Cours universitaire", "url":"https://ocw.mit.edu/courses/1-050-solid-mechanics-fall-2004/", "desc":"Bases de l'équilibre et de la mécanique des structures.", "lang":"en"},
    {"id":"openstax", "topic":"force_balance", "title":"OpenStax University Physics — Static Equilibrium", "publisher":"OpenStax", "type":"Manuel libre", "url":"https://openstax.org/books/university-physics-volume-1/pages/12-1-conditions-for-static-equilibrium", "desc":"Conditions d'équilibre des forces et des moments.", "lang":"en"},
    {"id":"phET", "topic":"moment_equilibrium", "title":"PhET — Balancing Act", "publisher":"University of Colorado Boulder", "type":"Simulation", "url":"https://phet.colorado.edu/en/simulations/balancing-act", "desc":"Explorer visuellement l'influence des bras de levier.", "lang":"multi"},
    {"id":"mechanics", "topic":"load_transfer", "title":"MIT OpenCourseWare — Mechanics of Materials", "publisher":"MIT OpenCourseWare", "type":"Cours universitaire", "url":"https://ocw.mit.edu/courses/1-050-solid-mechanics-fall-2004/", "desc":"Approfondir le raisonnement mécanique avec de nouveaux cas.", "lang":"en"},
]


def profile(user_id, exam_date=None):
    rows = all_rows("SELECT stage,concept,correct,misconception,created_at FROM attempts WHERE user_id=? ORDER BY created_at DESC", (user_id,))
    by_concept = defaultdict(list)
    mistakes = defaultdict(int)
    for row in rows:
        by_concept[row["concept"]].append(row)
        if row["misconception"]:
            mistakes[row["misconception"]] += 1
    concepts=[]
    for item in CONCEPTS:
        subset=by_concept.get(item["id"], [])[:8]
        if subset:
            weights=[3 if r["stage"]=="transfer" else 1 for r in subset]
            score=round(100*(sum(w * r["correct"] for w,r in zip(weights, subset))+1)/(sum(weights)+2))
        else:
            score=None
        concepts.append({**item, "mastery":score, "attempts":len(by_concept.get(item["id"], [])), "status": "new" if score is None else "strong" if score>=80 else "developing" if score>=55 else "review"})
    primary=sorted(concepts,key=lambda c:(c["mastery"] if c["mastery"] is not None else 42, -c["importance"]))[0]
    repeat=[{"key":k,"count":v} for k,v in sorted(mistakes.items(),key=lambda kv:-kv[1]) if v>=2]
    days=None
    if exam_date:
        try: days=(date.fromisoformat(exam_date)-date.today()).days
        except ValueError: pass
    priority_kind="urgent" if days is not None and 0<=days<=3 else "normal"
    measured=[c for c in concepts if c["mastery"] is not None]
    return {
        "concepts":concepts,"attempt_count":len(rows),"average_mastery":round(sum(c["mastery"] for c in measured)/len(measured)) if measured else None,
        "strong_count":sum(c["status"]=="strong" for c in concepts),
        "repeat_mistakes":repeat,"days_until_exam":days,
        "priority": {"concept":primary["id"],"name_fr":primary["fr"],"name_en":primary["en"],"urgency":priority_kind,
            "steps_fr":[f"Revoir : {primary['fr']}","Prédire les réactions sans afficher la solution","Résoudre un nouveau cas indépendant"],
            "steps_en":[f"Review: {primary['en']}","Predict reactions before seeing the solution","Solve a new case independently"]},
        "alerts": [{"kind":"recurring","misconception":m["key"],"count":m["count"]} for m in repeat],
    }


def resources_for(profile_data):
    target=profile_data["priority"]["concept"]
    return sorted(RESOURCES,key=lambda r: 0 if r["topic"]==target else 1)

def study_plan(profile_data, minutes=30):
    """Allocate a bounded daily session from observed evidence, not a grade forecast."""
    minutes=max(10,min(120,int(minutes)))
    ordered=sorted(profile_data["concepts"],key=lambda c:(c["mastery"] if c["mastery"] is not None else 42,-c["importance"],c["id"]))
    urgent=profile_data["priority"]["urgency"]=="urgent"
    first,second=ordered[:2]
    review=max(3,round(minutes*.3))
    practice=max(4,round(minutes*(.5 if urgent else .4)))
    recall=minutes-review-practice
    return {"minutes":minutes,"urgent":urgent,"tasks":[
      {"concept":first["id"],"minutes":review,"fr":"Revoir : "+first["fr"],"en":"Review: "+first["en"],"view":"discover"},
      {"concept":first["id"],"minutes":practice,"fr":"Pratiquer : "+first["fr"],"en":"Practice: "+first["en"],"view":"lab"},
      {"concept":second["id"],"minutes":recall,"fr":"Expliquer et se tester : "+second["fr"],"en":"Explain and self-test: "+second["en"],"view":"studio"}
    ],"note_fr":"Plan indicatif fondé sur les essais récents, pas une prédiction de note.","note_en":"Suggested plan based on recent attempts, not a grade prediction."}

def course_review(user_id, today=None):
    """Observed course quiz performance, separated from statics mastery.
    A simple review schedule, not calibrated knowledge or exam prediction."""
    today=today or datetime.now(timezone.utc).date()
    docs={d["id"]:d["title"] for d in all_rows("SELECT id,title FROM documents WHERE user_id=?",(user_id,))}
    rows=all_rows("SELECT questions,results,created_at FROM quizzes WHERE user_id=? AND results IS NOT NULL ORDER BY created_at ASC",(user_id,))
    subjects={}
    for row in rows:
        qs={q["id"]:q for q in json.loads(row["questions"])}
        batch=defaultdict(list)
        for item in json.loads(row["results"]).get("results",[]):
            q=qs.get(item["id"],{});did=q.get("document_id")
            if did not in docs or q.get("retry"):continue
            batch[did].append(bool(item["correct"]))
        for did,answers in batch.items():
            item=subjects.setdefault(did,{"document_id":did,"title":docs[did],"correct":0,"total":0,"streak":0})
            item["correct"]+=sum(answers);item["total"]+=len(answers)
            item["streak"]=min(4,item["streak"]+1) if sum(answers)/len(answers)>=.8 else 0
            item["last_review"]=row["created_at"][:10]
            interval=[1,3,7,14,30][item["streak"]]
            item["next_review"]=(date.fromisoformat(item["last_review"])+timedelta(days=interval)).isoformat()
    for item in subjects.values():
        item["due"]=item["next_review"]<=today.isoformat()
    return sorted(subjects.values(),key=lambda x:(not x["due"],x["next_review"],x["title"]))

def topic_review(user_id,today=None):
    """Subject-independent page-level retrieval evidence, not a calibrated concept model.
    Decays only the illustrative review-priority estimate; raw observations are retained."""
    import math
    today=today or datetime.now(timezone.utc).date()
    docs={d["id"]:d["title"] for d in all_rows("SELECT id,title FROM documents WHERE user_id=?",(user_id,))}
    rows=all_rows("SELECT questions,results,created_at FROM quizzes WHERE user_id=? AND results IS NOT NULL ORDER BY created_at ASC",(user_id,))
    topics={}
    for row in rows:
        qs={q["id"]:q for q in json.loads(row["questions"])}
        day=date.fromisoformat(row["created_at"][:10])
        for item in json.loads(row["results"]).get("results",[]):
            q=qs.get(item["id"],{});did=q.get("document_id");page=q.get("page")
            if did not in docs or page is None or q.get("retry"):continue
            key=(did,page)
            topic=topics.setdefault(key,{"document_id":did,"title":docs[did],"page":page,"correct":0,"total":0,"last":day,"prompt":q["prompt"],"days":set()})
            topic["total"]+=1;topic["correct"]+=bool(item["correct"]);topic["last"]=day;topic["days"].add(day)
    for row in all_rows("SELECT document_id,page,task,feedback,created_at FROM formative_tasks WHERE user_id=? AND feedback IS NOT NULL",(user_id,)):
        key=(row["document_id"],row["page"])
        if key[0] not in docs:continue
        topic=topics.setdefault(key,{"document_id":key[0],"title":docs[key[0]],"page":key[1],"correct":0,"total":0,"last":date.fromisoformat(row["created_at"][:10]),"prompt":json.loads(row["task"])["question"],"days":set()})
        topic.setdefault("formative_feedback",[]).extend(c["status"] for c in json.loads(row["feedback"])["criteria"])
    for topic in topics.values():
        days=len(topic.pop("days"));age=max(0,(today-topic.pop("last")).days)
        n=topic["total"];c=topic["correct"]
        interval=1 if n==0 or c/n<.6 else min(30,2**min(5,days))
        topic["review_interval_days"]=interval;topic["days_since_practice"]=age;topic["due"]=age>=interval or n==0
        topic["review_priority"]=round(100*(1-((c+1)/(n+2))*math.exp(-age/max(1,interval))),1) if n else None
    return sorted(topics.values(),key=lambda t:(not t["due"],-(t["review_priority"] or 0),t["title"],t["page"]))[:60]

def concept_review(user_id,today=None):
    """Optional AI labels group observed answers; simple Bayesian retrieval estimate.
    Parameters are illustrative, not calibrated on DÉCLIC learners."""
    from math import exp
    today=today or datetime.now(timezone.utc).date()
    docs={d["id"]:d["title"] for d in all_rows("SELECT id,title FROM documents WHERE user_id=?",(user_id,))}
    rows=all_rows("SELECT questions,results,created_at FROM quizzes WHERE user_id=? AND results IS NOT NULL ORDER BY created_at ASC",(user_id,))
    concepts={}
    for row in rows:
        day=date.fromisoformat(row["created_at"][:10])
        qs={q["id"]:q for q in json.loads(row["questions"])}
        for answer in json.loads(row["results"]).get("results",[]):
            q=qs.get(answer["id"],{});did=q.get("document_id");label=q.get("concept")
            if did not in docs or not isinstance(label,str) or not label.strip() or q.get("retry"):continue
            # Scope labels to a course to avoid conflating homonyms across subjects.
            key=(did," ".join(label.split()).casefold())
            c=concepts.setdefault(key,{"document_id":did,"title":docs[did],"concept":label,"correct":0,"total":0,"pages":set(),"probability":.5,"last":day,"days":set()})
            elapsed=max(0,(day-c["last"]).days)
            prior=.5+(c["probability"]-.5)*exp(-elapsed/14)
            correct=bool(answer["correct"])
            likelihood_known=.9 if correct else .1
            likelihood_unknown=.25 if correct else .75
            posterior=prior*likelihood_known/(prior*likelihood_known+(1-prior)*likelihood_unknown)
            c["probability"]=posterior+(1-posterior)*.08
            c["total"]+=1;c["correct"]+=correct;c["pages"].add(q["page"]);c["last"]=day;c["days"].add(day)
    for c in concepts.values():
        age=max(0,(today-c.pop("last")).days);days=len(c.pop("days"))
        c["pages"]=sorted(c["pages"]);p=c.pop("probability")
        c["retrieval_estimate"]=round(100*(.5+(p-.5)*exp(-age/14)),1)
        c["interval_days"]=min(30,2**min(5,days)) if c["correct"]/c["total"]>=.8 else 1
        c["due"]=age>=c["interval_days"]
    return sorted(concepts.values(),key=lambda c:(not c["due"],c["retrieval_estimate"],c["concept"]))[:60]
