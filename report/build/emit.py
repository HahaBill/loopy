"""Turn report/build/data.json into report/numbers.tex and report/tables/*.tex.

Called by compute.py after every recount has matched the result files. It formats; it never computes a result.
Every macro is a plain LaTeX command, so a sentence like "the function fixed \\WeakFn{} of \\WeakN{}" always shows the
number on record. Change a number here only by changing the rows it is counted from.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

MINUS = "\\ensuremath{-}"


def half_up(x: float, digits: int = 0) -> Decimal:
    return Decimal(str(x)).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)


def pct(x: float, digits: int = 0) -> str:
    value = half_up(100 * x, digits)
    return (MINUS if value < 0 else "") + f"{abs(value)}\\%"


def dec(x: float, digits: int = 2) -> str:
    value = half_up(x, digits)
    return (MINUS if value < 0 else "") + f"{abs(value)}"


def points(x: float) -> str:
    """A difference of two shares, in percentage points, without a percent sign."""
    value = half_up(100 * x, 0)
    return (MINUS if value < 0 else "") + f"{abs(value)}"


def points_interval(low: float, high: float) -> str:
    return f"[{points(low)}, {points(high)}]"


def fewer(block: dict) -> tuple[str, str]:
    """A difference block {point, low, high} of (other minus reference), restated as how many points FEWER the other
    has: the sign is flipped and the interval's ends are swapped."""
    return points(-block["point"]), points_interval(-block["high"], -block["low"])


def usd(x: float, digits: int = 2) -> str:
    return f"\\${half_up(x, digits)}"


def count(n: int) -> str:
    return f"{n:,}".replace(",", "{,}")


def interval(low: float, high: float, as_pct: bool = False, digits: int = 2, pct_digits: int = 0) -> str:
    f = (lambda v: pct(v, pct_digits)) if as_pct else (lambda v: dec(v, digits))
    return f"[{f(low)}, {f(high)}]"


def p_value(p: float) -> str:
    if p >= 0.01:
        return f"{p:.2f}"
    if p >= 0.001:
        return f"{p:.3f}"
    mantissa, exponent = f"{p:.1e}".split("e")
    return f"\\ensuremath{{{mantissa}\\times 10^{{{int(exponent)}}}}}"


class Macros:
    def __init__(self) -> None:
        self.lines: list[str] = []
        self.names: set[str] = set()

    def add(self, name: str, value: str, comment: str = "") -> None:
        if not name.isalpha():
            raise ValueError(f"macro names must be letters only: {name}")
        if name in self.names:
            raise ValueError(f"macro defined twice: {name}")
        self.names.add(name)
        self.lines.append(f"\\newcommand{{\\{name}}}{{{value}}}" + (f"  % {comment}" if comment else ""))

    def section(self, title: str) -> None:
        self.lines.append(f"\n% ---- {title}")


def rate_macros(m: Macros, prefix: str, block: dict, comment: str) -> None:
    """For one pooled rate block {n, k, rate, low, high}: count, share and interval."""
    m.add(prefix, count(block["k"]), comment)
    m.add(prefix + "Pct", pct(block["rate"]))
    m.add(prefix + "CI", interval(block["low"], block["high"], as_pct=True))


def numbers(d: dict) -> str:
    m = Macros()
    T, L = d["totals"], d["ledger"]["by_provider"]

    m.section("scale and spend")
    pilots = T["smoke"]["runs"] + T["pilot 1"]["runs"] + T["pilot 2"]["runs"]
    m.add("nRunsAll", count(sum(v["runs"] for v in T.values())), "scored AppWorld runs, pilots included")
    m.add("nRunsPilots", count(pilots))
    m.add("nRunsStageOne", count(T["stage 1"]["runs"]))
    m.add("nRunsPartA", count(T["part A"]["runs"]))
    m.add("nRunsPartB", count(T["part B"]["runs"]))
    m.add("nRunsStageThree", count(T["stage 3"]["runs"]))
    m.add("nRunsStageThreeB", count(T["stage 3b"]["runs"]))
    m.add("nRunsStageThreeC", count(T["stage 3c"]["runs"]))
    m.add("nRunsMain", count(sum(T[k]["runs"] for k in ("stage 1", "part A", "part B", "stage 3", "stage 3b",
                                                         "stage 3c"))))
    m.add("nBuildsAll", count(sum(v["builds"] for v in T.values())), "teacher build rows (notes and functions)")
    m.add("SpendAll", usd(sum(L.values())), "the spend ledger of record, list prices")
    m.add("SpendNebius", usd(L.get("nebius.com", 0)))
    m.add("SpendOpenAI", usd(L.get("openai.com", 0)))

    m.section("teachers alone, 69 tasks of the 23 scenarios")
    g, s = d["teachers"]["glm"], d["teachers"]["sol"]
    m.add("GlmAlone", count(g["passed"]))
    m.add("SolAlone", count(s["passed"]))
    m.add("TasksA", count(g["tasks"]))
    m.add("GlmAloneCost", usd(g["mean_cost_list"], 3))
    m.add("SolAloneCost", usd(s["mean_cost_list"], 3))
    m.add("SolAloneBilled", usd(s["mean_cost_billed"], 3), "at OpenAI's cached-input price")
    m.add("SolCachedShare", pct(s["cached_share"]))
    m.add("SolOverGlmList", dec(s["mean_cost_list"] / g["mean_cost_list"], 1))
    for key, nm in (("deepseek", "Ds"), ("qwen", "Qw")):
        m.add(f"{nm}OverGlmList", dec(d["teachers"][key]["mean_cost_list"] / g["mean_cost_list"], 1))
    m.add("SolOverGlmBilled", dec(s["mean_cost_billed"] / g["mean_cost_list"], 1))
    m.add("GlmAloneSteps", dec(g["median_steps"], 0))
    m.add("SolAloneSteps", dec(s["median_steps"], 0))
    for key, nm in (("deepseek", "Ds"), ("qwen", "Qw")):
        t = d["teachers"][key]
        m.add(f"{nm}Alone", count(t["passed"]))
        m.add(f"{nm}AloneCost", usd(t["mean_cost_list"], 3))
        m.add(f"{nm}AloneVone", count(t["v1_passed"]))
    m.add("QwAloneBilled", usd(d["teachers"]["qwen"]["mean_cost_billed"], 3), "at Nebius's cached-input price")
    m.add("DsAloneStudent", count(d["strength"]["deepseek-v4.1-flash"]["all_passed"]),
          "the same 69 tasks in stage 1, when DeepSeek ran as a student at the same settings")
    m.add("QwAloneStudent", count(d["strength"]["qwen3.8-27b"]["all_passed"]))
    m.add("QwCachedShare", pct(d["teachers"]["qwen"]["cached_share"]))
    costs = [d["teachers"][k]["mean_cost_list"] for k in ("glm", "deepseek", "qwen", "sol")]
    m.add("TeacherCostMin", usd(min(costs), 3))
    m.add("TeacherCostMax", usd(max(costs), 3))
    alone = [d["teachers"][k]["passed"] for k in ("glm", "deepseek", "qwen", "sol")]
    m.add("TeacherAloneMin", count(min(alone)))
    m.add("TeacherAloneMax", count(max(alone)))

    m.section("strength: passed alone, version 1 of the 23 scenarios")
    names = {"gpt-oss-120b": "GptOss", "gemma-3-27b": "Gemma", "minimax-m3.1-flash": "Minimax",
             "nemotron-3-super-120b": "Nemotron", "qwen3-235b-instruct": "QwenBig", "deepseek-v4.1-flash": "Deepseek",
             "qwen3.8-27b": "QwenSmall"}
    for key, nm in names.items():
        st = d["strength"][key]
        m.add(f"Alone{nm}", count(st["v1_passed"]))
        m.add(f"AlonePct{nm}", pct(st["v1_passed"] / st["v1_tasks"]))

    m.section("stage 1: 30 scenarios, note-eligible units")
    s1, rec = d["stage1"], d["stage1"]["record"]
    m.add("SoneLowN", count(s1["lower"]["note"]["n"]))
    rate_macros(m, "SoneLowNote", s1["lower"]["note"], "checked note, weak tier")
    rate_macros(m, "SoneLowFn", s1["lower"]["function"], "function, weak tier")
    rate_macros(m, "SoneLowCtrl", s1["lower"]["control"], "generic note, weak tier")
    m.add("SoneUpN", count(s1["upper"]["note"]["n"]))
    m.add("SoneUpNote", count(s1["upper"]["note"]["k"]))
    m.add("SoneUpFn", count(s1["upper"]["function"]["k"]))
    m.add("SoneD", dec(rec["D"]))
    m.add("SoneDCI", interval(rec["D_interval_95"]["low"], rec["D_interval_95"]["high"]))
    m.add("SoneDnet", dec(rec["D_net"]))
    m.add("SoneDnetCI", interval(rec["D_net_interval_95"]["low"], rec["D_net_interval_95"]["high"]))
    m.add("SoneLabel", "\\textsc{inconclusive}" if rec["label"] == "INCONCLUSIVE" else rec["label"])
    fb = d["builds"]["stage1_function"]
    m.add("FnBuilt", count(fb["built"]))
    m.add("FnAttempted", count(fb["attempted"]))
    m.add("FnSkipped", count(fb["final_status"].get("skipped_cloud_failed", 0)))
    m.add("FnFailedBuild", count(fb["attempted"] - fb["built"]))
    m.add("FnBuildCost", usd(fb["cost_usd_all_rows_including_failed"]))
    weak = ("gpt-oss-120b", "gemma-3-27b", "minimax-m3.1-flash")
    nb = d["builds"]["stage1_note"]
    m.add("NoteWeakAttempted", count(sum(nb[k]["attempted"] for k in weak)))
    m.add("NoteWeakBuilt", count(sum(nb[k]["built"] for k in weak)))
    m.add("NoteGptOssAttempted", count(nb["gpt-oss-120b"]["attempted"]))
    m.add("NoteGptOssBuilt", count(nb["gpt-oss-120b"]["built"]))
    pa = d["builds"]["partA_note"]
    m.add("NoteMidAttempted", count(sum(v["attempted"] for v in pa.values())))
    m.add("NoteMidBuilt", count(sum(v["status"].get("built", 0) for v in pa.values())))

    m.section("part A: 23 scenarios, GLM-5.3-Flash as the teacher")
    A = d["partA"]
    for tier, nm in (("weak", "Weak"), ("middle", "Mid")):
        m.add(f"{nm}N", count(A[tier]["note"]["n"]))
        rate_macros(m, f"{nm}Note", A[tier]["note"], f"checked note, {tier}")
        rate_macros(m, f"{nm}Fn", A[tier]["function"], f"function, {tier}")
        rate_macros(m, f"{nm}Ctrl", A[tier]["control"], f"generic note, {tier}")
    for tier, nm in (("weak", "Weak"), ("middle", "Mid")):
        lead = A[tier]["function"]["rate"] - A[tier]["note"]["rate"]
        m.add(f"Gap{nm}", dec(100 * lead, 0), "function minus note, percentage points")
    m.add("WeakNoNote", count(A["weak"]["note"]["n"] - d["partB"]["primary"]["note"]["n"]),
          "weak units whose scenario has no built note")
    m.add("SoneLowFnPctOne", pct(s1["lower"]["function"]["rate"], 1))
    pt, iv = A["record"]["point"], A["record"]["intervals"]
    m.add("DA", dec(pt["D_A"]))
    m.add("DACI", interval(iv["D_A"]["low"], iv["D_A"]["high"]))
    m.add("DAnet", dec(pt["D_A_net"]))
    m.add("DAnetCI", interval(iv["D_A_net"]["low"], iv["D_A_net"]["high"]))
    m.add("GapDiff", dec(pt["gap_F_minus_N_diff"]))
    m.add("GapDiffCI", interval(iv["gap_F_minus_N_diff"]["low"], iv["gap_F_minus_N_diff"]["high"]))
    m.add("Fdiff", dec(pt["F_diff"]))
    m.add("FdiffCI", interval(iv["F_diff"]["low"], iv["F_diff"]["high"]))
    m.add("PartALabel", "\\textsc{catches up}")
    mm = A["per_student"]["minimax-m3.1-flash"]["function"]
    m.add("MinimaxFn", count(mm["k"]), "MiniMax's failed tasks fixed by GLM's functions")
    m.add("MinimaxN", count(mm["n"]))
    harm = A["record"]["harm"]
    m.add("MidPassedAlone", count(sum(h["test_tasks_passed_alone"] for h in harm.values())))
    m.add("MidBrokenFn", count(sum(h["broken_by_function"] for h in harm.values())))
    m.add("MidBrokenNote", count(sum(h["broken_by_note"] for h in harm.values())))
    m.add("MidWithNote", count(sum(h["with_a_built_note"] for h in harm.values())))
    be = A["record"]["break_even"]
    m.add("MidFnBreakEven", dec(be["function"]["median_uses_to_break_even"], 1))
    m.add("MidNoteNever", count(be["note"]["n_never_pays_back"]))
    m.add("MidNoteRows", count(be["note"]["n_student_scenarios"]))
    m.add("MidFnNever", count(be["function"]["n_never_pays_back"]))
    m.add("MidFnRows", count(be["function"]["n_student_scenarios"]))
    sc = A["screen"]
    cand = sc.get("candidates") or sc.get("per_candidate") or {}
    m.add("ScreenTasks", "12")

    m.section("part B: the function as text, three weak students")
    B = d["partB"]
    m.add("PbN", count(B["primary"]["note"]["n"]))
    rate_macros(m, "PbNote", B["primary"]["note"], "checked note")
    rate_macros(m, "PbText", B["primary"]["text"], "the function's code as text")
    rate_macros(m, "PbFn", B["primary"]["function"], "the loaded function")
    m.add("PbR", dec(B["record"]["R"]))
    m.add("PbRCI", interval(B["record"]["R_interval"]["low"], B["record"]["R_interval"]["high"]))
    m.add("PbAllN", count(B["all"]["function"]["n"]))
    rate_macros(m, "PbAllFn", B["all"]["function"], "loaded function, all units")
    rate_macros(m, "PbAllText", B["all"]["text"], "text, all units")
    m.add("PbFmT", dec(B["record"]["F_minus_T_all"]))
    m.add("PbFmTCI", interval(B["record"]["F_minus_T_all_interval"]["low"],
                              B["record"]["F_minus_T_all_interval"]["high"]))
    for lvl, nm in (("1", "One"), ("2", "Two"), ("3", "Three")):
        row = B["by_level"][lvl]
        m.add(f"PbLevel{nm}N", count(row["n"]))
        m.add(f"PbLevel{nm}Fn", count(row["function"]))
        m.add(f"PbLevel{nm}Text", count(row["text"]))
        m.add(f"PbLevel{nm}FnPct", pct(row["function"] / row["n"]))
        m.add(f"PbLevel{nm}TextPct", pct(row["text"] / row["n"]))
    use = B["record"]["usage"]
    m.add("PbPasted", count(sum(v["pasted_the_function"] for v in use.values())))
    m.add("PbRuns", count(sum(v["runs"] for v in use.values())))

    m.section("stage 3: GPT-6.2 Sol against GLM-5.3-Flash, the same 122 units")
    S3 = d["stage3"]
    m.add("TN", count(S3["glm_pooled"]["note"]["n"]))
    for teacher, nm in (("glm", "Glm"), ("sol", "Sol")):
        for form, fm in (("note", "Note"), ("function", "Fn"), ("control", "Ctrl")):
            rate_macros(m, f"{nm}{fm}T", S3[f"{teacher}_pooled"][form], f"{teacher} {form}")
    for form, fm in (("note", "Note"), ("function", "Fn"), ("control", "Ctrl")):
        p = S3["paired"][form]
        m.add(f"{fm}Both", count(p["both"]))
        m.add(f"{fm}OnlyGlm", count(p["only_glm"]))
        m.add(f"{fm}OnlySol", count(p["only_sol"]))
        m.add(f"{fm}Neither", count(p["neither"]))
        m.add(f"{fm}Flips", count(p["only_glm"] + p["only_sol"]))
        dif = p["sol_minus_glm"]
        m.add(f"{fm}Diff", points(dif["point"]), "Sol minus GLM, percentage points")
        m.add(f"{fm}DiffCI", points_interval(dif["low"], dif["high"]))
        m.add(f"{fm}McNemar", p_value(p["mcnemar_p"]))
    h = S3["harm"]
    m.add("TPassedAlone", count(h["glm"]["passed_alone"]))
    m.add("GlmBrokeFn", count(h["glm"]["broken_by_function"]))
    m.add("SolBrokeFn", count(h["sol"]["broken_by_function"]))
    nb3 = S3["notes_built"]
    m.add("SolNotesBuilt", count(sum(v.get("built", 0) for v in nb3.values())))
    m.add("SolNotesAttempted", count(sum(v.get("built", 0) + v.get("failed_validation", 0) for v in nb3.values())))
    acc = S3["accuracy"]
    m.add("SolDA", dec(acc["point"]["D_A"]))
    m.add("SolDACI", interval(acc["bootstrap"]["intervals_95"]["D_A"]["low"],
                              acc["bootstrap"]["intervals_95"]["D_A"]["high"]))
    m.add("SolDAnet", dec(acc["point"]["D_A_net"]))
    m.add("SolDAnetCI", interval(acc["bootstrap"]["intervals_95"]["D_A_net"]["low"],
                                 acc["bootstrap"]["intervals_95"]["D_A_net"]["high"]))
    m.add("SolMidNote", count(round(acc["middle_pooled"]["note"] * acc["middle_pooled"]["n"])))
    m.add("SolMidN", count(acc["middle_pooled"]["n"]))
    m.add("SolWeakNote", count(round(acc["weak_pooled"]["note"] * acc["weak_pooled"]["n"])))

    m.section("errors in the function runs (four students, 46 test tasks each)")
    e = d["errors"]
    for teacher, nm in (("glm", "Glm"), ("sol", "Sol")):
        x = e[teacher]
        m.add(f"{nm}FnRuns", count(x["runs"]))
        m.add(f"{nm}FnPassed", count(x["passed"]))
        m.add(f"{nm}FnErr", count(x["with_error"]))
        m.add(f"{nm}FnInside", count(x["first_error_inside"]))
        m.add(f"{nm}FnOutside", count(x["first_error_outside"]))
    m.add("GlmFnSteps", dec(e["glm"]["median_steps"], 1).rstrip("0").rstrip("."))
    m.add("SolFnSteps", dec(e["sol"]["median_steps"], 1).rstrip("0").rstrip("."))
    m.add("GlmFnMaxSteps", count(e["glm"]["max_steps_stops"]))
    m.add("SolFnMaxSteps", count(e["sol"]["max_steps_stops"]))
    m.add("GlmStepOne", count(e["glm"]["called_on_step_one"]))
    m.add("GlmStepOnePassed", count(e["glm"]["called_on_step_one_passed"]))
    m.add("GlmNeverCalled", count(e["glm"]["never_called"]))

    m.section("dollars, seconds and steps per run: four students, test tasks of the 23 scenarios")
    pr = d["per_run"]
    for arm, nm in (("small_alone", "Alone"), ("coach_checked", "Note"), ("compile", "Fn"), ("generic_note", "Ctrl")):
        m.add(f"RunCostGlm{nm}", usd(pr["glm"][arm]["mean_cost"], 3))
        m.add(f"RunSecGlm{nm}", dec(pr["glm"][arm]["mean_seconds"], 0))
        if arm in pr["sol"]:
            m.add(f"RunCostSol{nm}", usd(pr["sol"][arm]["mean_cost"], 3))
            m.add(f"RunSecSol{nm}", dec(pr["sol"][arm]["mean_seconds"], 0))
    for key, nm in (("deepseek", "Ds"), ("qwen", "Qw")):
        m.add(f"RunCost{nm}Fn", usd(pr[key]["compile"]["mean_cost"], 3))
        m.add(f"RunCost{nm}Note", usd(pr[key]["coach_checked"]["mean_cost"], 3))
    m.add("RunSecTeacherGlm", dec(pr["teacher_glm"]["mean_seconds"], 0))
    m.add("RunSecTeacherSol", dec(pr["teacher_sol"]["mean_seconds"], 0))
    m.add("RunCostTeacherGlm", usd(pr["teacher_glm"]["mean_cost"], 3))
    m.add("RunCostTeacherSol", usd(pr["teacher_sol"]["mean_cost"], 3))

    m.section("cost relative to renting with 95% intervals (scenario bootstrap; after the data)")
    for name, nm in (("glm_list", "GlmList"), ("sol_list", "SolList"), ("sol_billed", "SolBilled"),
                     ("deepseek_list", "DsList"), ("qwen_list", "QwList"), ("qwen_billed", "QwBilled")):
        cc = d["cost_curves"][name]
        for form, fm in (("function", "Fn"), ("note", "Note")):
            for uses, un in (("1", "One"), ("10", "Ten"), ("30", "Thirty")):
                x = cc[form][uses]
                m.add(f"Rel{nm}{fm}{un}CI", interval(x["low"], x["high"]))

    m.section("the students' own forecast of failure (after the data)")
    fc = d["forecast"]
    m.add("ForecastAUROC", dec(fc["within_student_auroc"]))
    m.add("ForecastCI", interval(fc["interval"]["low"], fc["interval"]["high"]))
    m.add("ForecastRuns", count(fc["runs"]))
    per = fc["per_student"]
    m.add("ForecastAUROCMin", dec(min(v["auroc"] for v in per.values())))
    m.add("ForecastAUROCMax", dec(max(v["auroc"] for v in per.values())))
    m.add("ForecastGptOss", pct(per["gpt-oss-120b"]["mean_forecast"]))
    m.add("FailGptOss", pct(per["gpt-oss-120b"]["fail_rate"]))
    m.add("ForecastGemma", pct(per["gemma-3-27b"]["mean_forecast"]))
    m.add("FailGemma", pct(per["gemma-3-27b"]["fail_rate"]))

    m.section("teacher comparison with scenarios as the unit (after the data)")
    for form, fm in (("note", "Note"), ("function", "Fn"), ("control", "Ctrl")):
        sc = d["stage3"]["paired"][form]["scenarios"]
        m.add(f"{fm}ScenGlm", count(sc["glm_more"]))
        m.add(f"{fm}ScenSol", count(sc["sol_more"]))
        m.add(f"{fm}ScenTied", count(sc["tied"]))
        m.add(f"{fm}SignP", p_value(sc["sign_p"]))

    m.section("all four teachers on the same 122 units (stages 3, 3b, 3c; pairwise comparisons after the data)")
    F = d["four_teachers"]
    pref = {"glm": "Glm", "deepseek": "Ds", "qwen": "Qw", "sol": "Sol"}
    for key in ("deepseek", "qwen"):
        t, nm = F["teachers"][key], pref[key]
        for form, fm in (("note", "Note"), ("function", "Fn"), ("control", "Ctrl")):
            rate_macros(m, f"{nm}{fm}T", t["common"][form], f"{key} {form}, of the 122 units")
        m.add(f"{nm}Taught", count(t["units_taught"]), "units in scenarios whose version 1 the teacher passed")
        m.add(f"{nm}Untaught", count(F["units"] - t["units_taught"]))
        m.add(f"{nm}FnOwnPct", pct(t["own"]["function"]["rate"]), "on the units it could teach")
        m.add(f"{nm}NoteOwnPct", pct(t["own"]["note"]["rate"]))
        m.add(f"{nm}FnBuilt", count(t["functions_built"]))
        notes = t["notes"]
        m.add(f"{nm}NotesBuilt", count(sum(v.get("built", 0) for v in notes.values())))
        m.add(f"{nm}NotesAttempted", count(sum(v.get("built", 0) + v.get("failed_validation", 0) + v.get("cut_off", 0)
                                               for v in notes.values())))
        acc = t["accuracy"]
        iv = acc["bootstrap"]["intervals_95"]
        m.add(f"{nm}DA", dec(acc["point"]["D_A"]))
        m.add(f"{nm}DACI", interval(iv["D_A"]["low"], iv["D_A"]["high"]))
        m.add(f"{nm}DAnet", dec(acc["point"]["D_A_net"]))
        m.add(f"{nm}DAnetCI", interval(iv["D_A_net"]["low"], iv["D_A_net"]["high"]))
        m.add(f"{nm}BrokeFn", count(t["harm"]["broken_by_function"]))
        m.add(f"{nm}WithFn", count(t["harm"]["with_a_function"]))
    m.add("SolWithFn", count(F["teachers"]["sol"]["harm"]["with_a_function"]))

    # coverage against use (after the data): scenarios with no function, and the units where both teachers had one
    m.add("SharedUnits", count(F["shared_units"]), "units in the scenarios where all four teachers built a function")
    for key in F["order"]:
        t, nm = F["teachers"][key], pref[key]
        m.add(f"{nm}SharedFix", count(t["function_shared"]["k"]), f"{key}: shared-scenario units its functions fixed")
        m.add(f"{nm}SharedFixPct", pct(t["function_shared"]["rate"]))
    for key in ("deepseek", "qwen", "sol"):
        t, nm = F["teachers"][key], pref[key]
        value, iv = fewer(t["minus_glm_shared"])
        m.add(f"FnFewerShared{nm}", value, f"points fewer than GLM on the shared units, {key}")
        m.add(f"FnFewerShared{nm}CI", iv)
        value, iv = fewer(F["pairs"][f"glm_{key}"]["function"]["second_minus_first"])
        m.add(f"FnFewer{nm}", value, f"points fewer than GLM on all 122 units, {key}")
        m.add(f"FnFewer{nm}CI", iv)
        value, iv = fewer(F["pairs"][f"glm_{key}"]["note"]["second_minus_first"])
        m.add(f"NoteFewer{nm}", value, f"notes: points fewer than GLM on all 122 units, {key}")
        m.add(f"NoteFewer{nm}CI", iv)
        sc = F["pairs"][f"glm_{key}"]["function"]["scenarios"]
        m.add(f"FnScenGlmMore{nm}", count(sc["first_more"]))
        m.add(f"FnScenOtherMore{nm}", count(sc["second_more"]))
        m.add(f"FnSign{nm}", p_value(sc["sign_p"]))
        acc = t["accuracy"]
        m.add(f"{nm}FnMidDiff", dec(acc["point"]["F_diff"]), "function fix rate, middle student minus weak students")
        m.add(f"{nm}FnMidDiffCI", interval(acc["bootstrap"]["intervals_95"]["F_diff"]["low"],
                                           acc["bootstrap"]["intervals_95"]["F_diff"]["high"]))
    for key in ("deepseek", "qwen"):
        t, nm = F["teachers"][key], pref[key]
        m.add(f"{nm}NoFn", count(t["units_without_function"]), "units in scenarios where it built no function")
        m.add(f"{nm}NoFnScen", count(23 - t["functions_built"]))
        m.add(f"{nm}NoFnGlmFixed", count(t["glm_fixed_where_no_function"]), "of those units, fixed by GLM's function")
        m.add(f"{nm}WithFnUnits", count(t["units_with_function"]))
        m.add(f"{nm}WhereBuilt", count(t["function_where_built"]["k"]))
        m.add(f"{nm}WhereBuiltGlm", count(t["glm_function_where_built"]["k"]))
        value, iv = fewer(t["minus_glm_where_built"])
        m.add(f"FnFewerBuilt{nm}", value, f"points fewer than GLM where {key} had a function")
        m.add(f"FnFewerBuilt{nm}CI", iv)
    nem = "nemotron-3-super-120b"
    for key in F["order"]:
        per = F["teachers"][key]["per_student"][nem]
        m.add(f"Nem{pref[key]}Fn", count(per["function"]["k"]))
        m.add(f"Nem{pref[key]}Note", count(per["note"]["k"]))
    m.add("NemUnits", count(F["teachers"]["glm"]["per_student"][nem]["function"]["n"]))
    allt = F["all_test_tasks"]
    m.add("AllTestTasks", count(allt["tasks"]), "the four students' test tasks (versions 2 and 3 of 23 scenarios)")
    m.add("AllTestAlone", count(allt["passed_alone"]))
    m.add("AllTestGlmFn", count(allt["passed_with_glm_function"]))
    m.add("AllTestAlonePct", pct(allt["passed_alone"] / allt["tasks"]))
    m.add("AllTestGlmFnPct", pct(allt["passed_with_glm_function"] / allt["tasks"]))
    g_alone = d["teachers"]["glm"]
    m.add("GlmAloneTest", count(g_alone["passed"] - g_alone["v1_passed"]), "GLM alone on the 46 test tasks")
    m.add("GlmAloneTestPct", pct((g_alone["passed"] - g_alone["v1_passed"]) / 46))
    nb23 = d["note_builds_23"]
    m.add("NoteWeakBuiltA", count(sum(v["built"] for v in nb23.values())), "weak students' note builds, 23 scenarios")
    m.add("NoteWeakAttemptedA", count(sum(v["attempted"] for v in nb23.values())))
    m.add("NoteGptOssBuiltA", count(nb23["gpt-oss-120b"]["built"]))
    m.add("NoteGptOssAttemptedA", count(nb23["gpt-oss-120b"]["attempted"]))
    for a, b, nm in (("glm", "deepseek", "GlmDs"), ("glm", "qwen", "GlmQw"), ("deepseek", "sol", "DsSol"),
                     ("qwen", "sol", "QwSol"), ("deepseek", "qwen", "DsQw")):
        for form, fm in (("function", "Fn"), ("note", "Note")):
            x = F["pairs"][f"{a}_{b}"][form]
            dif = x["second_minus_first"]
            m.add(f"{fm}Diff{nm}", points(dif["point"]), f"{b} minus {a}, {form}, percentage points")
            m.add(f"{fm}Diff{nm}CI", points_interval(dif["low"], dif["high"]))
            m.add(f"{fm}Only{nm}First", count(x["only_first"]))
            m.add(f"{fm}Only{nm}Second", count(x["only_second"]))
            m.add(f"{fm}McNemar{nm}", p_value(x["mcnemar_p"]))
    rates = {form: [F["teachers"][k]["common"][form]["rate"] for k in F["order"]] for form in ("function", "note")}
    rates["control"] = [F["teachers"][k]["control_where_ran"]["rate"] for k in F["order"]]
    for form, fm in (("function", "Fn"), ("note", "Note"), ("control", "Ctrl")):
        m.add(f"{fm}MinPct", pct(min(rates[form])), f"lowest {form} fix rate among the four teachers")
        m.add(f"{fm}MaxPct", pct(max(rates[form])))
    other_fn = [F["teachers"][k]["common"]["function"]["k"] for k in ("deepseek", "qwen", "sol")]
    m.add("FnOtherMin", count(min(other_fn)))
    m.add("FnOtherMax", count(max(other_fn)))
    flips = [v["flipped"] for v in F["generic_note_reruns"].values()]
    m.add("CtrlFlipsMin", count(min(flips)), "units whose outcome changed between two runs of the same generic note")
    m.add("CtrlFlipsMax", count(max(flips)))
    m.add("SharedScen", count(F["shared_function_scenarios"]), "scenarios where all four teachers built a function")
    for key in F["order"]:
        x, nm = F["teachers"][key]["function_runs_shared"], pref[key]
        m.add(f"{nm}SharedPassed", count(x["passed"]))
        m.add(f"{nm}SharedErr", count(x["with_error"]))
        m.add(f"{nm}SharedQuick", count(x["within_three_steps"]))
        m.add(f"{nm}SharedSteps", dec(x["median_steps"], 1).rstrip("0").rstrip("."))
    m.add("SharedRuns", count(F["teachers"]["glm"]["function_runs_shared"]["runs"]))

    m.section("more splits")
    lv = d["mid_by_level"]["3"]
    m.add("MidLevelThreeN", count(lv["n"]))
    m.add("MidLevelThreeFn", count(lv["function"]))
    m.add("MidLevelThreeNote", count(lv["note"]))
    pdiff = d["partB"]["primary_differences"]
    m.add("PbTmN", dec(pdiff["text_minus_note"]["point"]))
    m.add("PbTmNCI", interval(pdiff["text_minus_note"]["low"], pdiff["text_minus_note"]["high"]))
    m.add("PbFmTPrimary", dec(pdiff["function_minus_text"]["point"]))
    m.add("PbFmTPrimaryCI", interval(pdiff["function_minus_text"]["low"], pdiff["function_minus_text"]["high"]))
    wh = d["weak_harm"]
    m.add("WeakPassedAlone", count(sum(v["test_tasks_passed_alone"] for v in wh.values())))
    m.add("WeakBrokenFn", count(sum(v["broken_by_function"] for v in wh.values())))
    m.add("WeakWithNote", count(sum(v["with_a_built_note"] for v in wh.values())))
    m.add("WeakBrokenNote", count(sum(v["broken_by_note"] for v in wh.values())))
    mid_cost = d["cost"]["sol_list"].get("middle")
    if mid_cost:
        m.add("SavedSolListNoteMid", pct(mid_cost["share_saved"]["note"]["10"]))
        m.add("PairsSolListMid", count(mid_cost["pairs"]))
        m.add("CheaperSolListMid", pct(mid_cost["note_cheaper_share"]))
    m.add("SolNotesFailed", count(sum(v.get("failed_validation", 0) for v in d["stage3"]["notes_built"].values())))

    m.section("the cost question: share of student-scenarios where the note is cheaper over 10 uses")
    for name, nm in (("glm_list", "GlmList"), ("sol_list", "SolList"), ("sol_billed", "SolBilled"),
                     ("deepseek_list", "DsList"), ("qwen_list", "QwList"), ("qwen_billed", "QwBilled")):
        c = d["cost"][name]["all_four"]
        m.add(f"Cheaper{nm}", pct(c["note_cheaper_share"], 1))
        m.add(f"Cheaper{nm}CI", interval(c["interval"]["low"], c["interval"]["high"], as_pct=True, pct_digits=1))
        rel = {uses: 1 - c["share_saved"]["function"][uses] for uses in ("1", "3", "10", "30")}
        rel_note = {uses: 1 - c["share_saved"]["note"][uses] for uses in ("1", "3", "10", "30")}
        for uses, un in (("1", "One"), ("10", "Ten"), ("30", "Thirty")):
            m.add(f"Rel{nm}Fn{un}", dec(rel[uses], 2), "function cost over renting cost")
            m.add(f"Rel{nm}Note{un}", dec(rel_note[uses], 2), "note cost over renting cost")
        m.add(f"Pairs{nm}", count(c["pairs"]))
        m.add(f"Saved{nm}Fn", pct(c["share_saved"]["function"]["10"]))
        m.add(f"Saved{nm}Note", pct(c["share_saved"]["note"]["10"]))
        m.add(f"Saved{nm}FnOne", pct(c["share_saved"]["function"]["1"]))
        m.add(f"Saved{nm}FnThirty", pct(c["share_saved"]["function"]["30"]))
        br = c["beats_renting"]
        m.add(f"PayBack{nm}Fn", count(br["function"]["pay_back"]))
        m.add(f"PayBack{nm}Note", count(br["note"]["pay_back"]))
        for form, fm in (("function", "Fn"), ("note", "Note")):
            median = br[form]["median_uses_to_break_even"]
            m.add(f"BreakEven{nm}{fm}", dec(median, 1) if median is not None else "never")
    shares = [d["cost"][f"{k}_list"]["all_four"]["note_cheaper_share"] for k in ("glm", "deepseek", "qwen", "sol")]
    m.add("CheaperMin", pct(min(shares)), "note cheaper than the function over 10 uses: lowest share among teachers")
    m.add("CheaperMax", pct(max(shares)))
    return "% Written by report/build/compute.py from the committed result rows. Do not edit by hand.\n" + \
        "\n".join(m.lines) + "\n"


# ------------------------------------------------------------------------------------------------- tables

def models_table(d: dict) -> str:
    rows_students = [("gpt-oss-120b", "1, 2B, 3, 3b, 3c"), ("gemma-3-27b", "1, 2B, 3, 3b, 3c"),
                     ("minimax-m3.1-flash", "1, 2B, 3, 3b, 3c"), ("nemotron-3-super-120b", "2A, 3, 3b, 3c"),
                     ("qwen3-235b-instruct", "2A"), ("deepseek-v4.1-flash", "1"), ("qwen3.8-27b", "1")]
    out = ["% Written by report/build/compute.py. Prices: the experiment configs; alone: the committed rows.",
           "\\begin{tabular}{@{}l l r r@{}}", "\\toprule",
           "Model & Stages & \\$/M tokens in, out & Alone \\\\", "\\midrule",
           "\\multicolumn{4}{@{}l}{\\emph{Students (Nebius); alone: version-1 tasks passed, of 23}} \\\\"]
    cites = {"gpt-oss-120b": "openai2025gpt", "gemma-3-27b": "team2025gemma", "qwen3-235b-instruct": "yang2025qwen"}
    for key, stages in rows_students:
        mo, st = d["models"][key], d["strength"][key]
        name = d["display"][key] + (f" \\cite{{{cites[key]}}}" if key in cites else "")
        out.append(f"{name} & {stages} & {mo['in']:.2f}, {mo['out']:.2f} & {st['v1_passed']} \\\\")
    out.append("\\midrule")
    out.append("\\multicolumn{4}{@{}l}{\\emph{Teachers; alone: tasks passed, of 69}} \\\\")
    teachers = (("glm", "glm-5.3-flash", "GLM-5.3-Flash (Nebius)", "1, 2A, 2B", ""),
                ("deepseek", "deepseek-v4.1-flash", "DeepSeek-V4.1-Flash (Nebius)", "3b", ""),
                ("qwen", "qwen3.8-27b", "Qwen3.8-27B (Nebius)", "3c", "$^{*}$"),
                ("sol", "gpt-6.2-sol", "GPT-6.2 Sol (OpenAI)", "3", "$^{*}$"))
    for key, model_key, name, stages, mark in teachers:
        mo, t = d["models"][model_key], d["teachers"][key]
        out.append(f"{name} & {stages} & {mo['in']:.2f}, {mo['out']:.2f}{mark} & {t['passed']} \\\\")
    out += ["\\bottomrule", "\\end{tabular}"]
    return "\n".join(out) + "\n"


def prereg_table(d: dict) -> str:
    """A full-width table: stage, question, measure, rule, estimate, label. Needs the array package."""
    s1r, A, B = d["stage1"]["record"], d["partA"]["record"], d["partB"]["record"]
    F, C = d["four_teachers"]["teachers"], d["cost"]
    iv = A["intervals"]
    est = lambda point, low, high: f"{dec(point)} {interval(low, high)}"
    function_low = pct(s1r["function_lower"], 1)
    names = (("deepseek", "DeepSeek"), ("qwen", "Qwen"), ("sol", "Sol"))

    def cost_cell(key: str) -> str:
        c = C[f"{key}_list"]["all_four"]
        return est(c["note_cheaper_share"], c["interval"]["low"], c["interval"]["high"])

    def gain_cell(key: str) -> str:
        acc = F[key]["accuracy"]
        b = acc["bootstrap"]["intervals_95"]["D_A"]
        return est(acc["point"]["D_A"], b["low"], b["high"])

    rows = [
        ("1", "Does a note's value rise with the student's strength?",
         "$D$: note fix rate of the strong students minus that of the weak students",
         "\\textsc{supported} if $D$'s interval is above 0 and the function fixes at least 70\\% of weak failures",
         est(s1r["D"], s1r["D_interval_95"]["low"], s1r["D_interval_95"]["high"]),
         f"\\textsc{{inconclusive}}: the function fixed {function_low}"),
        ("2A", "Does the note catch up for students of middle strength?",
         "$D_A$: note fix rate of the middle students minus that of the weak students; also net of the generic note",
         "\\textsc{catches up} if the interval is above 0; quotable if the net interval is too",
         est(A["point"]["D_A"], iv["D_A"]["low"], iv["D_A"]["high"]) + f"; net {dec(A['point']['D_A_net'])} "
         + interval(iv["D_A_net"]["low"], iv["D_A_net"]["high"]),
         "\\textsc{catches up}, quotable"),
        ("2B", "Is it the code that helps, or having it loaded?",
         "$R$: share of the function's lead over the note that remains when its code is given as text",
         "interval above 0.5, below 0.5, or neither",
         est(B["R"], B["R_interval"]["low"], B["R_interval"]["high"]), "\\textsc{mixed}"),
        ("3, 3b, 3c", "Which form is the better buy, with each teacher?",
         "Share of student-scenario pairs where the note's cost over 10 uses is below the function's, at list price",
         "interval below 0.5: \\textsc{function is the better buy} (of the two forms); above 0.5: the note",
         "GLM " + cost_cell("glm") + "\\newline " + "\\newline ".join(f"{nm} {cost_cell(k)}" for k, nm in names),
         "\\textsc{function is the better buy}, all four"),
        ("3, 3b, 3c", "Does stage 2A replicate with another teacher?",
         "$D_A$ with Nemotron as the only middle student",
         "as in stage 2A",
         "\\newline ".join(f"{nm} {gain_cell(k)}" for k, nm in names),
         "\\textsc{undecided}, all three"),
    ]
    rl = "\\raggedright\\arraybackslash"
    out = ["% Written by report/build/compute.py from the analysis files of record.",
           f"\\begin{{tabular}}{{@{{}}>{{{rl}}}p{{0.9cm}} >{{{rl}}}p{{3.0cm}} >{{{rl}}}p{{4.2cm}} >{{{rl}}}p{{3.2cm}} "
           f">{{{rl}}}p{{3.0cm}} >{{{rl}}}p{{2.0cm}}@{{}}}}",
           "\\toprule",
           "Stage & Question & Measure, fixed before the run & Decision rule & Estimate [95\\% CI] & Label \\\\",
           "\\midrule"]
    out += [" & ".join(row) + " \\\\[1pt]" for row in rows]
    out += ["\\bottomrule", "\\end{tabular}"]
    return "\n".join(out) + "\n"


def errors_table(d: dict) -> str:
    F = d["four_teachers"]
    shared = [F["teachers"][k]["function_runs_shared"] for k in F["order"]]
    g, so = d["errors"]["glm"], d["errors"]["sol"]
    fmt = lambda v: f"{v:g}" if isinstance(v, float) else str(v)
    n_scen, n_runs = F["shared_function_scenarios"], shared[0]["runs"]
    out = ["% Written by report/build/compute.py. The dagger marks the two counts taken from GPT-6.2 Sol's trajectories,",
           "% which are not public (report/build/trajectory_counts.json keeps the counts on record).",
           "\\begin{tabular}{@{}l r r r r@{}}", "\\toprule", " & GLM & DeepSeek & Qwen & Sol \\\\", "\\midrule",
           f"\\multicolumn{{5}}{{@{{}}l}}{{\\emph{{The {n_scen} scenarios where all four built a function "
           f"({n_runs} runs each)}}}} \\\\"]
    for label, field in (("Passed", "passed"), ("With an execution error", "with_error"),
                         ("Finished within three steps", "within_three_steps"), ("Median steps", "median_steps"),
                         ("Stopped at the 50-step limit", "max_steps_stops")):
        out.append(f"{label} & " + " & ".join(fmt(x[field]) for x in shared) + " \\\\")
    out += ["\\midrule",
            f"\\multicolumn{{5}}{{@{{}}l}}{{\\emph{{All 23 scenarios, GLM and Sol ({g['runs']} runs each)}}}} \\\\",
            f"With an execution error & {g['with_error']} & & & {so['with_error']} \\\\",
            f"\\quad first error inside the function & {g['first_error_inside']} & & & "
            f"{so['first_error_inside']}$^{{\\dagger}}$ \\\\",
            f"\\quad first error in the student's own code & {g['first_error_outside']} & & & "
            f"{so['first_error_outside']}$^{{\\dagger}}$ \\\\",
            f"Median steps & {fmt(g['median_steps'])} & & & {fmt(so['median_steps'])} \\\\"]
    out += ["\\bottomrule", "\\end{tabular}"]
    return "\n".join(out) + "\n"


def per_student_table(d: dict) -> str:
    four = ("gpt-oss-120b", "gemma-3-27b", "minimax-m3.1-flash", "nemotron-3-super-120b")
    short = {"gpt-oss-120b": "gpt-oss", "gemma-3-27b": "Gemma 3", "minimax-m3.1-flash": "MiniMax",
             "nemotron-3-super-120b": "Nemotron"}
    F = d["four_teachers"]
    order = F["order"]
    heads = {"glm": "GLM", "deepseek": "DS", "qwen": "Qw", "sol": "Sol"}
    out = ["% Written by report/build/compute.py from the committed rows of stages 1, 2A, 3, 3b and 3c.",
           "\\begin{tabular}{@{}l r rrrr rrrr@{}}", "\\toprule",
           " & & \\multicolumn{4}{c}{Function} & \\multicolumn{4}{c}{Checked note} \\\\",
           "\\cmidrule(lr){3-6}\\cmidrule(l){7-10}",
           "Student & Units & " + " & ".join(heads[k] for k in order) + " & " + " & ".join(heads[k] for k in order)
           + " \\\\", "\\midrule"]
    for key in four:
        cells = [str(F["teachers"][t]["per_student"][key][form]["k"]) for form in ("function", "note") for t in order]
        out.append(f"{short[key]} & {F['teachers']['glm']['per_student'][key]['function']['n']} & "
                   + " & ".join(cells) + " \\\\")
    out.append("\\midrule")
    cells = [str(F["teachers"][t]["common"][form]["k"]) for form in ("function", "note") for t in order]
    out.append(f"All four & {F['units']} & " + " & ".join(cells) + " \\\\")
    out += ["\\bottomrule", "\\end{tabular}"]
    return "\n".join(out) + "\n"


def glm_students_table(d: dict) -> str:
    order = ("gpt-oss-120b", "gemma-3-27b", "minimax-m3.1-flash", "nemotron-3-super-120b", "qwen3-235b-instruct",
             "deepseek-v4.1-flash", "qwen3.8-27b")
    A = d["partA"]["per_student"]
    out = ["% Written by report/build/compute.py from the committed rows (part A's unit rule, GLM-5.3-Flash).",
           "\\begin{tabular}{@{}l r r r r r@{}}", "\\toprule",
           "Student & Alone, v1 & Units & Note & Function & Generic \\\\", "\\midrule"]
    for key in order:
        st, x = d["strength"][key], A[key]
        out.append(f"{d['display'][key]} & {st['v1_passed']}/23 & {x['note']['n']} & {x['note']['k']} & "
                   f"{x['function']['k']} & {x['control']['k']} \\\\")
    out += ["\\bottomrule", "\\end{tabular}"]
    return "\n".join(out) + "\n"


def stages_table(d: dict) -> str:
    T = d["totals"]
    rows = [("Pilots (dev split)", ["smoke", "pilot 1", "pilot 2"]), ("Stage 1", ["stage 1"]), ("Stage 2A", ["part A"]),
            ("Stage 2B", ["part B"]), ("Stage 3 (Sol)", ["stage 3"]), ("Stage 3b (DeepSeek)", ["stage 3b"]),
            ("Stage 3c (Qwen)", ["stage 3c"])]
    out = ["% Written by report/build/compute.py from the run and build rows of each stage.",
           "\\begin{tabular}{@{}l r r r r@{}}", "\\toprule",
           "Stage & Runs & Run cost & Builds & Build cost \\\\", "\\midrule"]
    for name, keys in rows:
        runs = sum(T[k]["runs"] for k in keys)
        out.append(f"{name} & {count(runs)} & {usd(sum(T[k]['run_cost'] for k in keys))} & "
                   f"{count(sum(T[k]['builds'] for k in keys))} & {usd(sum(T[k]['build_cost'] for k in keys))} \\\\")
    out.append("\\midrule")
    out.append(f"All & {count(sum(v['runs'] for v in T.values()))} & "
               f"{usd(sum(v['run_cost'] for v in T.values()))} & {count(sum(v['builds'] for v in T.values()))} & "
               f"{usd(sum(v['build_cost'] for v in T.values()))} \\\\")
    out += ["\\bottomrule", "\\end{tabular}"]
    return "\n".join(out) + "\n"


def model_ids_table(d: dict) -> str:
    order = ("gpt-oss-120b", "gemma-3-27b", "minimax-m3.1-flash", "nemotron-3-super-120b", "qwen3-235b-instruct",
             "deepseek-v4.1-flash", "qwen3.8-27b", "glm-5.3-flash", "gpt-6.2-sol")
    out = ["% Written by report/build/compute.py from the experiment configs. One column wide: identifiers only.",
           "\\begin{tabular}{@{}l r r@{}}", "\\toprule",
           "Provider identifier & Reply limit (tokens) & Temperature \\\\", "\\midrule"]
    for key in order:
        mo = d["models"][key]
        temp = "default" if mo["temperature"] is None else f"{mo['temperature']:g}"
        ident = mo["id"].replace("_", "\\_")
        limit = f"{mo['max_tokens']:,}".replace(",", "{,}")
        out.append(f"\\texttt{{{ident}}} & {limit} & {temp} \\\\")
    out += ["\\bottomrule", "\\end{tabular}"]
    return "\n".join(out) + "\n"


def write_all(d: dict, report: Path) -> None:
    (report / "numbers.tex").write_text(numbers(d), encoding="utf-8", newline="\n")
    tables = report / "tables"
    tables.mkdir(exist_ok=True)
    for name, fn in (("models", models_table), ("prereg", prereg_table), ("errors", errors_table),
                     ("teachers_per_student", per_student_table), ("glm_students", glm_students_table),
                     ("stages", stages_table), ("model_ids", model_ids_table)):
        (tables / f"{name}.tex").write_text(fn(d), encoding="utf-8", newline="\n")
