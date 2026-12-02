from launchpad.coach.resumes import ats_check, base_content, render, render_letter

from .conftest import PROFILE


def test_variant_resume_renders_and_reads_back():
    c = base_content(PROFILE, "retail")
    assert c["experience"][0]["company"] == "Supermarket Co"
    pdf = render(PROFILE, c, "retail_test")
    check = ats_check(pdf, PROFILE, ["customer service", "forklift"])
    assert check["ok"] and check["pages"] == 1 and check["keywords_missing"] == ["forklift"]


def test_it_variant_and_letter():
    c = base_content(PROFILE, "it")
    assert c["experience"][0]["company"] == "EdTech Co"
    assert render_letter(PROFILE, ["One.", "Two $5 #tag *x*"], "Dear Hiring Team", "letter_test").exists()
