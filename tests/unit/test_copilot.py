import json
from datetime import UTC, datetime

import httpx
import pytest

from bearingsense.copilot.assistant import Assistant, OpenAICompatible, draft_schema
from bearingsense.copilot.facts import AlertFacts, Fact
from bearingsense.copilot.guard import DISCLAIMER, names_a_part, unsupported_numbers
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
        reply("Fifty minutes are left."),
        reply("The outer ring is damaged."),
        reply("This is probably a cage defect."),
        reply("Plan now.", used=("invented",)),
        reply("Plan now.", notes=("invented",)),
        reply("Plan now.", notes=()),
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


def test_refused_draft_gets_one_corrected_attempt(index):
    model = Scripted(reply("About 99 min are left."), reply("About 52 min are left."))
    assert Assistant(index, model).answer(facts()).origin == "model"
    assert "number 99" in model.prompts[1]


@pytest.mark.parametrize("stage", ["healthy", "degrading", "critical"])
def test_template_uses_only_measured_values(index, stage):
    answer = Assistant(index).answer(facts(stage))
    text = " ".join(s.text for s in answer.sentences)
    assert unsupported_numbers(text, VALUES.values()) == []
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
    assert unsupported_numbers("4 times", VALUES.values()) == ["4"]
    assert unsupported_numbers("twice as high", VALUES.values()) == ["twice"]


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Which part is damaged?", "damaged-part"),
        ("Could the sensor cable be loose?", "sensor-check"),
        ("Should I add grease or check the lubricant?", "lubrication"),
        ("Why did the kurtosis fall?", "impulses"),
        ("How do I lock the machine and mount the replacement?", "replacement"),
        ("What does the interval mean?", "uncertainty"),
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
    order = draft(facts(stage), index.search("replacement"), now)
    assert order.priority == priority
    assert order.number == "WO-20260102-0304-1_3"
    assert order.status == "draft"
    assert not names_a_part(" ".join([order.summary, order.deadline, *order.tasks]))
    assert to_pdf(order).startswith(b"%PDF")


def test_a_draft_can_only_point_at_what_exists(index):
    found = index.search("interval")
    properties = draft_schema(facts(), found)["properties"]["sentences"]["items"]["properties"]
    assert properties["facts"]["items"]["enum"] == list(VALUES)
    assert properties["notes"]["items"]["enum"] == [note.id for note in found]
