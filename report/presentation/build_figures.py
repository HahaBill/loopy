"""Figures for the Dec 7 talk, drawn from the recounted numbers (the report's data.json and the stage 3, 3b and 3c
analysis files). One color per form of help, as in the report: function blue, checked note orange, function as text
green, generic note gray (palette checked with the dataviz validator: all checks pass with direct labels). Segoe UI,
like the deck, so this script needs Windows fonts. Each figure is drawn at the exact size it takes on the slide, so
its text is the slide's text size.

    python report/presentation/build_figures.py
"""

from __future__ import annotations

import json
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import PathPatch, Rectangle  # noqa: E402
from matplotlib.path import Path as MPath  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
OUT = HERE / "figures"
RESULTS = REPO / "results" / "pilot"

FUNCTION, NOTE, TEXT, GENERIC = "#0071E3", "#DD5B00", "#1F9D55", "#8E8E93"
INK, SECONDARY, TERTIARY, WHITE = "#1D1D1F", "#6E6E73", "#86868B", "#FFFFFF"
GRID, BASE, CARD = "#E8E8ED", "#C7C7CC", "#F5F5F7"
FUNCTION_LIGHT, SOLVE = "#A6CDF5", "#D2D2D7"
SEMI = "semibold"
LABEL_BOX = {"boxstyle": "square,pad=0.1", "facecolor": WHITE, "edgecolor": "none"}  # keeps gridlines off labels

plt.rcParams.update({
    "font.family": "Segoe UI", "font.size": 15, "text.color": INK,
    "axes.edgecolor": BASE, "axes.linewidth": 1.0, "axes.labelcolor": SECONDARY, "axes.labelsize": 14,
    "xtick.color": SECONDARY, "ytick.color": SECONDARY, "xtick.labelsize": 13, "ytick.labelsize": 13,
    "xtick.major.size": 0, "ytick.major.size": 0, "xtick.major.pad": 7, "ytick.major.pad": 9,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False, "axes.spines.bottom": False,
    "axes.titlesize": 16, "axes.titleweight": SEMI, "axes.titlecolor": INK, "axes.titlelocation": "left",
    "axes.titlepad": 14, "savefig.dpi": 300, "figure.facecolor": WHITE, "axes.facecolor": "none",
})


def pct(x: float) -> str:
    return f"{100 * x:.0f}%"


def cents(usd: float) -> str:
    return f"{Decimal(str(usd * 100)).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)}¢ a task"


def save(fig, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    # Opaque, in the color of what sits behind it on the slide (transparent PNGs fringe when PowerPoint resamples
    # them). No tight crop: the file is exactly the size it takes on the slide.
    fig.savefig(OUT / name, facecolor=fig.get_facecolor())
    plt.close(fig)


def grid(ax, axis: str) -> None:
    (ax.yaxis if axis == "y" else ax.xaxis).grid(True, color=GRID, lw=1)
    ax.set_axisbelow(True)


KAPPA = 0.5523  # cubic Bezier handle length for a quarter circle


def rounded(ax, left, bottom, width, height, color, corners, radius_pt=6.0, zorder=2):
    """A rectangle in data units whose listed corners ('bl', 'br', 'tr', 'tl') are rounded with a radius in points,
    so the corners stay circular whatever the two axis scales are. Call it once the axis limits are final."""
    box = ax.get_window_extent()
    (x0, x1), (y0, y1) = ax.get_xlim(), ax.get_ylim()
    r_px = radius_pt * ax.figure.dpi / 72
    rx = min(r_px * (x1 - x0) / box.width, width / 2)
    ry = min(r_px * (y1 - y0) / box.height, height / 2)
    r = {c: (rx, ry) if c in corners else (0.0, 0.0) for c in ("bl", "br", "tr", "tl")}
    left_, right_, low, high, k = left, left + width, bottom, bottom + height, KAPPA
    (blx, bly), (brx, bry), (trx, try_), (tlx, tly) = r["bl"], r["br"], r["tr"], r["tl"]
    verts = [(left_ + blx, low), (right_ - brx, low),
             (right_ - brx + k * brx, low), (right_, low + bry - k * bry), (right_, low + bry),
             (right_, high - try_),
             (right_, high - try_ + k * try_), (right_ - trx + k * trx, high), (right_ - trx, high),
             (left_ + tlx, high),
             (left_ + tlx - k * tlx, high), (left_, high - tly + k * tly), (left_, high - tly),
             (left_, low + bly),
             (left_, low + bly - k * bly), (left_ + blx - k * blx, low), (left_ + blx, low),
             (left_ + blx, low)]
    c4 = [MPath.CURVE4] * 3
    codes = [MPath.MOVETO, MPath.LINETO, *c4, MPath.LINETO, *c4, MPath.LINETO, *c4, MPath.LINETO, *c4,
             MPath.CLOSEPOLY]
    patch = PathPatch(MPath(verts, codes), facecolor=color, edgecolor="none", zorder=zorder)
    ax.add_patch(patch)
    return patch


def legend_row(fig, x_in: float, y: float, items, size: float = 14) -> None:
    """Colored dots with dark labels in one row, from x_in inches at height y (a figure fraction)."""
    renderer = fig.canvas.get_renderer()
    width = fig.get_figwidth()
    x = x_in / width
    for color, label in items:
        fig.add_artist(Line2D([x + 0.07 / width], [y], marker="o", ms=10, color=color, lw=0,
                              transform=fig.transFigure))
        t = fig.text(x + 0.2 / width, y, label, va="center", fontsize=size, color=INK)
        x = t.get_window_extent(renderer).x1 / fig.bbox.width + 0.38 / width


data = json.loads((REPO / "report" / "build" / "data.json").read_text(encoding="utf-8"))
analyses = {key: json.loads((RESULTS / stage / "analysis_stage3.json").read_text(encoding="utf-8"))
            for key, stage in (("sol", "stage3"), ("deepseek", "stage3b"), ("qwen", "stage3c"))}
glm_block = analyses["qwen"]["reference_glm_5_3_flash_list_price"]

# ---------------------------------------------------------------- 1. what each form fixes, by student strength
fig = plt.figure(figsize=(7.6, 4.75))
ax = fig.add_axes([0.1, 0.19, 0.885, 0.68])
groups = [("weak", "Weak models", "3 models · 108 failed tasks"),
          ("middle", "Middle models", "2 models · 26 failed tasks")]
forms = [("control", "Generic note", GENERIC), ("note", "Checked note", NOTE), ("function", "Function", FUNCTION)]
ax.set_xlim(-0.56, 1.56)
ax.set_ylim(0, 1.16)
ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0], ["0%", "25%", "50%", "75%", "100%"])
ax.set_xticks([])
grid(ax, "y")
width, gap = 0.25, 0.045
for g, (key, head, sub) in enumerate(groups):
    for i, (form, _, color) in enumerate(forms):
        v = data["partA"][key][form]
        x = g + (i - 1) * (width + gap)
        rounded(ax, x - width / 2, 0, width, v["rate"], color, ("tl", "tr"))
        ax.errorbar(x, v["rate"], yerr=[[v["rate"] - v["low"]], [v["high"] - v["rate"]]], fmt="none",
                    ecolor=SECONDARY, elinewidth=1.2, capsize=4, capthick=1.2, zorder=3)
        ax.text(x, v["high"] + 0.035, pct(v["rate"]), ha="center", va="bottom", fontsize=17, fontweight=SEMI,
                color=INK, bbox=LABEL_BOX)
    ax.text(g, -0.07, head, ha="center", va="top", fontsize=16, fontweight=SEMI, color=INK,
            transform=ax.get_xaxis_transform())
    ax.text(g, -0.165, sub, ha="center", va="top", fontsize=13.5, color=SECONDARY,
            transform=ax.get_xaxis_transform())
ax.axhline(0, color=BASE, lw=1.2, zorder=3)
legend_row(fig, 0.02, 0.955, [(color, name) for _, name, color in forms], size=14.5)
save(fig, "fix_by_strength.png")

# ---------------------------------------------------------------- 2. the ablation, with the two differences marked
fig = plt.figure(figsize=(11.83, 4.1))
ax = fig.add_axes([0.255, 0.17, 0.43, 0.79])
rows = [("note", "Checked note", NOTE), ("text", "Function, pasted in as text", TEXT),
        ("function", "Function, loaded and called", FUNCTION)]
ys = {key: y for y, (key, _, _) in enumerate(reversed(rows))}
ax.set_xlim(0, 1.02)
ax.set_ylim(-0.5, len(rows) - 0.5)
ax.set_xticks([0, 0.25, 0.5, 0.75, 1.0], ["0%", "25%", "50%", "75%", "100%"])
grid(ax, "x")
for key, label, color in rows:
    v = data["partB"]["primary"][key]
    y = ys[key]
    rounded(ax, 0, y - 0.28, v["rate"], 0.56, color, ("tr", "br"))
    ax.errorbar(v["rate"], y, xerr=[[v["rate"] - v["low"]], [v["high"] - v["rate"]]], fmt="none", ecolor=SECONDARY,
                elinewidth=1.2, capsize=4, capthick=1.2, zorder=3)
    ax.text(v["high"] + 0.025, y, pct(v["rate"]), va="center", fontsize=17, fontweight=SEMI, color=INK,
            bbox=LABEL_BOX)
    ax.text(0.022, y, f"{v['k']} of {v['n']}", va="center", fontsize=13.5, color=WHITE, fontweight=SEMI)
ax.set_yticks([ys[k] for k, _, _ in rows], [label for _, label, _ in rows])
ax.tick_params(axis="y", labelsize=15, labelcolor=INK)
ax.axvline(0, color=BASE, lw=1.2, zorder=3)
ax.set_xlabel("Failed tasks fixed, the same 63 tasks for all three", labelpad=8)
diffs, rec = data["partB"]["primary_differences"], data["partB"]["record"]
brackets = [
    (("note", "text"), f"+{100 * diffs['text_minus_note']['point']:.0f} points", "for the code itself",
     f"95%: {100 * diffs['text_minus_note']['low']:.0f} to {100 * diffs['text_minus_note']['high']:.0f}"),
    (("text", "function"), f"+{100 * rec['F_minus_T_all']:.0f} points", "for loading it (all 119 tasks)",
     f"95%: {100 * rec['F_minus_T_all_interval']['low']:.0f} to {100 * rec['F_minus_T_all_interval']['high']:.0f}")]
for (lo, hi), head, what, ci in brackets:
    y0, y1 = ys[lo] - 0.06, ys[hi] + 0.06
    xb = 1.1
    ax.plot([xb, xb + 0.025, xb + 0.025, xb], [y0, y0, y1, y1], color=BASE, lw=1.3, clip_on=False,
            solid_capstyle="round")
    mid = (ys[lo] + ys[hi]) / 2
    ax.text(xb + 0.065, mid + 0.2, head, va="center", fontsize=17, fontweight=SEMI, color=INK, clip_on=False)
    ax.text(xb + 0.065, mid - 0.06, what, va="center", fontsize=14, color=INK, clip_on=False)
    ax.text(xb + 0.065, mid - 0.3, ci, va="center", fontsize=13, color=SECONDARY, clip_on=False)
save(fig, "ablation.png")

# ---------------------------------------------------------------- 3. four teachers: solving versus teaching


def fixed(block: dict, form: str) -> int:
    return sum(v[f"{form}_fixed"] for v in block["per_student"].values())


teachers = [
    ("GPT-6.2 Sol", analyses["sol"]["list_price"]["teacher_alone"]["passed"],
     fixed(analyses["sol"]["list_price"], "function"), 0.1545),
    ("GLM-5.3-Flash", glm_block["teacher_alone"]["passed"], fixed(glm_block, "function"), 0.0221),
    ("DeepSeek-V4.1-Flash", analyses["deepseek"]["list_price"]["teacher_alone"]["passed"],
     fixed(analyses["deepseek"]["list_price"], "function"), 0.0447),
    ("Qwen3.8-27B", analyses["qwen"]["list_price"]["teacher_alone"]["passed"],
     fixed(analyses["qwen"]["list_price"], "function"), 0.0923),
]
assert [t[1] for t in teachers] == [68, 65, 64, 61] and [t[2] for t in teachers] == [63, 99, 74, 72], teachers
fig = plt.figure(figsize=(11.83, 2.85))
left = fig.add_axes([0.205, 0.03, 0.32, 0.72])
right = fig.add_axes([0.635, 0.03, 0.32, 0.72])
for axis, head in ((left, "Solved the task itself"), (right, "Student failures its functions fixed")):
    axis.set_xlim(0, 1.2)
    axis.set_ylim(-0.5, len(teachers) - 0.5)
    axis.set_xticks([])
    axis.set_yticks([])
    axis.axvline(0, color=BASE, lw=1.2, zorder=3)
    axis.set_title(head)
for y, (name, alone, fixes, rent) in zip(range(len(teachers))[::-1], teachers):
    best_solver, best_teacher = name == "GPT-6.2 Sol", name == "GLM-5.3-Flash"
    rounded(left, 0, y - 0.29, alone / 69, 0.58, INK if best_solver else SOLVE, ("tr", "br"), radius_pt=5)
    left.text(alone / 69 + 0.025, y, f"{alone} of 69", va="center", fontsize=14, color=INK,
              fontweight=SEMI if best_solver else "normal")
    rounded(right, 0, y - 0.29, fixes / 122, 0.58, FUNCTION if best_teacher else FUNCTION_LIGHT, ("tr", "br"),
            radius_pt=5)
    right.text(fixes / 122 + 0.025, y, f"{fixes} of 122", va="center", fontsize=14, color=INK,
               fontweight=SEMI if best_teacher else "normal")
    left.text(-0.045, y + 0.15, name, ha="right", va="center", fontsize=15, color=INK,
              transform=left.get_yaxis_transform())
    left.text(-0.045, y - 0.21, cents(rent), ha="right", va="center", fontsize=13, color=SECONDARY,
              transform=left.get_yaxis_transform())
save(fig, "teachers.png")

# ---------------------------------------------------------------- 4. why: where the student runs went wrong
# Sits on a light gray card on the slide, so the gaps between segments are the card's color.
errors = data["errors"]
fig = plt.figure(figsize=(11.23, 1.3), facecolor=CARD)
ax = fig.add_axes([0.16, 0.0, 0.62, 0.64])
ax.set_xlim(0, 184)
ax.set_ylim(-0.5, 1.5)
ax.axis("off")
segments = [("no execution error", SOLVE, INK), ("first error inside the function", GENERIC, WHITE),
            ("first error in the student's own code", INK, WHITE)]
for y, key, label in ((1, "glm", "GLM's functions"), (0, "sol", "Sol's functions")):
    e = errors[key]
    counts = [e["runs"] - e["with_error"], e["first_error_inside"], e["first_error_outside"]]
    assert sum(counts) == e["runs"] == 184, e
    capsule = rounded(ax, 0, y - 0.33, sum(counts), 0.66, "none", ("bl", "br", "tr", "tl"), radius_pt=6)
    start = 0
    for (_, color, ink), count in zip(segments, counts):
        piece = Rectangle((start, y - 0.33), count, 0.66, facecolor=color, edgecolor="none", zorder=2)
        ax.add_patch(piece)
        piece.set_clip_path(capsule)
        if count >= 9:
            ax.text(start + count / 2, y, str(count), ha="center", va="center", fontsize=13.5, color=ink,
                    fontweight=SEMI)
        start += count
        if start < sum(counts):
            ax.plot([start, start], [y - 0.33, y + 0.33], color=CARD, lw=2.5, zorder=3, solid_capstyle="butt")
    ax.text(-3, y, label, ha="right", va="center", fontsize=15, color=INK)
    ax.text(189, y, f"median {e['median_steps']:.0f} steps per run", va="center", fontsize=14, color=SECONDARY)
legend_row(fig, 0.16 * 11.23, 0.86, [(color, name) for name, color, _ in segments], size=13.5)
save(fig, "mechanism.png")

# ---------------------------------------------------------------- 5. cost: relative to renting, and against the note
fig = plt.figure(figsize=(11.83, 4.2))
curve = fig.add_axes([0.06, 0.16, 0.45, 0.7])
share = fig.add_axes([0.735, 0.16, 0.245, 0.7])
uses, xs = ["1", "3", "10", "30"], [1, 3, 10, 30]
curve.set_xscale("log")
curve.set_xlim(0.85, 33)
curve.set_ylim(-0.3, 6.4)
for form, color, name in (("note", NOTE, "Checked note"), ("function", FUNCTION, "Function")):
    c = data["cost_curves"]["glm_list"][form]
    curve.fill_between(xs, [c[u]["low"] for u in uses], [c[u]["high"] for u in uses], color=color, alpha=0.12, lw=0)
    curve.plot(xs, [c[u]["point"] for u in uses], color=color, lw=2.8, marker="o", ms=8, mec=WHITE, mew=1.8,
               zorder=3, solid_capstyle="round")
curve.axhline(1.0, color=INK, lw=1.2, ls=(0, (4, 3)))
curve.text(0.95, 0.62, "renting GLM every time", va="center", fontsize=13, color=INK)
f10, f30 = data["cost_curves"]["glm_list"]["function"]["10"], data["cost_curves"]["glm_list"]["function"]["30"]
for u, point in ((10, f10), (30, f30)):
    curve.text(u, point["low"] - 0.27, f"{point['point']:.2f}×", ha="center", va="center", fontsize=14,
               fontweight=SEMI, color=INK)
curve.set_xticks(xs, uses)
curve.minorticks_off()
curve.set_yticks([0, 1, 2, 3, 4, 5, 6], ["0", "1×", "2×", "3×", "4×", "5×", "6×"])
grid(curve, "y")
curve.set_xlabel("Times the task comes back", labelpad=8)
curve.set_title("Cost relative to renting, GLM as the teacher")
curve.legend(handles=[Line2D([0], [0], color=color, lw=0, marker="o", ms=10, label=name)
                      for color, name in ((NOTE, "Checked note"), (FUNCTION, "Function"))],
             loc="upper right", frameon=False, fontsize=14, labelcolor=INK, handlelength=0.8, handletextpad=0.6,
             borderaxespad=0.3)
rows = [("GLM-5.3-Flash", glm_block), ("DeepSeek-V4.1-Flash", analyses["deepseek"]["list_price"]),
        ("GPT-6.2 Sol", analyses["sol"]["list_price"]), ("Qwen3.8-27B", analyses["qwen"]["list_price"])]
share.set_xlim(0, 0.62)
share.set_ylim(-0.75, len(rows) - 0.25)
for y, (name, block) in zip(range(len(rows))[::-1], rows):
    q = block["cost_question"]["all_four"]
    low, high = q["interval_95"]["low"], q["interval_95"]["high"]
    share.plot([low, high], [y, y], color=SECONDARY, lw=1.6, solid_capstyle="butt", zorder=2)
    for end in (low, high):
        share.plot([end, end], [y - 0.12, y + 0.12], color=SECONDARY, lw=1.6)
    share.plot(q["note_cheaper_share"], y, "o", color=NOTE, ms=11, mec=WHITE, mew=2, zorder=3)
    share.text(q["note_cheaper_share"], y + 0.27, pct(q["note_cheaper_share"]), ha="center", va="bottom",
               fontsize=14, fontweight=SEMI, color=INK)
share.axvline(0.5, color=INK, lw=1.2, ls=(0, (4, 3)))
share.text(0.515, -0.55, "a tie", fontsize=13, color=SECONDARY, va="center")
share.set_yticks(range(len(rows))[::-1], [name for name, _ in rows])
share.tick_params(axis="y", labelsize=14, labelcolor=INK)
share.set_xticks([0, 0.25, 0.5], ["0%", "25%", "50%"])
grid(share, "x")
share.set_xlabel("Share of cases, over 10 uses", labelpad=8)
share.set_title("Note cheaper than function?")
save(fig, "cost.png")

print("wrote", sorted(p.name for p in OUT.glob("*.png")))
