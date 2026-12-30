import json
import re
from datetime import UTC, datetime

import httpx
import pytest

from bearingsense.copilot.assistant import Assistant, OpenAICompatible, draft_schema
from bearingsense.copilot.facts import AlertFacts, Fact
from bearingsense.copilot.guard import (
    DISCLAIMER,
    names_a_part,
    promises,
    swapped_values,
    unsupported_numbers,
)
from bearingsense.copilot.retrieval import NoteIndex, load_notes, tokenize
from bearingsense.copilot.work_order import draft, to_pdf

VALUES = {
    "level_ratio": "4.2 times",
    "since_onset": "38 min",
    "kurtosis": "7.9",
    "life": "52 min",
    "life_low": "21 min",
    "life_high": "1 h 50 min",
}


def facts(stage="degrading") -> AlertFacts:
    items = [Fact(id=k, label=k, value=v, chart="health") for k, v in VALUES.items()]
    return AlertFacts(bearing_id="Bearing1_3", stage=stage, facts=items)


class Scripted:
    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def complete(self, system, user, schema):
        self.prompts.append(user)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def reply(text, used=("life",), notes=("planning",)) -> str:
    return json.dumps({"sentences": [{"text": text, "facts": list(used), "notes": list(notes)}]})


@pytest.fixture(scope="module")
def index() -> NoteIndex:
    return NoteIndex(load_notes())


def test_good_draft_is_kept_with_its_citation(index):
    answer = Assistant(index, Scripted(reply("About 52 min are left."))).answer(facts())
    assert answer.origin == "model"
    assert answer.citations[0].id == "planning"
    assert answer.limitation == DISCLAIMER


@pytest.mark.parametrize(
    "bad",
    [
        reply("About 53 min are left."),
        reply("The level doubled."),
        reply("The bearing has 52 h left."),
        reply("One hour is left."),
        reply("It fails within hours."),
        reply("Fifty minutes are left."),
        reply("The outer ring is damaged."),
        reply("This is probably a cage defect."),
        reply("Plan now.", used=("invented",)),
        reply("Plan now.", notes=("invented",)),
        reply("Plan now.", used=(), notes=()),
        "not json",
        '{"sentences": []}',
        httpx.ConnectError("down"),
        httpx.ReadTimeout("slow"),
    ],
)
def test_bad_drafts_never_reach_the_user(index, bad):
    model = Scripted(bad, bad)
    answer = Assistant(index, model).answer(facts())
    assert answer.origin == "template"
    assert len(model.prompts) == 2
    assert answer.citations


def test_a_stated_value_is_linked_to_its_fact_and_the_rules_add_the_advice(index):
    answer = Assistant(index, Scripted(reply("About 52 min are left.", used=()))).answer(facts())
    assert answer.sentences[0].facts == ["life"]
    assert answer.sentences[-1].text == facts().advice
    assert "planning" in [citation.id for citation in answer.citations]


def test_notes_never_teach_a_part_name(index):
    assert not [note.id for note in index.notes if names_a_part(note.text)]


def test_refused_draft_gets_one_corrected_attempt(index):
    model = Scripted(reply("About 99 min are left."), reply("About 52 min are left."))
    assert Assistant(index, model).answer(facts()).origin == "model"
    assert "99 min is not the value of a cited fact" in model.prompts[1]


@pytest.mark.parametrize("stage", ["healthy", "degrading", "critical"])
def test_template_uses_only_measured_values(index, stage):
    answer = Assistant(index).answer(facts(stage))
    text = " ".join(s.text for s in answer.sentences)
    for sentence in answer.sentences:
        assert unsupported_numbers(sentence.text, [VALUES[i] for i in sentence.facts]) == []
    assert not names_a_part(text)
    assert answer.origin == "template"


@pytest.mark.parametrize(
    "text",
    [
        "The outer race is worn", "inner ring spalling", "a ball defect", "broken cage",
        "rolling-element damage", "The raceways show pitting", "Outer-ring fault", "one roller",
    ],
)  # fmt: skip
def test_part_names_are_caught(text):
    assert names_a_part(text)


@pytest.mark.parametrize(
    "text", ["during the test", "bearing wear", "bracing", "The string", DISCLAIMER]
)
def test_ordinary_words_are_not_parts(text):
    assert not names_a_part(text)


def test_numbers_must_match_exactly():
    assert unsupported_numbers("52 min and 1 h 50 min", VALUES.values()) == []
    assert unsupported_numbers("52 minutes, 1 hour and 50 minutes", VALUES.values()) == []
    assert unsupported_numbers("Bearing1_3 is at 4.2x, only one axis rose", VALUES.values()) == []


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("4 times", ["4 times"]), ("twice as high", ["twice"]), ("52 h left", ["52 h"]),
        ("52 left", ["52"]), ("between 1 and 3 days", ["1", "3 day"]), ("1 min", ["1 min"]),
        ("ten hours", ["10 h"]), ("One hour is left", ["1 h"]), ("a few hours", ["a few hours"]),
        ("50 min", ["50 min"]), ("52 %", ["52 %"]), ("within days", ["within days"]),
    ],
)  # fmt: skip
def test_a_number_needs_its_unit(text, found):
    assert unsupported_numbers(text, VALUES.values()) == found


@pytest.mark.parametrize("body", [{"choices": []}, {}, {"choices": None}, []])
def test_malformed_replies_fall_back_to_rules(index, body):
    client = OpenAICompatible("http://llm/v1", "m")
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json=body))
    client.client = httpx.Client(base_url="http://llm/v1", transport=transport)
    assert Assistant(index, client).answer(facts()).origin == "template"


def test_search_survives_a_stopped_embedding_server():
    def embed(texts):
        if len(texts) == 1:
            raise httpx.ConnectError("down")
        return [[1.0, 0.0] for _ in texts]

    found = NoteIndex(load_notes(), embed).search("Could the sensor cable be loose?")
    assert "sensor-check" in [note.id for note in found]


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Which part is damaged?", "damaged-part"),
        ("Could the sensor cable be loose?", "sensor-check"),
        ("Should I add grease or check the lubricant?", "lubrication"),
        ("Why did the kurtosis fall?", "impulses"),
        ("How do I lock the machine and mount the replacement?", "replacement"),
        ("What does the band mean?", "uncertainty"),
        ("Is a stable temperature a good sign?", "temperature"),
    ],
)
def test_search_finds_the_right_note(index, question, expected):
    assert expected in [note.id for note in index.search(question)]


def test_search_handles_unknown_words(index):
    assert index.search("zzz qqq") == []
    assert tokenize("The Bearings is") == ["bearing"]


def test_embeddings_are_fused_with_words():
    notes = load_notes()
    target = next(i for i, n in enumerate(notes) if n.id == "keep-the-part")

    def embed(texts):
        if len(texts) == 1:
            return [[1.0 if i == target else 0.0 for i in range(len(notes))]]
        return [[1.0 if i == j else 0.01 for i in range(len(notes))] for j in range(len(texts))]

    assert NoteIndex(notes, embed).search("zzz", 1)[0].id == "keep-the-part"


def test_every_note_has_a_source_and_unique_id():
    notes = load_notes()
    assert len({n.id for n in notes}) == len(notes)
    assert all(n.source and n.title and len(n.text) > 80 for n in notes)


def test_client_speaks_the_openai_protocol():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"], seen["key"] = request.url.path, request.headers.get("authorization")
        if request.url.path.endswith("embeddings"):
            return httpx.Response(200, json={"data": [{"embedding": [1.0, 0.0]}]})
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    client = OpenAICompatible("http://llm/v1", "m", "k")
    client.client = httpx.Client(
        base_url="http://llm/v1",
        headers=client.client.headers,
        transport=httpx.MockTransport(handler),
    )
    assert client.complete("s", "u", {}) == "{}"
    assert seen == {"path": "/v1/chat/completions", "key": "Bearer k"}
    assert client.embed("e", ["x"]) == [[1.0, 0.0]]


@pytest.mark.parametrize(
    ("stage", "priority"), [("healthy", "planned"), ("degrading", "high"), ("critical", "urgent")]
)
def test_work_order_and_pdf(index, stage, priority):
    now = datetime(2026, 1, 2, 3, 4, tzinfo=UTC)
    order = draft(facts(stage), index.search("replacement"), 1500, now, "Measured. " * 12)
    assert order.priority == priority
    assert order.number == "WO-20260102-030400-1_3-1500"
    assert draft(facts(stage), [], 1501, now).number != order.number
    assert order.status == "draft"
    assert not names_a_part(" ".join([order.summary, order.deadline, *order.tasks]))
    pdf = to_pdf(order)
    assert pdf.startswith(b"%PDF")
    assert len(re.findall(rb"/Type /Page\b(?!s)", pdf)) == 1


def test_the_machine_is_locked_before_anyone_works_on_it(index):
    order = draft(facts("critical"), index.search("replacement"), 9)
    assert "lock" in order.tasks[0]
    assert "nothing can move" in order.tasks[1]
    assert order.deadline.startswith("Stop the machine")
    assert "21 min" in order.deadline
    assert "Order the part" in facts("degrading").advice
    assert "No replacement" in facts("healthy").advice


def test_a_draft_can_only_point_at_what_exists(index):
    found = index.search("band")
    properties = draft_schema(facts(), found)["properties"]["sentences"]["items"]["properties"]
    assert properties["facts"]["items"]["enum"] == list(VALUES)
    assert properties["notes"]["items"]["enum"] == [note.id for note in found]


def test_work_order_explains_an_alert_on_a_quiet_bearing(index):
    loud = facts("critical")
    quiet = loud.model_copy(
        update={
            "facts": [
                fact.model_copy(update={"value": "0.7 times"}) if fact.id == "level_ratio" else fact
                for fact in loud.facts
            ]
        }
    )
    assert "quieter" not in draft(loud, [], 9).summary
    assert draft(quiet, [], 9).summary.endswith("A quieter bearing is not a repaired one.")
    assert "52 min, between 21 min and 1 h 50 min" in draft(quiet, [], 9).summary


def test_a_ratio_is_never_written_as_an_increase(index):
    model = Scripted(reply("The vibration level has risen by 4.2 times.", used=["level_ratio"]))
    answer = Assistant(index, model).answer(facts())
    assert answer.sentences[0].text == "The vibration level has risen to 4.2 times."


@pytest.mark.parametrize(
    ("text", "refused"),
    [
        ("You can run for 21 min.", True),
        ("It will still last 52 min.", True),
        ("Yes, several defects are present.", True),
        ("The data does not show how long the bearing will run.", False),
        ("The most likely remaining life is 52 min.", False),
        ("Several parts can wear together.", False),
        ("Yesterday's reference is not available.", False),
    ],
)
def test_a_draft_never_promises(text, refused):
    assert promises(text) is refused


@pytest.mark.parametrize(
    "text",
    [
        "No need to stop: it can safely run for 1 h 50 min.",
        "No, you can keep running.",
        "It is safe to run for 52 min.",
        "You do not need to stop the machine.",
    ],
)
def test_a_no_elsewhere_does_not_hide_a_promise(text):
    assert promises(text)


@pytest.mark.parametrize(
    "text",
    [
        "The data does not show how long it can run.",
        "It is not safe to keep running.",
        "It is unknown whether the machine can continue.",
    ],
)
def test_saying_that_something_is_unproven_is_allowed(text):
    assert not promises(text)


@pytest.mark.parametrize(
    ("text", "wrong"),
    [
        ("Wear was detected 52 min ago.", ["52 min"]),
        ("The lower end of the band is 1 h 50 min.", ["1 h 50 min"]),
        ("The upper end is 21 min.", ["21 min"]),
        ("It has been running for 38 min.", ["38 min"]),
        ("About 38 min are left.", ["38 min"]),
        ("Between 21 min and 52 min are left.", ["52 min"]),
        ("Wear was detected 38 min ago, and 52 min are left.", []),
        ("The most likely remaining life is 52 min, between 21 min and 1 h 50 min.", []),
        ("The upper end of the band is 1 h 50 min; the lower end is 21 min.", []),
        ("Plan before the lower end of the band, which is 21 min.", []),
    ],
)
def test_a_value_keeps_its_meaning(text, wrong):
    values = {**VALUES, "since_onset": "38 min", "running_time": "6 h 12 min"}
    assert swapped_values(text, values) == wrong


@pytest.mark.parametrize("words", ["ninety minutes", "seventy hours", "fourteen days"])
def test_numbers_in_words_are_checked(words):
    assert unsupported_numbers(f"About {words} are left.", VALUES.values())


def test_only_a_rise_by_a_ratio_is_corrected(index):
    text = "The start level multiplied by 4.2 times."
    answer = Assistant(index, Scripted(reply(text, used=["level_ratio"]))).answer(facts())
    assert answer.sentences[0].text == text


def test_a_ratio_is_not_written_as_a_difference(index):
    text = "Vibration is 4.2 times higher than at the start."
    answer = Assistant(index, Scripted(reply(text, used=["level_ratio"]))).answer(facts())
    assert answer.sentences[0].text == "Vibration is 4.2 times as high as at the start."
