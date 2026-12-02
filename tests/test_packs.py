import json
from pathlib import Path

from launchpad.coach.packs import build_pack, emails_in_ad
from launchpad.db import Job, Outreach

AD = ("Graduate SOC Analyst. You will monitor alerts in our SIEM and support incident response. "
      "Requirements: degree in IT, customer communication. Apply or email careers@secco.example with questions.")


def router(kw):
    prompt = kw["messages"][0]["content"]
    if "Evaluate this job" in prompt:
        return json.dumps({"verdict": "good", "summary": "Fits a graduate with support experience.",
                           "requirements": [{"requirement": "Degree in IT", "importance": "must",
                                             "evidence": "Master of Cybersecurity", "match": "strong"}],
                           "keywords": ["SIEM", "incident response"], "stories": [], "gaps": []})
    if "Tailor the candidate's resume" in prompt:
        return json.dumps({"summary": "Cybersecurity student with a year of IT support.",
                           "experience": [{"id": "E1", "highlights": [{"text": "Resolved tickets for 10+ staff",
                                                                      "src": ["E1.H0"]}]}],
                           "skills": {"technical": ["Linux"]}})
    if "Write a cover letter" in prompt:
        return json.dumps({"recipient": "Dear Hiring Team,", "paragraphs": ["I'd like to apply.", "I ran support."]})
    if "You are the reviewer" in prompt:
        return json.dumps({"issues": [], "verdict": "ok"})
    if "LinkedIn messages" in prompt:
        return json.dumps({"note": "Hi, I'm an RMIT student.", "follow_up": "Thanks for connecting."})
    if "Write a short email" in prompt:
        return json.dumps({"subject": "SOC Analyst application", "body": "Hello, I've applied for the role."})
    return "{}"


def test_build_pack_end_to_end(fake_ai, db, profile):
    job = Job(key="p1", source="t", url="https://e.com/p1", title="Graduate SOC Analyst", company="SecCo",
              company_key="secco", lane="coach", is_it=True, status="ready", description=AD)
    db.add(job)
    db.commit()
    for _ in range(12):
        fake_ai.reply(router)
    pack = build_pack(db, job.id)
    assert pack.status == "ready", pack.error
    assert Path(pack.resume_pdf).exists() and Path(pack.cover_pdf).exists()
    assert pack.resume["experience"][0]["company"] == "EdTech Co"
    assert pack.review["ats"]["pages"] == 1
    assert pack.referral["note"].startswith("Hi") and len(pack.referral["searches"]) == 3
    mail = db.query(Outreach).filter_by(job_id=job.id).one()
    assert mail.target == "careers@secco.example" and mail.status == "draft"     # never sent without approval
    assert job.status == "pack"


def test_emails_only_from_the_ad():
    assert emails_in_ad("Contact jobs@acme.com or noreply@acme.com") == ["jobs@acme.com"]
    assert emails_in_ad("No address here") == []
