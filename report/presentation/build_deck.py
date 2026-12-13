"""The Dec 7 talk: 8 minutes, then the demo. Builds loopy_final_presentation.pptx next to this file.

Numbers come from the recounts (report/build/data.json and the stage 3, 3b and 3c analysis files, all checked against
the rows); the figures come from build_figures.py, drawn at the size they take here.

Design: an Apple keynote look with a few Notion touches. Segoe UI only (Semibold headlines with tight tracking, Regular
text; Consolas for code), near-black text with gray secondary text, light gray cards with large radii and no borders or
shadows, gray pill labels, a tinted callout, black title and demo slides. Colors follow the report: function blue,
checked note orange, function as text green, generic note gray. The speaker notes are the script, each headed by who
says it and about how long it takes.

    py report/presentation/build_deck.py
"""

from __future__ import annotations

from pathlib import Path

from lxml import etree
from PIL import ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

HERE = Path(__file__).resolve().parent
FIG = HERE / "figures"
OUT = HERE / "loopy_final_presentation.pptx"

INK, BODY, SECONDARY, TERTIARY = "1D1D1F", "424245", "6E6E73", "86868B"
WHITE, BLACK, CARD, PILL, TILE, LINE = "FFFFFF", "000000", "F5F5F7", "EDEDF0", "1D1D1F", "E3E3E8"
FUNCTION, NOTE, TEXT, GENERIC = "0071E3", "DD5B00", "1F9D55", "8E8E93"
FUNCTION_TINT = "E8F1FC"
ON_DARK, ON_DARK_MUTED, BLUE_ON_DARK = "F5F5F7", "A1A1A6", "2997FF"
SANS, SEMI, MONO = "Segoe UI", "Segoe UI Semibold", "Consolas"
FONT_FILES = {SANS: "segoeui.ttf", SEMI: "seguisb.ttf", MONO: "consola.ttf"}
W, M = 13.333, 0.75
CW = W - 2 * M  # content width
TRACK = -60  # headline letter spacing, in hundredths of a point
WORDS_PER_MINUTE = 145

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(W), Inches(7.5)
BLANK = prs.slide_layouts[6]
_faces: dict = {}


def rgb(hex_color: str) -> RGBColor:
    return RGBColor.from_string(hex_color)


def width_of(line: str, font: str = SANS, size: float = 17, spc: float = 0) -> float:
    """Width in inches of one line of text, with letter spacing spc in hundredths of a point."""
    if font not in _faces:
        _faces[font] = ImageFont.truetype(f"C:/Windows/Fonts/{FONT_FILES[font]}", 1000)
    return (_faces[font].getlength(line) / 1000 * size + spc / 100 * len(line)) / 72


def one_line(line: str, font: str, size: float, width: float, spc: float = 0) -> str:
    """A label that must not wrap: fail the build if it would."""
    assert width_of(line, font, size, spc) <= width, (line, round(width_of(line, font, size, spc), 2), width)
    return line


def new_slide(dark: bool = False):
    slide = prs.slides.add_slide(BLANK)
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = rgb(BLACK if dark else WHITE)
    return slide


def text(slide, x, y, w, h, paragraphs, *, size=17, color=INK, font=SANS, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, after=0, spacing=None, spc=0):
    """paragraphs: a str, or a list whose items are a str or a list of (text, style) runs. Style keys: size, color,
    font, spc (letter spacing in hundredths of a point)."""
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = box.text_frame
    frame.word_wrap = True
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    frame.vertical_anchor = anchor
    for i, para in enumerate([paragraphs] if isinstance(paragraphs, str) else paragraphs):
        p = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        p.alignment = align
        p.space_after = Pt(after)
        if spacing:
            p.line_spacing = spacing
        for chunk, style in ([(para, {})] if isinstance(para, str) else para):
            run = p.add_run()
            run.text = chunk
            f = run.font
            f.name = style.get("font", font)
            f.size = Pt(style.get("size", size))
            f.bold = False
            f.italic = False
            f.color.rgb = rgb(style.get("color", color))
            tracking = style.get("spc", spc)
            if tracking:
                run._r.get_or_add_rPr().set("spc", str(tracking))
    return box


def card(slide, x, y, w, h, fill=CARD, radius=0.2):
    """A rounded rectangle with an absolute corner radius in inches: no line, no shadow."""
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.adjustments[0] = min(0.5, radius / min(w, h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = rgb(fill)
    shape.line.fill.background()
    shape.shadow.inherit = False
    return shape


def dot(slide, x, y, color, size=0.16):
    shape = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(size), Inches(size))
    shape.fill.solid()
    shape.fill.fore_color.rgb = rgb(color)
    shape.line.fill.background()
    shape.shadow.inherit = False
    return shape


def label_inside(shape, label, *, size=13, color=INK, font=SEMI):
    frame = shape.text_frame
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    frame.word_wrap = False
    p = frame.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    run = p.add_run()
    run.text = label
    run.font.name, run.font.size, run.font.bold = font, Pt(size), False
    run.font.color.rgb = rgb(color)


def pill(slide, x, y, label, *, dark=False, size=13, h=0.36, pad=0.2):
    w = width_of(label, SEMI, size) + 2 * pad
    label_inside(card(slide, x, y, w, h, TILE if dark else PILL, radius=h / 2), label, size=size,
                 color=ON_DARK if dark else INK)
    return w


def badge(slide, x, y, n, *, color=INK, size=0.36, font_size=14):
    label_inside(dot(slide, x, y, color, size), str(n), size=font_size, color=WHITE)


def arrow(slide, x1, y, x2, color=TERTIARY):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y), Inches(x2), Inches(y))
    c.line.color.rgb = rgb(color)
    c.line.width = Pt(1.5)
    tail = etree.SubElement(c.line._get_or_add_ln(), qn("a:tailEnd"))
    tail.set("type", "triangle")
    tail.set("w", "med")
    tail.set("len", "med")
    return c


def rule(slide, x1, y, x2, color=LINE):
    """A hairline drawn as a thin filled rectangle, so it renders crisp everywhere."""
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x1), Inches(y), Inches(x2 - x1), Pt(0.75))
    shape.fill.solid()
    shape.fill.fore_color.rgb = rgb(color)
    shape.line.fill.background()
    shape.shadow.inherit = False
    return shape


def heading(slide, kicker, title, *, dark=False):
    pill(slide, M, 0.62, kicker, dark=dark)
    text(slide, M, 1.1, CW, 0.7, [[(one_line(title, SEMI, 36, CW, TRACK), {"spc": TRACK})]], size=36, font=SEMI,
         color=WHITE if dark else INK)


def number(slide):
    text(slide, W - M - 0.5, 7.02, 0.5, 0.25, str(prs.slides.index(slide) + 1), size=11, color=TERTIARY,
         align=PP_ALIGN.RIGHT)


def hide(slide):
    """A backup slide: kept for questions, skipped by the slideshow."""
    slide._element.set("show", "0")


def picture(slide, name, x, y, w):
    return slide.shapes.add_picture(str(FIG / name), Inches(x), Inches(y), width=Inches(w))


def notes(slide, words: str, speaker: str | None = None):
    """The script. A speaker's script is headed by their name and about how long it takes to say."""
    script = " ".join(words.split())
    if speaker:
        seconds = max(5, round(len(script.split()) / WORDS_PER_MINUTE * 60 / 5) * 5)
        script = f"({speaker}, about {seconds} seconds) {script}"
    slide.notes_slide.notes_text_frame.text = script


# ================================================================ 1. title
s = new_slide(dark=True)
text(s, M, 0.72, 9, 0.4, [[("Loopy", {"color": BLUE_ON_DARK}),
                           ("   COMS E6998-007  ·  Final project", {"color": TERTIARY})]], size=17, font=SEMI)
text(s, M, 1.38, CW, 1.95, [one_line("Should a small agent get a note", SEMI, 54, CW, -150),
                            one_line("or a function from a bigger one?", SEMI, 54, CW, -150)],
     size=54, font=SEMI, color=WHITE, spc=-150, spacing=0.93)
text(s, M, 3.5, CW, 0.45, "A controlled study on repeating AppWorld tasks", size=22, color=ON_DARK_MUTED)
tw = (CW - 2 * 0.3) / 3
for i, (color, head, line) in enumerate([(WHITE, "Rent", "Does the task itself, every time."),
                                         (NOTE, "Coach", "Writes the small model a note."),
                                         (BLUE_ON_DARK, "Compile", "Writes the small model a function.")]):
    x = M + i * (tw + 0.3)
    card(s, x, 4.5, tw, 1.3, TILE, radius=0.22)
    dot(s, x + 0.32, 4.83, color, 0.16)
    text(s, x + 0.6, 4.7, tw - 0.9, 0.42, head, size=20, font=SEMI, color=WHITE)
    text(s, x + 0.32, 5.17, tw - 0.64, 0.4, one_line(line, SANS, 14.5, tw - 0.64), size=14.5, color=ON_DARK_MUTED)
text(s, M, 6.47, 8.5, 0.35, "Alfredo Frontera  ·  Harsh Kumar  ·  Ton Hoang Nguyen", size=16, color=WHITE)
text(s, W - M - 4, 6.5, 4, 0.35, "December 7, 2026", size=14, color=TERTIARY, align=PP_ALIGN.RIGHT)
notes(s, """Hi everyone, we're Alfredo, Harsh and Bill, and this is Loopy. When a small, cheap model keeps failing a task that a
big model can do, what should the big model do? Keep doing the task itself, write the small model a note, or write it
a function? We call these rent, coach and compile.""", "Alfredo")

# ================================================================ 2. the question
s = new_slide()
heading(s, "The question", "Rent the big model every time, or let it teach once")
cw3, top, ch = (CW - 2 * 0.3) / 3, 1.98, 4.0
xs = [M + i * (cw3 + 0.3) for i in range(3)]
for x, (color, head, sub) in zip(xs, [(INK, "Rent", "the big model, every time"),
                                      (NOTE, "Coach", "a checked note"),
                                      (FUNCTION, "Compile", "a checked function")]):
    card(s, x, top, cw3, ch)
    dot(s, x + 0.3, top + 0.43, color, 0.17)
    text(s, x + 0.6, top + 0.28, cw3 - 0.9, 0.45, head, size=22, font=SEMI)
    text(s, x + 0.3, top + 0.82, cw3 - 0.6, 0.35, sub, size=15, color=SECONDARY)
x = xs[0]
text(s, x + 0.3, top + 1.28, cw3 - 0.6, 0.8, [[(one_line("2.2¢–15.5¢", SEMI, 40, cw3 - 0.6, -100), {"spc": -100})]],
     size=40, font=SEMI)
text(s, x + 0.3, top + 2.15, cw3 - 0.6, 0.95, "per task, for the four big models we tried, and paid again every time "
     "the task comes back.", size=15, color=BODY)
x = xs[1]
card(s, x + 0.2, top + 1.25, cw3 - 0.4, 1.8, WHITE, radius=0.14)
text(s, x + 0.42, top + 1.42, cw3 - 0.84, 1.5,
     "“Overdue means due before today, not today. The app returns 5 tasks a page, so read every page before you "
     "filter. Keep the labels a task already has.”", size=13.5, spacing=1.05)
x = xs[2]
card(s, x + 0.2, top + 1.25, cw3 - 0.4, 1.8, TILE, radius=0.14)
code = [[("def ", {"color": "FC5FA3"}), ("workflow", {"color": "5DD8FF"}), ("(apis, project,", {"color": ON_DARK})],
        [("             label, days):", {"color": ON_DARK})],
        [('    """Move every overdue task', {"color": GENERIC})],
        [("    of a project, label it,", {"color": GENERIC})],
        [('    and say why."""', {"color": GENERIC})],
        [("    ...", {"color": ON_DARK})]]
text(s, x + 0.42, top + 1.45, cw3 - 0.7, 1.5, code, size=12, font=MONO, spacing=1.1)
for x, line in zip(xs, ("Reliable. You pay for every use.",
                        "At most 12 lines. Kept only if the small model then passes with it.",
                        "One Python function. Kept only if it solves the task again in a fresh copy of the apps.")):
    text(s, x + 0.3, top + 3.2, cw3 - 0.6, 0.75, line, size=13.5, color=SECONDARY)
question = "When a kind of task keeps coming back, which one should a system buy?"
text(s, M, 6.22, CW, 0.45, [[(one_line(question, SEMI, 22, CW, -30), {"spc": -30})]], size=22, font=SEMI)
text(s, M, 6.72, 8, 0.25, "Note and function: examples from our demo's to-do tasks.", size=11, color=TERTIARY)
number(s)
notes(s, """Small open models are cheap, but they fail a lot on multi-step app tasks. A big model can do them, but you pay every
time. Renting means calling the big model every time: about 2 to 15 cents a task with the models we tried. Coaching means the big model compares its run with the small model's failed one and writes a short note, like the one in the middle, kept only if
the small model then passes. Compiling means it turns its working run into one Python function, like the one on the
right, kept only if it solves the task again in a fresh copy of the apps. So when a task keeps coming back, which
should you buy? Bill will walk you through the system.""", "Alfredo")

# ================================================================ 3. the system (Bill)
s = new_slide()
heading(s, "The system", "How Loopy runs a task, and learns from a failure")
gap = 0.36
nw = (CW - 3 * gap) / 4
for i, (head, sub) in enumerate([("A task comes in", "for example: move my overdue tasks"),
                                 ("The model writes code", "one Python block at a time"),
                                 ("It calls the apps", "through their APIs, in its own process"),
                                 ("The output goes back", "repeat, up to 50 steps")]):
    x = M + i * (nw + gap)
    card(s, x, 1.98, nw, 1.55)
    badge(s, x + 0.24, 2.2, i + 1, size=0.32, font_size=13)
    text(s, x + 0.24, 2.64, nw - 0.4, 0.35, one_line(head, SEMI, 15.5, nw - 0.4), size=15.5, font=SEMI)
    text(s, x + 0.24, 2.98, nw - 0.4, 0.5, sub, size=13.5, color=BODY)
    if i < 3:
        arrow(s, x + nw + 0.07, 2.755, x + nw + gap - 0.07)
card(s, M, 3.75, CW, 0.78, FUNCTION_TINT, radius=0.18)
dot(s, M + 0.3, 4.065, NOTE, 0.15)
dot(s, M + 0.5, 4.065, FUNCTION, 0.15)
text(s, M + 0.85, 3.75, CW - 1.1, 0.78, [[("If it fails: ", {"font": SEMI, "color": INK}),
                                         ("the big model's passing run becomes a note or a function, checked on "
                                          "version 1, and loaded the next time that kind of task comes back.", {})]],
     size=16, color=BODY, anchor=MSO_ANCHOR.MIDDLE)
colw = (CW - 0.5) / 2
for c, (head, lines) in enumerate([
        ("Context engineering", [
            "AppWorld's minimal ReAct prompt: one worked example, then the task.",
            "The help sits right before the task: the note itself, or only the function's signature and docstring.",
            "Long outputs are cut to 8,000 characters; old steps are dropped to fit each model's context."]),
        ("Tool choices", [
            "A plain Python agent loop, no agent framework; PydanticAI as one client for every provider.",
            "Open models on Nebius, OpenAI for the biggest, or a local server such as Ollama in the app.",
            "A spend cap checked before every paid request; every run logged with its cost."])]):
    x = M + c * (colw + 0.5)
    text(s, x, 4.8, colw, 0.4, head, size=18, font=SEMI)
    for i, line in enumerate(lines):
        dot(s, x + 0.02, 5.38 + i * 0.55, TERTIARY, 0.1)
        text(s, x + 0.3, 5.27 + i * 0.55, colw - 0.3, 0.52, line, size=14.5, color=BODY)
number(s)
notes(s, """Thanks, Alfredo. Here's how Loopy runs a task. A task comes in, say, move my overdue tasks. The model writes a block
of Python, the code calls the apps through their APIs, and the output goes back to the model, for up to 50 steps. If
the small model fails, the big model's passing run becomes a note or a function, checked on version 1 and loaded the
next time that kind of task comes back. On context engineering, we start from AppWorld's minimal ReAct prompt, and the help goes
right before the task. For a function, the model only sees its signature and docstring. Long outputs are cut at 8,000
characters, and old steps are dropped to fit the model's context. On tools, it's a plain Python loop with PydanticAI as one client for
every provider: Nebius, OpenAI, or a local server like Ollama. And a spend cap is checked before every paid call. Back
to Alfredo.""", "Bill")

# ================================================================ 4. method
s = new_slide()
heading(s, "How we tested it", "Built on version 1, tested on versions 2 and 3")
top, sh, sg = 1.98, 2.75, 0.45
widths = [3.25, 4.25, CW - 3.25 - 4.25 - 2 * sg]
xs = [M, M + widths[0] + sg, M + widths[0] + widths[1] + 2 * sg]
steps = [("Step 1", "Version 1",
          ["The small model fails alone; the big model passes alone. So there is something to teach."]),
         ("Step 2", "The help, built once", None),
         ("Step 3", "Versions 2 and 3",
          ["The small model gets the help on each task it had failed alone.",
           "AppWorld's checker reads the apps' final state."])]
for i, ((eyebrow, head, body), x, w) in enumerate(zip(steps, xs, widths)):
    card(s, x, top, w, sh)
    text(s, x + 0.3, top + 0.28, w - 0.6, 0.3, eyebrow, size=13, font=SEMI, color=SECONDARY)
    text(s, x + 0.3, top + 0.6, w - 0.6, 0.45, one_line(head, SEMI, 20, w - 0.6), size=20, font=SEMI)
    if body:
        text(s, x + 0.3, top + 1.15, w - 0.6, 1.5, body, size=15, color=BODY, after=6)
    if i < 2:
        arrow(s, x + w + 0.08, top + sh / 2, x + w + sg - 0.08)
for j, (color, label) in enumerate([(FUNCTION, "Function"), (NOTE, "Checked note"),
                                    (GENERIC, "Generic note, same for every task"),
                                    (TEXT, "Function pasted in as text")]):
    dot(s, xs[1] + 0.3, top + 1.25 + j * 0.36, color, 0.15)
    text(s, xs[1] + 0.58, top + 1.15 + j * 0.36, widths[1] - 0.9, 0.33,
         one_line(label, SANS, 14.5, widths[1] - 0.9), size=14.5)
for i, (big, label) in enumerate([("23", "task families, 3 versions each"), ("7", "small models: the students"),
                                  ("4", "big models: the teachers"), ("2,751", "runs, about $140 in all")]):
    x = M + i * CW / 4
    text(s, x, 5.0, CW / 4 - 0.2, 0.85, [[(big, {"spc": -150})]], size=46, font=SEMI)
    text(s, x, 5.87, CW / 4 - 0.2, 0.35, label, size=14.5, color=SECONDARY)
text(s, M, 6.55, CW, 0.3, "Rules and pass marks were written before each run. Intervals are 95%, resampling task "
                          "families.", size=12.5, color=TERTIARY)
number(s)
notes(s, """We tested this on AppWorld: simulated apps, with a checker that reads their final state. Every task family comes in
three versions. We build the help once, on version 1, where the big model passes and the small one fails. Then we test
it on versions 2 and 3, only on tasks the small model had failed on its own. We compared four kinds of help: the function,
the checked note, a generic note that's the same for every task, and the function pasted in as plain text. In total,
that's 23 families, 7 small models, 4 big models, about 2,750 runs and 140 dollars. And we wrote down the rules and
pass marks before each run.""", "Alfredo")

# ================================================================ 5. headline result
s = new_slide()
heading(s, "Result 1", "A function fixed most failures; a note fixed few")
picture(s, "fix_by_strength.png", M, 1.95, 7.6)
rx, rw = M + 7.6 + 0.35, CW - 7.6 - 0.35
for y, big, color, lead, rest in (
        (1.98, "3×", FUNCTION, "Weak models: ", "a function fixed three times as many failures as a note, 81% "
                                                "against 25%."),
        (4.45, "69%", NOTE, "Middle models: ", "a checked note fixed 69%, close to the function's 85%.")):
    card(s, rx, y, rw, 2.25)
    text(s, rx + 0.32, y + 0.18, rw - 0.64, 1.0, [[(big, {"spc": -200})]], size=60, font=SEMI, color=color)
    text(s, rx + 0.32, y + 1.25, rw - 0.64, 0.9, [[(lead, {"font": SEMI, "color": INK}), (rest, {})]], size=15.5,
         color=BODY)
number(s)
notes(s, """Here's our main result. For the three weak models, a function fixed 81 percent of the tasks they had failed, 87 out of
108. A checked note fixed 25 percent, and the generic note 11. So the note beats generic advice, but the function
fixed three times as many. For the two middle models the gap closes: 69 percent with a note, 85 with a function. So
notes start to work once the student is strong enough to follow them. Keep that in mind, because it didn't hold with
every teacher. Harsh will take it from here.""", "Alfredo")

# ================================================================ 6. teachers
s = new_slide()
heading(s, "Result 2", "The best solver was not the best teacher")
picture(s, "teachers.png", M, 1.92, CW)
card(s, M, 4.95, CW, 1.95)
text(s, M + 0.3, 5.13, CW - 0.6, 0.35, [[("Why: ", {"font": SEMI, "color": INK}),
                                         ("GLM's functions did the whole job, so the student had less to do itself. "
                                          "Same 184 student runs each:", {})]], size=15.5, color=BODY)
picture(s, "mechanism.png", M + 0.3, 5.52, CW - 0.6)
number(s)
notes(s, """Thanks, Alfredo. Next we swapped the teacher: same students, same tasks, four different big models. On the left, how
often each one solved the tasks itself: all close, 61 to 68 out of 69. On the right, how many of the 122 student
failures its functions fixed: GLM 99, DeepSeek 74, Qwen 72, and Sol only 63. So the best solver, Sol, was the worst
teacher, and GLM, the cheapest, taught best. Why? Look at the bottom. Errors inside the functions were about the same,
14 runs against 13. The difference is the student's own code: 39 runs for GLM against 91 for Sol. GLM's functions do the whole job,
so the student calls one and it's done, in a median of 2 steps instead of 10.""", "Harsh")

# ================================================================ 7. cost
s = new_slide()
heading(s, "Result 3", "The function is also the cheaper buy")
picture(s, "cost.png", M, 1.92, CW)
card(s, M, 6.2, CW, 0.72, radius=0.16)
text(s, M + 0.3, 6.2, CW - 0.6, 0.72, [[("Charged: ", {"font": SEMI, "color": INK}),
                                        ("building the help, every use, and renting the teacher whenever the help "
                                         "still failed.   ", {}),
                                        ("Caveat: ", {"font": SEMI, "color": INK}),
                                        ("priced with cached input, renting Sol or Qwen directly was cheaper than "
                                         "either kind of help.", {})]], size=14, color=BODY, anchor=MSO_ANCHOR.MIDDLE)
number(s)
notes(s, """Is it worth the money? We charged for everything: building the help, every use, and renting the teacher whenever the
help still failed. On the left, with GLM teaching, the function costs 79 percent as much as renting after 10 uses, and 64 percent after 30, where the whole band is below the renting line. The note never gets cheaper than renting. On the right, for each
teacher, how often the note was cheaper than the function over 10 uses: 10 to 38 percent, always under half. So the
function is the better buy with every teacher. One caveat: with cached-input prices, just renting Sol or Qwen was
cheaper than either kind of help.""", "Harsh")

# ================================================================ 8. takeaways
s = new_slide()
heading(s, "Takeaways", "What we take away")
gw, gh = (CW - 0.3) / 2, 1.78
for i, (head, body) in enumerate([
        ("Compile, don't coach.",
         "With all four teachers, functions fixed 52–81% of the failures; checked notes fixed 21–31%."),
        ("Choose the teacher by its functions.",
         "Not by its own score or its price: the cheapest model, GLM, taught best."),
        ("Notes close the gap only sometimes.",
         "Stronger students caught up with a note when GLM taught them, not with the other three teachers."),
        ("Students can't foresee failure.",
         "Their own forecast is at chance (AUROC 0.51), so a system can't simply ask them when to get help.")]):
    x, y = M + (i % 2) * (gw + 0.3), 1.98 + (i // 2) * (gh + 0.28)
    card(s, x, y, gw, gh)
    badge(s, x + 0.3, y + 0.3, i + 1, size=0.4, font_size=15)
    text(s, x + 0.85, y + 0.3, gw - 1.1, 0.4, one_line(head, SEMI, 19, gw - 1.1), size=19, font=SEMI,
         anchor=MSO_ANCHOR.MIDDLE)
    text(s, x + 0.3, y + 0.92, gw - 0.6, 0.8, body, size=15.5, color=BODY)
text(s, M, 6.18, CW, 0.7, [[("Limits: ", {"font": SEMI, "color": INK}),
                            ("the 23 families were picked where GLM's function worked · one run per task · simulated "
                             "apps.", {})],
                           [("Next: ", {"font": SEMI, "color": INK}),
                            ("check each function with the student before keeping it.", {})]],
     size=14, color=SECONDARY, after=4)
number(s)
notes(s, """So, four takeaways. One: compile, don't coach. With every teacher, functions fixed 52 to 81 percent of the failures,
notes only 21 to 31. Two: pick the teacher by its functions, not by its own score or price. The cheapest model taught
best. Three: notes closed the gap for stronger students only when GLM was teaching. Four: the small models can't
predict their own failures. Their forecast was a coin flip, an AUROC of 0.51, so you can't just ask them when they
need help. Our limits: we picked families where GLM's function worked, ran each task once, and used simulated apps.
Next, we'd check each function with the student before keeping it. Bill will show you the demo.""", "Harsh")

# ================================================================ 9. demo hand-off
s = new_slide(dark=True)
heading(s, "Live demo", "One lesson, then the small model on its own", dark=True)
tw3 = (CW - 0.6) / 3
for i, (head, body) in enumerate([("Alone, it fails", "A small model tries a new version of a task and gets it "
                                                      "wrong."),
                                  ("One lesson", "The big model solved version 1 once; its run became one "
                                                 "function."),
                                  ("Then it passes", "Same small model, next version, with the function: done in "
                                                     "about two steps.")]):
    x = M + i * (tw3 + 0.3)
    card(s, x, 2.0, tw3, 2.7, TILE, radius=0.22)
    text(s, x + 0.32, 2.18, 1.2, 0.95, str(i + 1), size=54, font=SEMI, color=BLUE_ON_DARK)
    text(s, x + 0.32, 3.2, tw3 - 0.64, 0.45, one_line(head, SEMI, 21, tw3 - 0.64), size=21, font=SEMI,
         color=WHITE)
    text(s, x + 0.32, 3.68, tw3 - 0.64, 0.9, body, size=15.5, color=ON_DARK_MUTED)
closing = "Graded by the apps' final state, never by what the model says it did."
text(s, M, 5.45, CW, 0.6, [[(one_line(closing, SEMI, 26, CW, -50), {"spc": -50})]], size=26, font=SEMI, color=WHITE)
number(s)
notes(s, """Thanks, Harsh. In the demo you'll see a small model fail a task on its own, then the one function the big model built
from a single run, and then the same small model finishing the next version with it. It's all graded by the apps'
final state, not by what the model says it did.""", "Bill")

# ================================================================ backup: the ablation
s = new_slide()
heading(s, "Backup", "What helps is the code, and having it loaded")
picture(s, "ablation.png", M, 1.98, CW)
text(s, M, 6.35, CW, 0.3, "Weak models, the same 63 failed tasks for all three forms. Bars show 95% intervals.",
     size=13, color=SECONDARY)
number(s)
hide(s)
notes(s, """Backup, if someone asks why the function works. We split it in two. On the same 63 tasks, the note fixed 43
percent. The very same function pasted in as plain text fixed 63 percent, so what the code says is worth about 21
points. Loaded and ready to call, it fixed 76 percent, and across all 119 tasks loading beat pasting by 24 points. So
the small model gains from the code itself, and again from not having to retype it.""")

# ================================================================ backup: the four teachers
s = new_slide()
heading(s, "Backup", "The four teachers side by side")
names = ["GPT-6.2 Sol", "GLM-5.3-Flash", "DeepSeek-V4.1-Flash", "Qwen3.8-27B"]
rows = [("Solved alone (of 69)", ["68", "65", "64", "61"]),
        ("Price per task, list", ["15.5¢", "2.2¢", "4.5¢", "9.2¢"]),
        ("Failures fixed by its functions (of 122)", ["63", "99", "74", "72"]),
        ("… by its checked notes", ["29", "37", "26", "38"]),
        ("… by the generic note (rerun each time)", ["19", "15", "17", "18"]),
        ("Note cheaper than function, 10 uses", ["34%", "10%", "24%", "38%"]),
        ("Stronger students catch up with a note?", ["undecided", "yes", "undecided", "undecided"])]
x0, cwid, top, rh = 4.75, 1.95, 1.95, 0.55
card(s, x0 + cwid + 0.06, top - 0.06, cwid - 0.12, 0.62 + len(rows) * rh + 0.18, FUNCTION_TINT, radius=0.2)
for j, name in enumerate(names):
    text(s, x0 + j * cwid, top, cwid, 0.5, one_line(name, SEMI, 13.5, cwid - 0.1), size=13.5, font=SEMI,
         align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.BOTTOM)
for i, (label, values) in enumerate(rows):
    y = top + 0.68 + i * rh
    text(s, M, y, x0 - M - 0.2, rh, one_line(label, SANS, 15, x0 - M - 0.2), size=15, color=BODY,
         anchor=MSO_ANCHOR.MIDDLE)
    for j, value in enumerate(values):
        strong = j == 1 and i == 2
        text(s, x0 + j * cwid, y, cwid, rh, value, size=16 if strong else 15.5, font=SEMI if strong else SANS,
             color=FUNCTION if strong else INK, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    if i < len(rows) - 1:
        rule(s, M, y + rh, x0 + 4 * cwid)
footnote = ("Same four students, same 23 families, same 122 failed tasks. A teacher that failed version 1 of a family "
            "built nothing there (DeepSeek and Qwen: 3 families each).")
text(s, M, 6.62, CW, 0.3, one_line(footnote, SANS, 12, CW), size=12, color=SECONDARY)
number(s)
hide(s)
notes(s, """Backup, for questions about the teacher comparison. Every count here is recounted from the run rows. The
number to point at is GLM's 99 of 122.""")

# ================================================================ backup: noise and selection
s = new_slide()
heading(s, "Backup", "Is it noise, or the families we picked?")
cw2 = (CW - 0.3) / 2
for i, (head, body) in enumerate([
        ("Not run-to-run noise",
         "Rerunning the identical generic note flips 22 to 24 of the tasks, evenly both ways. The function gaps all "
         "run one way: GLM's function fixed 38 tasks that Sol's did not, and Sol's fixed 2 that GLM's did not."),
        ("Not only the families we picked",
         "The 23 families are where GLM's function worked. For Sol to pass GLM over all 30, its functions would have "
         "to fix 77% of the 39 failures in the other 7 families, against 54% on these 23.")]):
    x = M + i * (cw2 + 0.3)
    card(s, x, 1.98, cw2, 2.45)
    text(s, x + 0.35, 2.25, cw2 - 0.7, 0.45, one_line(head, SEMI, 21, cw2 - 0.7), size=21, font=SEMI)
    text(s, x + 0.35, 2.85, cw2 - 0.7, 2.0, body, size=16, color=BODY, spacing=1.05)
text(s, M, 4.75, CW, 0.6, "Selection could explain the smaller gap between GLM and DeepSeek. It cannot explain the gap "
                         "between GLM and Sol.", size=16, color=SECONDARY)
number(s)
hide(s)
notes(s, """Backup, for "could this be chance, or the families you picked?" Rerunning the identical generic note flips
22 to 24 tasks, evenly both ways, so that's the noise level. The function gaps all go one way: GLM's function fixed 38
tasks that Sol's didn't, and Sol's fixed only 2 that GLM's didn't. On selection: for Sol to beat GLM over all 30
families, its functions would have to fix 77 percent of the failures in the other 7, against 54 percent on these 23.
These numbers are from the paired comparisons, after the data.""")

# ================================================================ backup: grading real apps
s = new_slide()
heading(s, "Backup", "Grading real apps, where there is no checker")
g4 = (CW - 3 * 0.25) / 4
for i, (head, body) in enumerate([
        ("Checks first", "Yes/no questions about the end state, written before any run."),
        ("Code reads the app", "After the run, code reads the app's real state and answers every check it can."),
        ("A judge for the rest", "It sees only that state, never what the agent said. It is asked twice and must "
                                 "quote the state."),
        ("Doubt goes to a person", "Two different answers, “can't tell”, or a quote that isn't there: a person "
                                   "decides.")]):
    x = M + i * (g4 + 0.25)
    card(s, x, 1.98, g4, 2.5)
    badge(s, x + 0.28, 2.25, i + 1, size=0.36, font_size=14)
    text(s, x + 0.28, 2.8, g4 - 0.44, 0.4, one_line(head, SEMI, 15, g4 - 0.44), size=15, font=SEMI)
    text(s, x + 0.28, 3.25, g4 - 0.5, 1.5, body, size=14.5, color=BODY)
text(s, M, 4.8, CW, 0.8, "The agent's code runs in a separate worker with no keys. It is blocked from files, the "
                          "network and other processes, and the operating system caps its memory.", size=15,
     color=SECONDARY)
number(s)
hide(s)
notes(s, """Backup, for the real-app version of the demo and for questions about using an LLM as a judge. The checks
are written before any run. After the run, code reads the app's real state and answers every check it can. The judge
only sees that state, never what the agent said; it's asked twice and has to quote the state. Anything in doubt goes to
a person.""")

prs.save(OUT)
spoken = [len(sl.notes_slide.notes_text_frame.text.split()) for sl in prs.slides if sl._element.get("show") != "0"]
print("wrote", OUT, "|", sum(spoken), "words spoken on", len(spoken), "slides:", spoken)
