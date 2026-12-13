"""Draw the report's data figures from report/build/data.json into report/figures/*.pdf.

    py report/build/figures.py

Every value drawn comes from data.json, which compute.py writes only after every recount matched the result files.
Intervals are the protocols' bootstrap over scenarios (95%, percentile). Nothing here computes a result.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import paperstyle as ps  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

plt = ps.plt
OUT = HERE.parent / "figures"

SHORT = {"gpt-oss-120b": "gpt-oss", "gemma-3-27b": "Gemma", "minimax-m3.1-flash": "MiniMax",
         "nemotron-3-super-120b": "Nemotron", "qwen3-235b-instruct": "Qwen-235B", "deepseek-v4.1-flash": "DeepSeek",
         "qwen3.8-27b": "Qwen3.8"}
ORDER = ("gpt-oss-120b", "gemma-3-27b", "minimax-m3.1-flash", "nemotron-3-super-120b", "qwen3-235b-instruct",
         "deepseek-v4.1-flash", "qwen3.8-27b")
FOUR = ("gpt-oss-120b", "gemma-3-27b", "minimax-m3.1-flash", "nemotron-3-super-120b")


def pct(x: float) -> float:
    return 100 * x


def point(ax, x, block, form, filled=True, orientation="v", size=4.0, ci=True, zorder=3):
    color, marker, _ = ps.FORM[form]
    y = pct(block["rate"])
    kw = dict(fmt=marker, color=color, ms=size, mew=0.8, elinewidth=0.8, zorder=zorder,
              mfc=color if filled else "white", mec=color)
    if ci and block.get("low") is not None and block["n"] > 2:
        err = [[y - pct(block["low"])], [pct(block["high"]) - y]]
        if orientation == "v":
            ax.errorbar([x], [y], yerr=err, **kw)
        else:
            ax.errorbar([y], [x], xerr=err, **kw)
    else:
        if orientation == "v":
            ax.plot([x], [y], marker, color=color, ms=size, mew=0.8, mfc=kw["mfc"], mec=color, zorder=zorder)
        else:
            ax.plot([y], [x], marker, color=color, ms=size, mew=0.8, mfc=kw["mfc"], mec=color, zorder=zorder)


# ------------------------------------------------------------------------------------------------- figure: strength

def fig_strength(d: dict) -> None:
    """Rows are students, weakest at the top; x is the share of the student's failed test tasks each form fixed."""
    A, strength = d["partA"]["per_student"], d["strength"]
    fig, ax = plt.subplots(figsize=(ps.COLUMN, 2.25))
    ys = [0, 1, 2, 3.45, 4.45, 5.9, 6.9]
    dy = {"function": -0.24, "note": 0.0, "control": 0.24}
    for y, key in zip(ys, ORDER):
        small = A[key]["note"]["n"] <= 2
        for form in ("control", "note", "function"):
            point(ax, y + dy[form], A[key][form], form, filled=not small, orientation="h", size=3.6)
    for ysep in (2.72, 5.17):
        ax.axhline(ysep, color=ps.AXIS, lw=0.4, zorder=0)
    for ymid, name in ((1, "weak"), (3.95, "middle"), (6.4, "strong")):
        ax.text(1.015, ymid, name, transform=ax.get_yaxis_transform(), rotation=270, ha="left", va="center",
                fontsize=6.8, color=ps.INK_SOFT)
    labels = []
    for key in ORDER:
        st, n = strength[key], A[key]["note"]["n"]
        labels.append(rf"{SHORT[key]} {round(100 * st['v1_passed'] / st['v1_tasks'])}\% \textcolor[HTML]{{5F5F5F}}"
                      rf"{{\scriptsize($n{{=}}{n}$)}}")
    ax.set_yticks(ys)
    ax.set_yticklabels(labels)
    ax.tick_params(axis="y", length=0)
    ax.set_ylim(7.45, -0.55)
    ax.set_xlim(-2, 102)
    ps.percent_axis(ax.xaxis)
    ps.vgrid(ax)
    ax.set_xlabel(r"Failed test tasks fixed")
    handles = [Line2D([], [], color=ps.FORM[f][0], marker=ps.FORM[f][1], ls="none", ms=3.8, label=ps.FORM[f][2])
               for f in ("function", "note", "control")]
    ax.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.42, 1.0), ncol=3)
    fig.savefig(OUT / "strength.pdf")
    plt.close(fig)


# ------------------------------------------------------------------------------------------------- figure: ablation

def fig_ablation(d: dict) -> None:
    B = d["partB"]
    fig, (a, b) = plt.subplots(1, 2, figsize=(ps.COLUMN, 1.45), gridspec_kw={"width_ratios": [1.05, 1], "wspace": 0.5})
    rows = (("note", "Checked note"), ("text", "Function as text"), ("function", "Loaded function"))
    for i, (form, label) in enumerate(rows):
        point(a, i, B["primary"][form], form, orientation="h")
        a.text(pct(B["primary"][form]["high"]) + 3, i, rf"{round(pct(B['primary'][form]['rate']))}\%",
               va="center", ha="left", fontsize=6.5, color=ps.INK_SOFT)
    a.set_yticks(range(3))
    a.set_yticklabels([r[1] for r in rows])
    a.tick_params(axis="y", length=0)
    a.set_ylim(-0.6, 2.6)
    a.set_xlim(0, 100)
    ps.percent_axis(a.xaxis, (0, 50, 100))
    ps.vgrid(a)
    a.set_xlabel(rf"Fixed, same {B['primary']['note']['n']} tasks")
    a.set_title(r"(a) Three forms", loc="left", fontsize=7.5)

    levels = ("1", "2", "3")
    for form, dxx in (("function", -0.06), ("text", 0.06)):
        color, marker, label = ps.FORM[form]
        xs = [int(l) + dxx for l in levels]
        ys = [pct(B["by_level"][l][f"{form}_ci"]["rate"]) for l in levels]
        lo = [y - pct(B["by_level"][l][f"{form}_ci"]["low"]) for l, y in zip(levels, ys)]
        hi = [pct(B["by_level"][l][f"{form}_ci"]["high"]) - y for l, y in zip(levels, ys)]
        b.errorbar(xs, ys, yerr=[lo, hi], fmt=marker + "-", color=color, ms=3.6, mew=0.8, lw=0.9, elinewidth=0.8,
                   label="Loaded function" if form == "function" else "Function as text")
    b.set_xticks([1, 2, 3])
    b.set_xticklabels([rf"{l}\\[-1pt]{{\scriptsize $n{{=}}{B['by_level'][l]['n']}$}}" for l in levels])
    b.set_xticklabels([rf"\shortstack{{{l}\\$n{{=}}{B['by_level'][l]['n']}$}}" for l in levels], fontsize=6.5)
    b.set_xlim(0.6, 3.4)
    b.set_ylim(0, 104)
    ps.percent_axis(b.yaxis, (0, 50, 100))
    ps.hgrid(b)
    b.set_xlabel("AppWorld difficulty")
    b.set_ylabel("Failed tasks fixed", labelpad=1)
    b.set_title(r"(b) By difficulty", loc="left", fontsize=7.5)
    b.legend(loc="lower left", fontsize=6.5, handlelength=1.6)
    fig.savefig(OUT / "ablation.pdf")
    plt.close(fig)


# ------------------------------------------------------------------------------------------------- figure: teachers

TEACHER_SHORT = {"glm": "GLM-5.3-Flash", "deepseek": "DeepSeek-V4.1-Flash", "qwen": "Qwen3.8-27B", "sol": "GPT-6.2 Sol"}
TEACHER_TINY = {"glm": "GLM", "deepseek": "DeepSeek", "qwen": "Qwen", "sol": "Sol"}


def fig_teachers(d: dict) -> None:
    """Four teachers, the same four students and the same 122 failed tasks. (a) what each teacher's help fixed;
    (b) the teacher's own score against what its functions fixed; (c) errors in the students' function runs."""
    F, T = d["four_teachers"], d["teachers"]
    order = F["order"]
    fig, (a, b, c) = plt.subplots(1, 3, figsize=(ps.TEXT, 1.72),
                                  gridspec_kw={"width_ratios": [1.3, 1.1, 0.95], "wspace": 0.5})

    # (a) fix rates per teacher
    dy = {"function": -0.25, "note": 0.0, "control": 0.25}
    for row, key in enumerate(order):
        for form in ("control", "note", "function"):
            block = F["teachers"][key]["control_where_ran" if form == "control" else "common"]
            point(a, row + dy[form], block if form == "control" else block[form], form, orientation="h", size=3.8)
    for row in range(1, len(order)):
        a.axhline(row - 0.5, color=ps.GRID, lw=0.5, zorder=0)
    a.set_yticks(range(len(order)))
    a.set_yticklabels([rf"\shortstack[r]{{{TEACHER_SHORT[k]}\\[-1pt]\textcolor[HTML]{{5F5F5F}}{{\scriptsize "
                       rf"\${T[k]['mean_cost_list']:.3f} a task}}}}" for k in order])
    a.tick_params(axis="y", length=0)
    a.set_ylim(len(order) - 0.5, -0.5)
    a.set_xlim(-2, 102)
    ps.percent_axis(a.xaxis)
    ps.vgrid(a)
    a.set_xlabel(rf"Share of the same {F['units']} failed tasks fixed")
    a.set_title(r"(a) What each teacher's help fixed", loc="left", fontsize=7.5)
    handles = [Line2D([], [], color=ps.FORM[f][0], marker=ps.FORM[f][1], ls="none", ms=3.8, label=ps.FORM[f][2])
               for f in ("function", "note", "control")]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 1.12), ncol=3)

    # (b) solving against teaching
    color = ps.FORM["function"][0]
    # DeepSeek's label sits above its interval, clear of the other teachers' intervals
    nudge = {"glm": (0.45, 0.0, "left"), "deepseek": (0.35, 23.0, "right"), "qwen": (-0.45, 0.0, "right"),
             "sol": (0.45, 0.0, "left")}
    for key in order:
        blk = F["teachers"][key]["common"]["function"]
        x, y, n = T[key]["passed"], blk["k"], blk["n"]
        b.errorbar([x], [y], yerr=[[y - n * blk["low"]], [n * blk["high"] - y]], fmt="o", color=color, ms=4.2,
                   mew=0.8, elinewidth=0.8, zorder=3)
        dx, dyy, ha = nudge[key]
        b.text(x + dx, y + dyy, TEACHER_TINY[key], ha=ha, va="center", fontsize=6.8, color=ps.INK)
    b.set_xlim(58.2, 71.3)
    b.set_ylim(40, 116)
    b.set_xticks([60, 63, 66, 69])
    b.set_yticks([50, 75, 100])
    ps.hgrid(b)
    ps.vgrid(b)
    b.set_xlabel(r"Tasks passed alone (of 69)")
    b.set_ylabel(rf"Fixed by its functions (of {F['units']})")
    b.set_title(r"(b) Solving against teaching", loc="left", fontsize=7.5)

    # (c) the students' function runs where all four teachers built a function
    runs = F["teachers"]["glm"]["function_runs_shared"]["runs"]
    for row, key in enumerate(order):
        x = F["teachers"][key]["function_runs_shared"]
        c.plot([0, x["with_error"]], [row, row], color=color, lw=1.1, solid_capstyle="butt", zorder=2)
        c.plot([x["with_error"]], [row], "o", color=color, ms=4.2, mew=0.8, zorder=3)
        steps = f"{x['median_steps']:g}"
        c.text(x["with_error"] + 5, row, rf"{x['with_error']} \textcolor[HTML]{{5F5F5F}}{{\scriptsize (median "
               rf"{steps} steps)}}", ha="left", va="center", fontsize=6.8, color=ps.INK)
    c.set_yticks(range(len(order)))
    c.set_yticklabels([TEACHER_TINY[k] for k in order])
    c.tick_params(axis="y", length=0)
    c.set_ylim(len(order) - 0.5, -0.5)
    c.set_xlim(0, runs)
    c.set_xticks([0, 30, 60, 90, 120])
    ps.vgrid(c)
    c.set_xlabel(rf"Runs with an execution error (of {runs})")
    c.set_title(r"(c) Students' runs with the function", loc="left", fontsize=7.5)
    fig.savefig(OUT / "teachers.pdf")
    plt.close(fig)


# ------------------------------------------------------------------------------------------------- figure: cost

def fig_cost(d: dict) -> None:
    """Cost of serving a task N times relative to renting, one panel per teacher, at list price; for the two teachers
    whose provider bills cached input at a lower price, dashed lines show the same curves at the billed price."""
    C, T = d["cost_curves"], d["teachers"]
    uses = ("1", "3", "10", "30")
    panels = (("glm", "(a) GLM-5.3-Flash"), ("deepseek", "(b) DeepSeek-V4.1-Flash"), ("qwen", "(c) Qwen3.8-27B"),
              ("sol", "(d) GPT-6.2 Sol"))
    billed = ("qwen", "sol")
    fig, axes = plt.subplots(1, 4, figsize=(ps.TEXT, 1.75), sharey=True, gridspec_kw={"wspace": 0.1})
    lows, highs = [], []
    for ax, (key, title) in zip(axes, panels):
        name = f"{key}_list"
        for form, nudge in (("note", 1.05), ("function", 0.95)):
            color, marker, label = ps.FORM[form]
            xs = [int(u) * nudge for u in uses]
            ys = [C[name][form][u]["point"] for u in uses]
            lo = [C[name][form][u]["low"] for u in uses]
            hi = [C[name][form][u]["high"] for u in uses]
            lows += lo
            highs += hi
            ax.fill_between(xs, lo, hi, color=color, alpha=0.13, lw=0, zorder=1)
            ax.plot(xs, ys, marker + "-", color=color, ms=3.4, mew=0.8, lw=0.9, zorder=3)
            if key in billed:
                yb = [C[f"{key}_billed"][form][u]["point"] for u in uses]
                highs += yb
                ax.plot(xs, yb, marker, color=color, ms=3.2, mew=0.7, mfc="white", mec=color, zorder=2,
                        ls=(0, (2.2, 1.6)), lw=0.8)
        ax.axhline(1.0, color=ps.INK, lw=0.8, ls=(0, (3, 2)), zorder=2)
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xticks([1, 3, 10, 30])
        ax.set_xticklabels(["1", "3", "10", "30"])
        ax.minorticks_off()
        ax.set_xlim(0.78, 39)
        ax.set_title(title, loc="left", fontsize=7.5, pad=11)
        rent = rf"renting: \${T[key]['mean_cost_list']:.3f} a task"
        if key in billed:
            rent += rf" (\${T[key]['mean_cost_billed']:.3f} cached)"
        ax.text(0.0, 1.02, rent, transform=ax.transAxes, fontsize=6.3, color=ps.INK_SOFT, va="bottom", ha="left")
        ps.hgrid(ax)
    axes[0].set_ylim(min(lows) * 0.88, max(highs) * 1.12)
    axes[0].set_yticks([0.5, 1, 2, 4])
    axes[0].set_yticklabels([r"0.5$\times$", r"1$\times$", r"2$\times$", r"4$\times$"])
    axes[0].set_ylabel("Cost relative to renting")
    axes[0].text(36, 1.06, "renting", fontsize=6.5, color=ps.INK, va="bottom", ha="right")
    fig.supxlabel("Times the task comes back", fontsize=7.5, y=-0.06)
    handles = [Line2D([], [], color=ps.FORM[f][0], marker=ps.FORM[f][1], ms=3.4, lw=0.9, label=ps.FORM[f][2])
               for f in ("function", "note")]
    handles.append(Line2D([], [], color=ps.INK_SOFT, marker="o", ms=3.2, mfc="white", lw=0.8, ls=(0, (2.2, 1.6)),
                          label="at the cached-input price (Qwen, Sol)"))
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 1.13), ncol=3)
    fig.savefig(OUT / "cost.pdf")
    plt.close(fig)


def main() -> int:
    data = json.loads((HERE / "data.json").read_text(encoding="utf-8"))
    OUT.mkdir(exist_ok=True)
    ps.use()
    fig_strength(data)
    fig_ablation(data)
    fig_teachers(data)
    fig_cost(data)
    print("wrote", ", ".join(sorted(p.name for p in OUT.glob("*.pdf"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
