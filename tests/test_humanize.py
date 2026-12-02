import json

from launchpad.coach.humanize import clean_punctuation, humanize_many, tells


def test_tells_found_and_clean_text_passes():
    ai = ("I am thrilled to apply. This role is not just a job but a calling. I hope this message finds you well "
          "and I'd love to delve into how I can leverage my skills.")
    found = tells(ai)
    assert any("stock AI words" in f for f in found) and "not-X-but-Y contrast" in found and "chatbot residue" in found
    plain = "I've worked weekends at a busy supermarket for a year and I'm free Thursday to Sunday."
    assert tells(plain) == []


def test_punctuation_always_cleaned():
    assert clean_punctuation("“Hi” -- it’s me") == '"Hi", it\'s me'


def test_rewrite_only_when_needed(fake_ai):
    out = humanize_many(["I can start Monday."], "email")
    assert out == ["I can start Monday."] and fake_ai.calls == []
    fake_ai.reply(json.dumps({"items": ["I'm keen to apply and can start Monday."]}))
    out = humanize_many(["I am thrilled to apply and can start Monday!!"], "email")
    assert out == ["I'm keen to apply and can start Monday."]
    call = fake_ai.calls[0]
    assert call["model"] == "claude-sonnet-5-5"
    assert any(b.get("cache_control") and "Humanizer" in b["text"] for b in call["system"])


def test_bad_shape_keeps_original(fake_ai):
    fake_ai.reply(json.dumps({"items": ["only one"]}))
    out = humanize_many(["I am thrilled to apply.", "Moreover, I delve deep."], "letter")
    assert out == ["I am thrilled to apply.", "Moreover, I delve deep."]
