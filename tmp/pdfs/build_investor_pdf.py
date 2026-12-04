from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    KeepTogether,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "Invester" / "Persian_AI_Voice_Receptionist_Investor_Roadmap.pdf"

PAGE_W, PAGE_H = A4
NAVY = HexColor("#0B1F33")
INK = HexColor("#162536")
TEAL = HexColor("#13B8A6")
TEAL_DARK = HexColor("#087E74")
SKY = HexColor("#DDF5F2")
PALE = HexColor("#F4F7FA")
MUTED = HexColor("#607080")
AMBER = HexColor("#E9A23B")
GREEN = HexColor("#2C9B72")
RED = HexColor("#C85B5B")
WHITE = colors.white

FONT_ROOT = Path("/Users/javad/.cache/codex-runtimes/codex-primary-runtime/dependencies/native/libreoffice-headless/libreoffice/LibreOfficeDev.app/Contents/Resources/fonts/truetype")
pdfmetrics.registerFont(TTFont("ModernSans", str(FONT_ROOT / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("ModernSans-Bold", str(FONT_ROOT / "DejaVuSans-Bold.ttf")))
pdfmetrics.registerFontFamily("ModernSans", normal="ModernSans", bold="ModernSans-Bold")
REGULAR = "ModernSans"
BOLD = "ModernSans-Bold"

styles = getSampleStyleSheet()
styles.add(ParagraphStyle(name="CoverKicker", parent=styles["Normal"], fontName=BOLD, fontSize=10, leading=13, textColor=TEAL_DARK, spaceAfter=8))
styles.add(ParagraphStyle(name="CoverTitle", parent=styles["Title"], fontName=BOLD, fontSize=30, leading=35, textColor=NAVY, alignment=TA_LEFT, spaceAfter=12))
styles.add(ParagraphStyle(name="CoverSub", parent=styles["Normal"], fontName=REGULAR, fontSize=11.5, leading=18, textColor=MUTED, spaceAfter=8))
styles.add(ParagraphStyle(name="H1x", parent=styles["Heading1"], fontName=BOLD, fontSize=22, leading=27, textColor=NAVY, spaceAfter=5))
styles.add(ParagraphStyle(name="Dek", parent=styles["Normal"], fontName=REGULAR, fontSize=9.5, leading=14, textColor=MUTED, spaceAfter=12))
styles.add(ParagraphStyle(name="H2x", parent=styles["Heading2"], fontName=BOLD, fontSize=12, leading=15, textColor=NAVY, spaceBefore=5, spaceAfter=5))
styles.add(ParagraphStyle(name="Bodyx", parent=styles["BodyText"], fontName=REGULAR, fontSize=8.5, leading=12.2, textColor=INK, spaceAfter=5))
styles.add(ParagraphStyle(name="Smallx", parent=styles["BodyText"], fontName=REGULAR, fontSize=7.1, leading=9.6, textColor=INK))
styles.add(ParagraphStyle(name="SmallMuted", parent=styles["BodyText"], fontName=REGULAR, fontSize=7, leading=9.3, textColor=MUTED))
styles.add(ParagraphStyle(name="Tiny", parent=styles["BodyText"], fontName=REGULAR, fontSize=6.1, leading=7.6, textColor=MUTED))
styles.add(ParagraphStyle(name="CardTitle", parent=styles["Heading3"], fontName=BOLD, fontSize=10, leading=12, textColor=NAVY, spaceAfter=3))
styles.add(ParagraphStyle(name="Metric", parent=styles["Normal"], fontName=BOLD, fontSize=20, leading=21, textColor=NAVY, alignment=TA_CENTER))
styles.add(ParagraphStyle(name="MetricLabel", parent=styles["Normal"], fontName=REGULAR, fontSize=7, leading=9, textColor=MUTED, alignment=TA_CENTER))
styles.add(ParagraphStyle(name="Quote", parent=styles["BodyText"], fontName=BOLD, fontSize=11, leading=16, textColor=NAVY, spaceAfter=6))


def P(text: str, style: str = "Bodyx") -> Paragraph:
    return Paragraph(text, styles[style])


def bullets(items: list[str], style: str = "Bodyx") -> list[Paragraph]:
    return [Paragraph(f"<font color='#13B8A6'>&#9679;</font>&nbsp;&nbsp;{item}", styles[style]) for item in items]


def header_footer(canvas, doc):
    canvas.saveState()
    if doc.page > 1:
        canvas.setStrokeColor(HexColor("#D9E1E8"))
        canvas.setLineWidth(0.6)
        canvas.line(18 * mm, PAGE_H - 14 * mm, PAGE_W - 18 * mm, PAGE_H - 14 * mm)
        canvas.setFont(BOLD, 7.5)
        canvas.setFillColor(NAVY)
        canvas.drawString(18 * mm, PAGE_H - 10.5 * mm, "PERSIAN AI VOICE RECEPTIONIST")
        canvas.setFont(REGULAR, 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawRightString(PAGE_W - 18 * mm, PAGE_H - 10.5 * mm, "INVESTOR BUILD REPORT")
        canvas.line(18 * mm, 13 * mm, PAGE_W - 18 * mm, 13 * mm)
        canvas.setFont(REGULAR, 7)
        canvas.drawString(18 * mm, 8.8 * mm, "Prepared 2 December 2026  |  Evidence: repository, implementation notes, tests")
        canvas.drawRightString(PAGE_W - 18 * mm, 8.8 * mm, f"{doc.page} / 8")
    canvas.restoreState()


def cover_background(canvas, doc):
    if doc.page > 1:
        header_footer(canvas, doc)
        return
    canvas.saveState()
    canvas.setFillColor(HexColor("#F7FAFC"))
    canvas.rect(0, 0, PAGE_W, PAGE_H, stroke=0, fill=1)
    canvas.setFillColor(HexColor("#E3F5F2"))
    canvas.circle(PAGE_W + 10 * mm, PAGE_H - 20 * mm, 67 * mm, stroke=0, fill=1)
    canvas.setFillColor(TEAL)
    canvas.circle(PAGE_W - 25 * mm, PAGE_H - 46 * mm, 17 * mm, stroke=0, fill=1)
    canvas.setFillColor(HexColor("#EAF0F5"))
    canvas.circle(9 * mm, 21 * mm, 45 * mm, stroke=0, fill=1)
    canvas.setFillColor(NAVY)
    canvas.rect(0, PAGE_H - 4 * mm, PAGE_W, 4 * mm, stroke=0, fill=1)
    canvas.restoreState()


class NumberedDocTemplate(BaseDocTemplate):
    pass


doc = NumberedDocTemplate(
    str(OUTPUT),
    pagesize=A4,
    leftMargin=18 * mm,
    rightMargin=18 * mm,
    topMargin=20 * mm,
    bottomMargin=17 * mm,
    title="Persian AI Voice Receptionist - Investor Roadmap",
    author="AI Voice Receptionist Project",
    subject="Completed work, day-by-day technical roadmap, models, education goals and future improvements",
)
normal_frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="normal")
cover_frame = Frame(22 * mm, 30 * mm, PAGE_W - 44 * mm, PAGE_H - 60 * mm, id="cover")
doc.addPageTemplates([
    PageTemplate(id="Cover", frames=[cover_frame], onPage=cover_background, autoNextPageTemplate="Body"),
    PageTemplate(id="Body", frames=[normal_frame], onPage=header_footer, autoNextPageTemplate="Body"),
])

story = []

# Page 1 - Cover
story += [
    Spacer(1, 46 * mm),
    P("INVESTOR BUILD REPORT  |  DECEMBER 2026", "CoverKicker"),
    P("Persian AI Voice<br/>Receptionist", "CoverTitle"),
    P("From local Persian speech to safe, transactional appointment booking - with a focused path to production telephony and clinical pilot.", "CoverSub"),
    Spacer(1, 18 * mm),
]
cover_metrics = Table([
    [P("4", "Metric"), P("35", "Metric"), P("LOCAL", "Metric")],
    [P("implementation days completed", "MetricLabel"), P("automated tests passing", "MetricLabel"), P("speech + LLM inference by default", "MetricLabel")],
], colWidths=[48 * mm] * 3, rowHeights=[11 * mm, 13 * mm])
cover_metrics.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, -1), WHITE),
    ("BOX", (0, 0), (-1, -1), 0.6, HexColor("#BFD2DF")),
    ("INNERGRID", (0, 0), (-1, -1), 0.5, HexColor("#D9E7EF")),
    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
]))
story += [cover_metrics, Spacer(1, 18 * mm), P("Investment thesis", "CoverKicker"), P("A privacy-forward, Persian-first receptionist can reduce missed calls and administrative load while keeping booking decisions deterministic, auditable, and under clinic control.", "CoverSub"), NextPageTemplate("Body"), PageBreak()]

# Page 2 - Executive summary
story += [P("Executive snapshot", "H1x"), P("What exists today, what remains, and why the architecture is investable.", "Dek")]
cards = Table([
    [P("<b>BUILT</b><br/><br/>Local recording, VAD, Persian STT, Persian TTS, structured intent extraction, safety overrides, PostgreSQL patients/slots, and atomic booking.", "Smallx"),
     P("<b>VALIDATED</b><br/><br/>35 unit tests pass. Structured output, phone normalization, emergency override, caching, slot validation, and booking confirmation are covered.", "Smallx"),
     P("<b>TO PROVE</b><br/><br/>Real call latency, native-speaker quality, production database integration, telephony reliability, security controls, and pilot ROI.", "Smallx")],
], colWidths=[56.5 * mm] * 3)
cards.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (0, 0), SKY), ("BACKGROUND", (1, 0), (1, 0), HexColor("#E9F5ED")), ("BACKGROUND", (2, 0), (2, 0), HexColor("#FFF3DF")),
    ("BOX", (0, 0), (-1, -1), 0.6, HexColor("#D4DEE6")), ("INNERGRID", (0, 0), (-1, -1), 2, WHITE),
    ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 9), ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
    ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 9),
]))
story += [cards, Spacer(1, 9), P("Product flow", "H2x")]
flow = Table([[
    P("1<br/><b>LISTEN</b><br/><font size='6'>16 kHz audio + VAD</font>", "Smallx"),
    P("2<br/><b>UNDERSTAND</b><br/><font size='6'>Persian STT + intent</font>", "Smallx"),
    P("3<br/><b>DECIDE</b><br/><font size='6'>rules + live availability</font>", "Smallx"),
    P("4<br/><b>ACT</b><br/><font size='6'>confirmed atomic booking</font>", "Smallx"),
    P("5<br/><b>RESPOND</b><br/><font size='6'>Persian local TTS</font>", "Smallx"),
]], colWidths=[34 * mm] * 5)
flow.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, -1), PALE), ("TEXTCOLOR", (0, 0), (-1, -1), NAVY),
    ("BOX", (0, 0), (-1, -1), 0.8, TEAL), ("INNERGRID", (0, 0), (-1, -1), 1.2, WHITE),
    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ALIGN", (0, 0), (-1, -1), "CENTER"),
    ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
]))
story += [flow, Spacer(1, 8), P("Evidence-led status", "H2x")]
evidence = [
    [P("AREA", "SmallMuted"), P("CURRENT EVIDENCE", "SmallMuted"), P("INVESTOR INTERPRETATION", "SmallMuted")],
    [P("Core software", "Smallx"), P("Implementation spans audio, agent, tools, database, and calendar modules.", "Smallx"), P("A working technical foundation, not a slide-only concept.", "Smallx")],
    [P("Quality", "Smallx"), P("35 tests pass; 1 live PostgreSQL test skipped without TEST_DATABASE_URL.", "Smallx"), P("Good unit confidence; production proof still requires integrated environments.", "Smallx")],
    [P("Privacy", "Smallx"), P("Faster-Whisper, tiny-ava, and Ollama run locally by default.", "Smallx"), P("Lower data exposure and controllable inference cost.", "Smallx")],
    [P("Safety", "Smallx"), P("Emergency override, no diagnosis, no invented slots, explicit confirmation before writes.", "Smallx"), P("Safety boundaries are implemented as product behavior, not only prompt text.", "Smallx")],
]
t = Table(evidence, colWidths=[29 * mm, 71 * mm, 70 * mm])
t.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
    ("GRID", (0, 0), (-1, -1), 0.45, HexColor("#D7E0E7")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, PALE]), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
]))
story += [t, Spacer(1, 7), P("Status note: 'Completed' means the repository contains the feature and automated tests pass. It does not mean production or clinical validation is finished.", "SmallMuted"), NextPageTemplate("Body"), PageBreak()]


def day_page(day: int, title: str, status: str, outcome: str, done: list[str], models: list[str], tech: list[str], education: str, proof: str, gate: str):
    badge_color = GREEN if status == "COMPLETED" else AMBER
    story.extend([
        P(f"DAY {day}  |  <font color='{badge_color.hexval()}'>{status}</font>", "CoverKicker"),
        P(title, "H1x"),
        P(outcome, "Dek"),
    ])
    left = [P("What was delivered", "CardTitle"), *bullets(done, "Smallx")]
    right = [P("Models used", "CardTitle"), *bullets(models, "Smallx"), Spacer(1, 6), P("Technologies", "CardTitle"), *bullets(tech, "Smallx")]
    grid = Table([[left, right]], colWidths=[105 * mm, 65 * mm])
    grid.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), PALE), ("BACKGROUND", (1, 0), (1, 0), SKY),
        ("BOX", (0, 0), (-1, -1), 0.5, HexColor("#D7E1E8")), ("INNERGRID", (0, 0), (-1, -1), 2, WHITE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    story.extend([grid, Spacer(1, 10)])
    trio = Table([
        [P("EDUCATIONAL GOAL", "SmallMuted"), P("EVIDENCE / OUTPUT", "SmallMuted"), P("EXIT GATE", "SmallMuted")],
        [P(education, "Smallx"), P(proof, "Smallx"), P(gate, "Smallx")],
    ], colWidths=[56.5 * mm] * 3)
    trio.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
        ("GRID", (0, 0), (-1, -1), 0.5, HexColor("#D7E1E8")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.extend([trio, NextPageTemplate("Body"), PageBreak()])


# Pages 3-6
day_page(1, "Hear Persian reliably", "COMPLETED", "A fully local input pipeline turns microphone or WAV audio into Persian text without a cloud dependency.",
    ["Microphone recording and non-destructive WAV storage.", "16 kHz mono validation, playback, and voice-activity detection.", "Persian transcription with explicit model downloads and resumable local caching.", "Model comparison path for base, small, and medium on target call audio."],
    ["Silero VAD - speech boundary detection.", "Faster-Whisper - default small; base/medium candidates for quality benchmarking."],
    ["Python 3.10-3.13", "sounddevice + WAV PCM", "faster-whisper / CTranslate2", "Silero VAD", "Hugging Face model cache"],
    "Learn the latency-accuracy trade-off in Persian speech recognition and why call audio needs its own benchmark.",
    "Recorder, player, VAD, STT, local pipeline, and automated tests are present.",
    "Native-speaker review on real 8/16 kHz calls; select production Whisper size and document word-error rate.")

day_page(2, "Speak Persian naturally", "COMPLETED", "Local text-to-speech returns normalized Persian audio and caches common receptionist prompts for lower latency.",
    ["Persian text, dates, times, phone numbers, and digits are normalized before speech.", "24 kHz mono synthesis with Mana as the default voice and Parisa as an option.", "Reusable prompts can be pre-generated; patient-specific audio is not cached by default.", "Model checksum verification and third-party attribution requirements are documented."],
    ["tiny-ava v2 ONNX - primary Persian TTS.", "persian-g2p-tiny - grapheme-to-phoneme frontend.", "Piper fa_IR-amir-medium - optional fallback/comparison."],
    ["ONNX Runtime", "Transformers T5 frontend", "WAV playback and prompt cache", "SHA-256 integrity check", "CC BY 4.0 attribution"],
    "Learn how text normalization, phonemes, prosody, and caching affect perceived voice quality and response time.",
    "TTS engine, Persian normalization, prompt caching, sample audio path, and related tests are present.",
    "Run native-listener MOS evaluation; approve pronunciation for names, dates, times, and phone numbers.")

day_page(3, "Understand intent safely", "COMPLETED", "A local language-model agent extracts structured intent and patient details while deterministic rules enforce safety boundaries.",
    ["Strict JSON schema for booking, cancellation, rescheduling, transfer, emergency, and other intents.", "Patient name and Iranian mobile extraction with conservative fallback rules.", "End-to-end WAV path: STT to structured analysis to safe response to TTS.", "Programmatic emergency override; no diagnosis, invented availability, or autonomous booking."],
    ["Qwen 2.5 3B via Ollama - recommended local LLM.", "Qwen 2.5 7B / compatible local models - configurable alternatives.", "Faster-Whisper medium + tiny-ava - voice-path components."],
    ["Ollama local HTTP API", "JSON Schema validation", "Python rules fallback", "In-process conversation state", "Persian safety prompts"],
    "Learn why LLMs should interpret language while deterministic code owns safety and transactional decisions.",
    "Structured-agent, Ollama client, schemas, fallback behavior, emergency override, and tests are present.",
    "Build a labeled Persian intent set; measure intent F1, field extraction accuracy, hallucination rate, and response latency.")

day_page(4, "Book without double-booking", "COMPLETED", "Persistent patients, real availability, and atomic transactions move the product from conversation demo to booking foundation.",
    ["PostgreSQL schema and migrations for patients, slots, and appointments.", "Timezone-aware availability in Asia/Tehran; unique phone and slot constraints.", "Explicit confirmation is required before any booking write.", "Atomic conditional update plus a unique index protects against concurrent double-booking."],
    ["No new ML model - this day deliberately shifts control from probabilistic inference to deterministic data integrity."],
    ["PostgreSQL 17 Alpine", "psycopg 3", "Docker Compose", "SQL migrations and indexes", "Transactional repository + CLI tools"],
    "Learn how database constraints, transactions, and idempotent migrations convert an AI suggestion into a trustworthy business action.",
    "Database layer and booking tools are implemented. Unit suite passes; live PostgreSQL test exists but was skipped without TEST_DATABASE_URL.",
    "Run migration and concurrency integration tests against a configured database; connect the agent's dialogue state to these tools.")

# Page 7 - planned days
story += [P("Days 5-8: production path", "H1x"), P("The next four build days close the gap from a local foundation to a measurable clinic pilot.", "Dek")]
planned = [
    ["5", "Orchestrate the call", "PLANNED", "Redis TTL state; dialogue state machine; tool wiring; recovery and idempotency.", "Existing models: Faster-Whisper + Qwen 2.5 + tiny-ava. No new model required.", "Learn stateful orchestration and failure recovery.", "Complete booking, cancellation, and transfer flows end to end."],
    ["6", "Connect real phones", "PLANNED", "SIP/telephony adapter; streaming audio; barge-in; DTMF fallback; calendar/clinic adapter.", "Same core models; benchmark streaming STT and TTS chunking before adding models.", "Learn real-time media, jitter, turn-taking, and latency budgets.", "Test inbound calls with p95 response latency and reliable human handoff."],
    ["7", "Harden and measure", "PLANNED", "Encryption/secrets; audit logs; retention controls; observability; evaluation harness; load tests.", "Model A/B: Whisper small vs medium; Qwen 3B vs 7B; Mana vs Parisa.", "Learn evaluation design, privacy, security, and operational SLOs.", "Pass safety/red-team suite and publish model-selection scorecard."],
    ["8", "Run a clinic pilot", "PLANNED", "Deployment; staff console; consent script; fallback procedures; KPI dashboard; pilot training.", "Freeze the best evaluated model set; version prompts and weights.", "Learn human-in-the-loop rollout and ROI measurement.", "Pilot sign-off with monitored calls, staff feedback, and go/no-go review."],
]
rows = [[P("DAY", "Tiny"), P("OUTCOME", "Tiny"), P("STATUS", "Tiny"), P("WORK + TECHNOLOGY", "Tiny"), P("MODELS", "Tiny"), P("EDUCATIONAL GOAL", "Tiny"), P("EXIT GATE", "Tiny")]]
for d, outcome, status, work, models, edu, gate in planned:
    rows.append([P(d, "Smallx"), P(f"<b>{outcome}</b>", "Smallx"), P(status, "Tiny"), P(work, "Smallx"), P(models, "Smallx"), P(edu, "Smallx"), P(gate, "Smallx")])
tp = Table(rows, colWidths=[10 * mm, 26 * mm, 18 * mm, 35 * mm, 31 * mm, 26 * mm, 24 * mm], repeatRows=1)
tp.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
    ("GRID", (0, 0), (-1, -1), 0.45, HexColor("#CED9E1")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, PALE]), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ("ALIGN", (0, 1), (0, -1), "CENTER"), ("TEXTCOLOR", (2, 1), (2, -1), TEAL_DARK),
]))
story += [tp, Spacer(1, 8), P("Recommended execution principle", "H2x"), P("Do not add model complexity until Days 6-7 benchmarks show a measurable problem. The current differentiation is a controlled Persian workflow: local inference, deterministic safety, and trustworthy booking.", "Quote"), NextPageTemplate("Body"), PageBreak()]

# Page 8 - future and KPIs
story += [P("Future improvements & investment milestones", "H1x"), P("A disciplined sequence turns technical progress into defensible product evidence.", "Dek")]
future = [
    [P("HORIZON", "SmallMuted"), P("PRIORITIES", "SmallMuted"), P("VALUE CREATED", "SmallMuted")],
    [P("0-30 days", "Smallx"), P("Finish orchestration; live PostgreSQL tests; real call benchmark; Persian intent and voice evaluation set; basic telemetry.", "Smallx"), P("Reproducible demo with quantified quality and latency.", "Smallx")],
    [P("31-60 days", "Smallx"), P("Telephony streaming; human handoff; clinic-calendar adapter; security review; operator console; load testing.", "Smallx"), P("Pilot-ready system with operating controls.", "Smallx")],
    [P("61-90 days", "Smallx"), P("Supervised clinic pilot; analytics; failure review; prompt/model versioning; onboarding playbook; pricing test.", "Smallx"), P("Evidence of adoption, ROI, and repeatable deployment.", "Smallx")],
    [P("Post-pilot", "Smallx"), P("Multi-clinic tenancy; dialect adaptation; rescheduling/cancellation automation; retrieval for clinic FAQs; optional cloud fallback; capacity forecasting.", "Smallx"), P("Scalable product and deeper workflow moat.", "Smallx")],
]
ft = Table(future, colWidths=[27 * mm, 94 * mm, 49 * mm])
ft.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
    ("GRID", (0, 0), (-1, -1), 0.45, HexColor("#CED9E1")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, PALE]), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
]))
story += [ft, Spacer(1, 8), P("Pilot scorecard", "H2x")]
kpis = Table([
    [P("<b>QUALITY</b><br/>Intent F1; slot/date extraction accuracy; native-speaker MOS; hallucinated availability = 0", "Smallx"),
     P("<b>OPERATIONS</b><br/>p50/p95 turn latency; call completion; transfer rate; uptime; booking conflict rate", "Smallx"),
     P("<b>BUSINESS</b><br/>Calls handled; appointments booked; staff minutes saved; missed-call recovery; cost per completed call", "Smallx")],
], colWidths=[56.5 * mm] * 3)
kpis.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, -1), SKY), ("BOX", (0, 0), (-1, -1), 0.6, TEAL), ("INNERGRID", (0, 0), (-1, -1), 2, WHITE),
    ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
]))
story += [kpis, Spacer(1, 8), P("Key risks and mitigations", "H2x")]
risks = [
    [P("RISK", "SmallMuted"), P("MITIGATION", "SmallMuted")],
    [P("Persian accuracy varies by accent, line quality, and names", "Smallx"), P("Build a consented test set, benchmark by segment, confirm critical details, and retain human handoff.", "Smallx")],
    [P("Local inference may miss real-time latency targets", "Smallx"), P("Profile each stage, cache prompts, stream audio, select model size by measured p95, and keep an optional controlled fallback.", "Smallx")],
    [P("Healthcare privacy and operational trust", "Smallx"), P("Minimize retention, encrypt secrets/data, audit access, define consent and deletion, and seek local legal/security review before production.", "Smallx")],
]
rt = Table(risks, colWidths=[72 * mm, 98 * mm])
rt.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
    ("GRID", (0, 0), (-1, -1), 0.45, HexColor("#CED9E1")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, PALE]), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
]))
story += [rt, Spacer(1, 8), P("Investor takeaway", "H2x"), P("The project has crossed the first technical threshold: the core local AI pipeline and safe booking primitives exist. The next investment milestone is not another demo feature - it is an instrumented, secure, real-phone pilot that proves quality, reliability, and staff-time savings.", "Quote")]

OUTPUT.parent.mkdir(parents=True, exist_ok=True)
doc.build(story)
print(OUTPUT)
