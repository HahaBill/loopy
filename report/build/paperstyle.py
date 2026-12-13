"""One figure style for the whole report, matched to the ACM `acmart` sigconf template.

Text in every figure is set by LaTeX with the template's own fonts (Linux Libertine for text, newtxmath for math), so
a figure's labels look like the paper's text. Sizes are the template's: a column is 241.1 pt (3.33 in) wide and the
full text block 506.3 pt (7.0 in). Labels are 7 to 8 pt, close to the caption size, and never smaller than 6.5 pt.

Colors follow the help form everywhere in the report, never the rank: the same form has the same color, marker and
name in every figure. The palette is Okabe and Ito's, checked with the dataviz skill's validator (all-pairs color-blind
separation, normal-vision separation and 3:1 contrast on white all pass). Gray marks the generic-note control; it never
shares a plot with the green code-as-text series, whose color it is too close to under deuteranopia. Every series also
has its own marker, so the figures read in grayscale.
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

COLUMN = 3.33  # inches, \columnwidth of acmart sigconf
TEXT = 7.0     # inches, \textwidth

INK = "#191919"
INK_SOFT = "#5f5f5f"
GRID = "#e6e6e6"
AXIS = "#9a9a9a"

FORM = {
    #            color      marker  label
    "function": ("#0072B2", "o", "Function"),
    "note":     ("#D55E00", "s", "Checked note"),
    "text":     ("#009E73", "D", "Function as text"),
    "control":  ("#8C8C8C", "^", "Generic note"),
}

PREAMBLE = "\n".join([
    r"\usepackage[T1]{fontenc}",
    r"\usepackage[tt=false,type1=true]{libertine}",
    r"\usepackage[libertine]{newtxmath}",
    r"\usepackage{xcolor}",
])


def use() -> None:
    plt.rcParams.update({
        "text.usetex": True,
        "text.latex.preamble": PREAMBLE,
        "font.family": "serif",
        "font.size": 7.5,
        "axes.labelsize": 7.5,
        "axes.titlesize": 8,
        "xtick.labelsize": 7,
        "ytick.labelsize": 7,
        "legend.fontsize": 7,
        "axes.linewidth": 0.5,
        "axes.edgecolor": AXIS,
        "axes.labelcolor": INK,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": False,
        "grid.color": GRID,
        "grid.linewidth": 0.5,
        "xtick.color": AXIS,
        "ytick.color": AXIS,
        "xtick.labelcolor": INK,
        "ytick.labelcolor": INK,
        "xtick.major.width": 0.5,
        "ytick.major.width": 0.5,
        "xtick.major.size": 2.5,
        "ytick.major.size": 2.5,
        "xtick.major.pad": 2,
        "ytick.major.pad": 2,
        "lines.linewidth": 1.0,
        "lines.markersize": 4,
        "errorbar.capsize": 0,
        "legend.frameon": False,
        "legend.handlelength": 1.2,
        "legend.handletextpad": 0.4,
        "legend.borderaxespad": 0.2,
        "legend.columnspacing": 1.0,
        "figure.dpi": 300,
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.015,
        "pdf.fonttype": 42,
    })


def percent_axis(axis, ticks=(0, 25, 50, 75, 100)) -> None:
    axis.set_ticks(ticks)
    axis.set_ticklabels([rf"{t}\%" for t in ticks])


def hgrid(ax) -> None:
    ax.yaxis.grid(True, color=GRID, linewidth=0.5)
    ax.set_axisbelow(True)


def vgrid(ax) -> None:
    ax.xaxis.grid(True, color=GRID, linewidth=0.5)
    ax.set_axisbelow(True)
