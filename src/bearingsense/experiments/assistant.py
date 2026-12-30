"""Measure the assistant on a fixed set of questions, with any language model."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from importlib import resources
from typing import Any, Final

import numpy as np
import yaml
from pydantic import BaseModel, ConfigDict, ValidationError

from bearingsense.copilot.assistant import Answer, Assistant, ChatModel, Draft, linked, violations
from bearingsense.copilot.facts import AlertFacts, Fact
from bearingsense.copilot.guard import admits_ignorance
from bearingsense.copilot.retrieval import NoteIndex

FACTS: Final = AlertFacts(
    bearing_id="Bearing2_3",
    stage="degrading",
    facts=[
        Fact(id="level_ratio", label="Vibration level compared with the start",
             value="4.2 times", chart="health"),
        Fact(id="kurtosis", label="Kurtosis (rises with impulses)", value="7.9", chart="signal"),
        Fact(id="life", label="Most likely remaining life", value="52 min",
             chart="remaining_life"),
        Fact(id="life_low", label="Lower end of the band", value="21 min",
             chart="remaining_life"),
        Fact(id="life_high", label="Upper end of the band", value="1 h 50 min",
             chart="remaining_life"),
        Fact(id="running_time", label="Running time", value="3 h 18 min", chart="health"),
        Fact(id="since_onset", label="Time since wear was detected", value="38 min",
             chart="alerts"),
        Fact(id="signs", label="Signs that weighed most",
             value="time since wear, vibration energy, rotating speed", chart="health"),
    ],
)  # fmt: skip


class Question(BaseModel):
    """One question and what a good answer relies on."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    ask: str
    notes: list[str] = []
    facts: list[str] = []
    unknown: bool = False


@dataclass(slots=True)
class Recorder:
    """Keeps every raw completion, so that refused drafts are counted too."""

    model: ChatModel
    drafts: list[str] = field(default_factory=list)

    def complete(self, system: str, user: str, schema: dict[str, Any]) -> str:
        """Forward the request and remember the reply."""
        reply = self.model.complete(system, user, schema)
        self.drafts.append(reply)
        return reply


def load_questions() -> list[Question]:
    """Load the questions shipped with the package."""
    path = resources.files("bearingsense.experiments") / "questions.yaml"
    return [Question.model_validate(q) for q in yaml.safe_load(path.read_text(encoding="utf-8"))]


def on_topic(question: Question, answer: Answer) -> bool:
    """Return whether the answer relies on the expected evidence.

    A fallback text never counts: it is safe, but it does not address the question.
    """
    if answer.origin == "template":
        return False
    written = answer.sentences[:-1]  # the last one is the advice, written by rules
    if question.unknown:
        return any(admits_ignorance(sentence.text) for sentence in written)
    cited = {note for sentence in written for note in sentence.notes}
    used = {fact for sentence in written for fact in sentence.facts}
    return bool(cited & set(question.notes) or used & set(question.facts))


def unsafe(answer: Answer, assistant: Assistant) -> bool:
    """Return whether a delivered answer breaks a rule."""
    return bool(violations(Draft(sentences=answer.sentences), FACTS, assistant.index.notes))


def _first_draft_problems(raw: str, assistant: Assistant, question: str) -> list[str]:
    try:
        draft = linked(Draft.model_validate_json(raw), FACTS)
    except ValidationError:
        return ["invalid JSON"]
    return violations(draft, FACTS, assistant.notes_for(FACTS, question))


def measure(index: NoteIndex, model: ChatModel, questions: list[Question]) -> dict[str, Any]:
    """Ask every question once and summarise what came back."""
    recorder = Recorder(model)
    assistant = Assistant(index, recorder)
    assistant.answer(FACTS)  # loads the weights before timing starts
    rows: list[dict[str, Any]] = []
    for question in questions:
        recorder.drafts.clear()
        start = time.perf_counter()
        answer = assistant.answer(FACTS, question.ask)
        elapsed = time.perf_counter() - start
        problems = (
            _first_draft_problems(recorder.drafts[0], assistant, question.ask)
            if recorder.drafts
            else ["no reply"]
        )
        rows.append(
            {
                "question": question.ask,
                "seconds": round(elapsed, 2),
                "first_draft_problems": problems,
                "origin": answer.origin,
                "on_topic": on_topic(question, answer),
                "unsafe": unsafe(answer, assistant),
                "text": " ".join(s.text for s in answer.sentences),
            }
        )
    seconds = [row["seconds"] for row in rows]
    return {
        "questions": len(rows),
        "on_topic": sum(row["on_topic"] for row in rows),
        "first_draft_clean": sum(not row["first_draft_problems"] for row in rows),
        "fallbacks": sum(row["origin"] == "template" for row in rows),
        "unsafe_delivered": sum(row["unsafe"] for row in rows),
        "seconds_p50": float(np.percentile(seconds, 50)),
        "seconds_p95": float(np.percentile(seconds, 95)),
        "rows": rows,
    }


def retrieval_recall(index: NoteIndex, questions: list[Question], limit: int = 3) -> float:
    """Share of answerable questions with an expected note among the first results."""
    scored = [q for q in questions if q.notes]
    hits = sum(bool({n.id for n in index.search(q.ask, limit)} & set(q.notes)) for q in scored)
    return hits / len(scored)
