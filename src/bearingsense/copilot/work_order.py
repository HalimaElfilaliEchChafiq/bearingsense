"""Draft work order and its printable PDF."""

from __future__ import annotations

from datetime import UTC, datetime
from io import BytesIO
from typing import Literal
from xml.sax.saxutils import escape

from pydantic import BaseModel, Field
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from bearingsense.copilot.facts import AlertFacts
from bearingsense.copilot.guard import DISCLAIMER
from bearingsense.copilot.retrieval import Note

Priority = Literal["planned", "high", "urgent"]
PRIORITY: dict[str, Priority] = {"healthy": "planned", "degrading": "high", "critical": "urgent"}

# Below this multiple of its early level, a worn bearing sounds normal again.
QUIET_LEVEL = 1.2
INK = colors.HexColor("#1B2430")
RULE = colors.HexColor("#C9D0D8")


class WorkOrder(BaseModel):
    """A draft for a technician, who decides."""

    number: str
    bearing_id: str
    created_at: datetime
    priority: Priority
    summary: str
    deadline: str
    evidence: list[tuple[str, str]]
    tasks: list[str] = Field(min_length=1)
    limitation: str = DISCLAIMER
    reliability: str = ""
    sources: list[str]
    status: Literal["draft"] = "draft"


def draft(
    facts: AlertFacts,
    notes: list[Note],
    window: int,
    now: datetime | None = None,
    reliability: str = "",
) -> WorkOrder:
    """Build a work order from measurements and notes only.

    The number holds the moment in the recording, so two moments never share an order.
    """
    created = (now or datetime.now(UTC)).astimezone(UTC)
    urgent = facts.stage == "critical"
    healthy = facts.stage == "healthy"
    quiet = urgent and float(facts.value("level_ratio", "2").split()[0]) < QUIET_LEVEL
    if healthy:
        tasks = [
            "Read the lubricant level and look for leaks, without opening the machine.",
            "Keep monitoring; no replacement is needed now.",
        ]
    else:
        tasks = [
            "Stop the machine, isolate all energy sources, lock and tag the controls.",
            "Verify that nothing can move.",
            "Check the accelerometer mounting and the cable.",
            "Check the lubricant condition and the seals.",
            "Replace the bearing; clean and check the shaft and the housing.",
            "Mark and keep the removed bearing and a lubricant sample for inspection.",
            "Record a new vibration reference after restart.",
        ]
    return WorkOrder(
        number=(f"WO-{created:%Y%m%d-%H%M%S}-{facts.bearing_id.removeprefix('Bearing')}-{window}"),
        bearing_id=facts.bearing_id,
        created_at=created,
        priority=PRIORITY[facts.stage],
        summary=(
            "Vibration is at its usual level."
            if healthy
            else f"The most likely time left is {facts.value('life')}, between "
            f"{facts.value('life_low')} and {facts.value('life_high')}. "
            f"Wear was detected {facts.value('since_onset')} ago. Vibration is now "
            f"{facts.value('level_ratio')} its level at the start."
            + (" A quieter bearing is not a repaired one." if quiet else "")
        ),
        deadline=facts.advice,
        reliability=reliability,
        evidence=[(fact.label, fact.value) for fact in facts.facts],
        tasks=tasks,
        sources=list(dict.fromkeys(f"{note.title}. {note.source}" for note in notes)),
    )


def to_pdf(order: WorkOrder) -> bytes:
    """Render the work order on one A4 page."""
    base = getSampleStyleSheet()["Normal"]
    text = ParagraphStyle("text", base, fontSize=9.5, leading=12, textColor=INK)
    small = ParagraphStyle("small", text, fontSize=8, leading=10)
    heading = ParagraphStyle(
        "heading", text, fontName="Helvetica-Bold", spaceBefore=8, spaceAfter=2
    )
    title = ParagraphStyle("title", text, fontName="Helvetica-Bold", fontSize=18, leading=24)

    def p(value: str, style: ParagraphStyle = text) -> Paragraph:
        return Paragraph(escape(value), style)

    def table(rows: list[list[Flowable]], widths: list[float]) -> Table:
        style = [
            ("LINEBELOW", (0, 0), (-1, -1), 0.5, RULE),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (0, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]
        return Table(rows, colWidths=widths, style=TableStyle(style), hAlign="LEFT")

    boxes: list[list[Flowable]] = [[p("[  ]"), p(task)] for task in order.tasks]
    story: list[Flowable] = [
        p("Maintenance work order", title),
        p(f"{order.number}  |  Draft, to be approved by a technician", small),
        Spacer(1, 4 * mm),
        table(
            [
                [p("Asset"), p(order.bearing_id.replace("Bearing", "Bearing ").replace("_", "-"))],
                [p("Priority"), p(order.priority.capitalize())],
                [p("Do this"), p(order.deadline)],
                [p("Created"), p(f"{order.created_at:%d %B %Y, %H:%M} UTC")],
            ],
            [35 * mm, 130 * mm],
        ),
        p("Finding", heading),
        p(" ".join(filter(None, [order.summary, order.reliability, order.limitation]))),
        p("Measurements", heading),
        table([[p(label), p(value)] for label, value in order.evidence], [85 * mm, 80 * mm]),
        p("Tasks", heading),
        table(boxes, [12 * mm, 153 * mm]),
        p("Sources", heading),
        *[p(source, small) for source in order.sources],
        Spacer(1, 7 * mm),
        table([[p("Technician"), p("Date"), p("Signature")]], [60 * mm, 45 * mm, 60 * mm]),
    ]
    buffer = BytesIO()
    SimpleDocTemplate(
        buffer, pagesize=A4, title=order.number, author="BearingSense",
        leftMargin=20 * mm, rightMargin=20 * mm, topMargin=15 * mm, bottomMargin=13 * mm,
    ).build(story)  # fmt: skip
    return buffer.getvalue()
