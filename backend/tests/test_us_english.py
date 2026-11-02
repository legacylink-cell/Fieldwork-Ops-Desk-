# American English: AI output normalizer, old stored option values still accepted, US rule sent to every model call.
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402

load_dotenv("/app/backend/.env")
import tools  # noqa: E402
from core import us_spelling, US_RULE  # noqa: E402


def test_normalizer_safe_list_and_case():
    assert us_spelling("We apologise. Colour CENTRE cancelled, organisation, enrolment, per cent, towards") == \
        "We apologize. Color CENTER canceled, organization, enrollment, percent, toward"
    assert us_spelling("Our centres and favourite colours") == "Our centers and favorite colors"
    assert us_spelling("color center canceled") == "color center canceled"


def test_old_intent_value_still_accepted():
    assert tools.EmailDraftIn(email="Hi there", intent="Apologise").intent == "Apologise"
    assert tools.EmailDraftIn(email="Hi there", intent="Apologize").intent == "Apologize"
    assert tools.INTENTS["Apologise"] == tools.INTENTS["Apologize"] and "Apologize sincerely" in tools.INTENTS["Apologize"]


def test_us_rule_text():
    assert "American English" in US_RULE
