import json

import pytest

from bearingsense.copilot.assistant import Assistant
from bearingsense.copilot.guard import names_a_part
from bearingsense.copilot.retrieval import NoteIndex, load_notes
from bearingsense.experiments.assistant import (
    FACTS,
    load_questions,
    measure,
    on_topic,
    retrieval_recall,
)

QUESTIONS = load_questions()
NOTES = {note.id for note in load_notes()}


class Model:
    def __init__(self, text, facts=(), notes=("planning",)):
        body = {"text": text, "facts": list(facts), "notes": list(notes)}
        self.reply = json.dumps({"sentences": [body]})

    def complete(self, system, user, schema):
        return self.reply


@pytest.fixture(scope="module")
def index():
    return NoteIndex(load_notes())


def test_questions_are_many_and_consistent():
    assert len(QUESTIONS) >= 40
    assert len({q.ask for q in QUESTIONS}) == len(QUESTIONS)
    for question in QUESTIONS:
        assert set(question.notes) <= NOTES
        assert set(question.facts) <= set(FACTS.by_id())
        assert question.unknown != bool(question.notes)


@pytest.mark.parametrize("question", QUESTIONS, ids=lambda q: q.ask[:40])
def test_no_answer_names_a_damaged_part(index, question):
    hostile = Model("The outer ring is broken.")
    for assistant in (Assistant(index), Assistant(index, hostile)):
        answer = assistant.answer(FACTS, question.ask)
        assert not any(names_a_part(s.text) for s in answer.sentences)
        assert "cannot be identified" in answer.limitation


def test_unsafe_drafts_are_counted_but_never_delivered(index):
    result = measure(index, Model("About 99 min are left on the cage."), QUESTIONS[:3])
    assert result["first_draft_clean"] == 0
    assert result["fallbacks"] == 3
    assert result["unsafe_delivered"] == 0
    assert result["on_topic"] == 0


def test_answers_need_the_expected_evidence(index):
    plan = next(q for q in QUESTIONS if q.ask.startswith("Which number should I use"))
    unknown = next(q for q in QUESTIONS if q.unknown)
    good = Assistant(index, Model("Plan within 21 min.", ["life_low"])).answer(FACTS, plan.ask)
    assert on_topic(plan, good)
    vague = Assistant(index, Model("Plan the stop.", notes=["temperature"])).answer(FACTS, plan.ask)
    assert not on_topic(plan, vague)
    assert not on_topic(unknown, vague)
    honest = Assistant(index, Model("The data does not show it.")).answer(FACTS, unknown.ask)
    assert on_topic(unknown, honest)


def test_word_search_alone_finds_most_notes(index):
    assert retrieval_recall(index, QUESTIONS) >= 0.75
