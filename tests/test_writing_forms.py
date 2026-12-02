from launchpad.coach.writing import assemble, echo_lifts
from launchpad.runner import forms

from .conftest import PROFILE


def test_echo_lifts():
    ad = "You will translate the client's business needs into data solutions with Python and SQL."
    hits = echo_lifts("I translate the client's business needs into data solutions daily.", ad, ["Python", "SQL"])
    assert hits and "business needs into data" in hits[0]
    assert echo_lifts("I use Python and SQL for reporting.", ad, ["Python", "SQL"]) == []


def test_assemble_keeps_profile_facts():
    ai = {"summary": "s", "experience": [{"id": "E1", "highlights": [{"text": "Fixed tickets", "src": ["E1.H0"]},
                                                                    {"text": "Invented thing", "src": []}]},
                                         {"id": "E9", "highlights": []}],
          "skills": {"technical": ["Linux", "Kubernetes"]}, "certifications": ["CISSP"]}
    c = assemble(PROFILE, ai)
    assert len(c["experience"]) == 1 and c["experience"][0]["company"] == "EdTech Co"
    assert c["experience"][0]["highlights"] == ["Fixed tickets"]      # uncited line dropped
    assert c["skills"] == {"technical": ["Linux"]}                     # skill not in profile dropped
    assert c["certifications"] == []                                   # cert not in profile dropped


def test_form_answer_matching():
    raw = [{"id": "lp0", "tag": "input", "type": "text", "label": "First Name *", "required": True},
           {"id": "lp1", "tag": "input", "type": "radio", "name": "rtw", "label": "Do you have the right to work in Australia? *",
            "required": True, "option": "Yes"},
           {"id": "lp2", "tag": "input", "type": "radio", "name": "rtw", "label": "Do you have the right to work in Australia? *",
            "required": False, "option": "No"}]
    fields = forms.group_fields(raw)
    assert len(fields) == 2 and fields[1].options == ["Yes", "No"]
    assert forms.profile_answer(fields[0], forms.profile_values(PROFILE)) == "Alex"
    assert forms.bank_answer(fields[1], PROFILE["answers"]) == "Yes"
    assert forms.option_for("Yes, I do", ["Yes", "No"]) == "Yes"
    assert forms.option_for("Maybe", ["Yes", "No"]) is None
