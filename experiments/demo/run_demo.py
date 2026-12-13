"""Run the demo: Loopy on the to-do app, graded from the app's state.

    py experiments/demo/run_demo.py --dry-run                         # the plan and the cost estimate; sends nothing
    py experiments/demo/run_demo.py --env fake --max-usd 2            # real models on the in-memory app
    py experiments/demo/run_demo.py --env my_adapter:make_env --kinds reschedule --judge gpt-6.2-sol --max-usd 2

For each kind of task: the teacher runs version 1 alone. If no check fails, it turns that run into one function,
kept only if it solves version 1 again in a fresh account (two repairs at most, as in the experiments). Then each
student runs versions 2 and 3 alone and with the function. Every run starts from a reset account and is graded from
the account's state after the run, never from what the model said. Spend stops at --max-usd, and every priced request
goes into results/spend_ledger.jsonl like the experiments' requests.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import math
import sys
from datetime import date, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from acceptance import env_factory  # noqa: E402
from loopy.agent.llm import ModelSpec, PydanticAIChat, Reply, load_env_file  # noqa: E402
from loopy.agent.react import Budget, CostCapReached  # noqa: E402
from loopy.demo.pipeline import build_function, run_once, use_function  # noqa: E402
from loopy.demo.tasks import BY_ID, FAMILIES  # noqa: E402
from loopy.eval.demo_grade import STATE_LIMIT_CHARS, render  # noqa: E402
from loopy.eval.runlog import ledger_total  # noqa: E402
from loopy.skills.teach import CEILING_TOKENS  # noqa: E402

# Rough list-price dollars per call, from the experiments' means (stage 1 to 3b), for --dry-run only.
ESTIMATE = {"teacher_run": 0.03, "build_attempt": 0.04, "student_alone": 0.015, "student_function": 0.005,
            "judged_check_openai": 0.02, "judged_check_nebius": 0.004}


@dataclasses.dataclass
class SharedCap(Budget):
    """One provider's budget whose stop counts every provider's spend in this invocation against `max_usd`."""

    partners: list = dataclasses.field(default_factory=list, repr=False, compare=False)
    next_request_usd: float = 0.0  # the most one request of this run can cost: the cap holds before it is sent

    def check(self) -> None:
        total = self.spent_usd + sum(partner.spent_usd for partner in self.partners)
        if self.max_usd is not None and total + self.next_request_usd > self.max_usd:
            raise CostCapReached(f"spent ${total:.4f}; the next request could cost up to "
                                 f"${self.next_request_usd:.4f}, which would pass the ${self.max_usd:.2f} cap "
                                 "(all providers together)")
        if self.ledger is not None and self.ledger_cap is not None:
            # A provider stop in the config (ledger_caps_usd) counts every run on the ledger, not only this one,
            # and it holds before the request: the dearest possible request must still fit under it.
            on_ledger = ledger_total(self.ledger, self.provider)
            if on_ledger + self.next_request_usd > self.ledger_cap - self.reserve_usd:
                raise CostCapReached(f"{self.provider} ledger at ${on_ledger:.4f}; the next request could cost up to "
                                     f"${self.next_request_usd:.4f}, which would pass the ${self.ledger_cap:.2f} "
                                     f"stop in the config (new requests stop ${self.reserve_usd:.2f} before it)")
        super().check()


def worst_request_usd(spec: ModelSpec, *, output_tokens: int | None = None, input_tokens: int | None = None) -> float:
    """List price of the largest single request a model can make in this run."""
    prompt = input_tokens if input_tokens is not None else (spec.context_budget_tokens or 128_000)
    return spec.cost_usd(prompt, output_tokens if output_tokens is not None else spec.max_tokens)


class ChargedChat:
    """A judge whose requests are charged to a budget like every other request."""

    def __init__(self, spec: ModelSpec, budget: Budget) -> None:
        self.spec, self.budget, self.inner = spec, budget, PydanticAIChat(spec)

    def complete(self, messages) -> Reply:
        self.budget.check()
        reply = self.inner.complete(messages)
        self.budget.add(self.spec.cost_usd(reply.input_tokens, reply.output_tokens))
        return reply


def provider(spec: ModelSpec) -> str:
    return "openai.com" if "openai.com" in (spec.base_url or "") else "nebius.com"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--config", default=str(Path(__file__).with_name("config.json")))
    parser.add_argument("--env", default="fake", help="'fake' or module:callable returning an environment")
    parser.add_argument("--kinds", default=",".join(FAMILIES), help=f"comma-separated, from {FAMILIES}")
    parser.add_argument("--teacher", default=None)
    parser.add_argument("--students", default=None, help="comma-separated model keys")
    parser.add_argument("--judge", default="none", help="a model key, or none (judged checks then go to a person)")
    parser.add_argument("--max-usd", type=float, default=None, help="hard stop for this invocation (required)")
    parser.add_argument("--run-name", default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    specs = {key: ModelSpec.from_dict(key, value) for key, value in config["models"].items()}
    teacher_key = args.teacher or config["teacher"]
    student_keys = args.students.split(",") if args.students else config["students"]
    kinds = args.kinds.split(",")
    for name, chosen in (("--students", student_keys), ("--kinds", kinds)):
        if len(set(chosen)) != len(chosen):  # a repeat would write a second run over the first one's files
            raise SystemExit(f"{name} names something twice: {chosen}")
    for key in [teacher_key, *student_keys] + ([args.judge] if args.judge != "none" else []):
        if key not in specs:
            raise SystemExit(f"unknown model {key!r}; the config has {sorted(specs)}")
    if args.judge in [teacher_key, *student_keys]:
        raise SystemExit("the judge must be neither the teacher nor a student of the run")
    for key in [teacher_key, *student_keys] + ([args.judge] if args.judge != "none" else []):
        entry = config["models"][key]
        if not all(isinstance(entry.get(field), (int, float)) and entry[field] > 0
                   for field in ("usd_per_mtok_in", "usd_per_mtok_out")):
            # Without its prices a model's requests would cost $0 on our books and never reach the --max-usd stop.
            raise SystemExit(f"model {key!r} has no usd_per_mtok_in and usd_per_mtok_out in {args.config}; "
                             "a run cannot be capped without its prices")
    if any(kind not in FAMILIES for kind in kinds):
        raise SystemExit(f"--kinds takes names from {FAMILIES}")

    judged = sum(1 for kind in kinds if any(c.test is None for c in BY_ID[f"{kind}_1"].checks(date.today())))
    runs_per_kind = 1 + 2 * len(student_keys) * 2
    judge_rate = ESTIMATE["judged_check_openai" if args.judge != "none" and provider(specs[args.judge]) ==
                          "openai.com" else "judged_check_nebius"] if args.judge != "none" else 0.0
    estimate = (len(kinds) * (ESTIMATE["teacher_run"] + 3 * ESTIMATE["build_attempt"]
                              + 2 * len(student_keys) * (ESTIMATE["student_alone"] + ESTIMATE["student_function"]))
                + judged * runs_per_kind * judge_rate)
    print(f"kinds {kinds} | teacher {teacher_key} | students {student_keys} | judge {args.judge} | env {args.env}")
    print(f"{len(kinds) * runs_per_kind} model runs and up to {3 * len(kinds)} function builds; "
          f"about ${estimate:.2f} at list prices (at most three build attempts per kind)")
    load_env_file(REPO / ".env")
    import os
    needed = {specs[k].api_key_env for k in [teacher_key, *student_keys] + ([args.judge] if args.judge != "none"
                                                                             else [])} - {None}
    missing = sorted(name for name in needed if not os.environ.get(name))
    if missing:
        print(f"keys not set (names only): {missing}")
    undecidable = [kind for kind in kinds if any(c.test is None for c in BY_ID[f"{kind}_1"].checks(date.today()))]
    if undecidable and args.judge == "none":
        message = (f"{undecidable} have checks only a judge can decide, and a function is built only on a confirmed "
                   "pass; pass --judge (for example deepseek-v4.1-flash)")
        if args.dry_run:
            print(f"note: {message}")
        else:
            raise SystemExit(message)
    if args.dry_run:
        return 0
    if args.max_usd is None or not math.isfinite(args.max_usd) or args.max_usd <= 0:
        raise SystemExit("set --max-usd to a positive number: a live run needs a hard stop")
    if missing:
        raise SystemExit("set the missing keys in .env first")

    run_name = args.run_name or "demo_" + datetime.now().strftime("%Y%m%d_%H%M%S")
    out = REPO / "results" / "demo" / run_name
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        out.mkdir()  # a new folder for every invocation: an earlier run's rows and files are never overwritten
    except FileExistsError:
        raise SystemExit(f"results/demo/{run_name} already exists; pick another --run-name") from None
    (out / "raw_large").mkdir()
    ledger = REPO / "results" / "spend_ledger.jsonl"
    budgets = {name: SharedCap(max_usd=args.max_usd, ledger=ledger, provider=name, run_name=run_name,
                               ledger_cap=(config.get("ledger_caps_usd") or {}).get(name),
                               reserve_usd=(config.get("ledger_reserve_usd") or {}).get(name, 0.0))
               for name in ("nebius.com", "openai.com")}
    budgets["nebius.com"].partners = [budgets["openai.com"]]
    budgets["openai.com"].partners = [budgets["nebius.com"]]
    worst = max([worst_request_usd(specs[teacher_key], output_tokens=CEILING_TOKENS)]  # a build can double to this
                + [worst_request_usd(specs[key]) for key in student_keys]
                # a judged prompt is at most the state's limit plus the instructions and the question; no token is
                # shorter than one byte, and a character is at most four bytes
                + ([worst_request_usd(specs[args.judge], input_tokens=4 * (STATE_LIMIT_CHARS + 4_000))]
                   if args.judge != "none" else []))
    if worst >= args.max_usd:
        raise SystemExit(f"--max-usd {args.max_usd} is below one worst-case request (${worst:.4f})")
    for budget in budgets.values():
        budget.next_request_usd = worst

    def budget_for(key: str) -> Budget:
        return budgets[provider(specs[key])]

    make_env = env_factory(args.env)
    judge = ChargedChat(specs[args.judge], budget_for(args.judge)) if args.judge != "none" else None
    teacher = PydanticAIChat(specs[teacher_key])
    students = {key: PydanticAIChat(specs[key]) for key in student_keys}
    build_spec = dataclasses.replace(specs[teacher_key],
                                     max_tokens=max(specs[teacher_key].max_tokens, config["build_max_tokens"]))
    today = date.today()
    rows_path = out / "runs.jsonl"
    table: list[tuple[str, int, str, str, str]] = []

    def stop_if_capped(result) -> None:
        """run_task ends a run at the cap without raising: record it as stopped, not graded, and stop here."""
        if result.trace is not None and result.trace.stop_reason == "cost_cap":
            raise CostCapReached(f"{result.task_id}, {result.model}, {result.arm}: {result.trace.error}")

    def record(result, kind: str, version: int) -> None:
        row = {"run_name": run_name, "kind": kind, "version": version, "time": datetime.now().isoformat(),
               "env": args.env, **result.summary()}
        if result.trace is not None and result.trace.stop_reason == "cost_cap":
            row["passed"], row["stopped_by_cap"] = None, True  # interrupted, so not a pass or a fail
        if result.trace is not None and result.trace.stop_reason in ("model_error", "preload_error"):
            # the provider or the setup failed, not the model at the task: no verdict, and the run must be redone
            row["passed"], row["infrastructure_error"] = None, True
            broken.append(f"{result.task_id}, {result.model}, {result.arm}: {result.trace.error}")
        if result.judge_error:  # the run is kept; its judged checks are undecided until a person reads them
            print(f"the judge did not answer for {result.task_id}, {result.model}, {result.arm} "
                  f"({result.judge_error}); its judged checks go to a person")
        with rows_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")
        if result.trace is not None:
            raw = {"steps": [dataclasses.asdict(step) for step in result.trace.steps], "state": result.state,
                   "stop_reason": result.trace.stop_reason, "error": result.trace.error}
            name = f"{kind}_{version}__{result.model}__{result.arm}.json"
            (out / "raw_large" / name).write_text(json.dumps(raw, indent=1, default=str), encoding="utf-8")

    words = {True: "pass", False: "fail", None: "ask a person"}

    def word(result) -> str:
        """The table's word for a run. A run the provider or the setup ended has no verdict to show."""
        if result.trace is not None and result.trace.stop_reason in ("model_error", "preload_error"):
            return "error, run again"
        return words[result.passed]
    stopped = None
    broken: list[str] = []  # runs that ended in a provider or setup error
    try:
        for kind in kinds:
            v1 = BY_ID[f"{kind}_1"]
            print(f"\n=== {kind}: the teacher on version 1\n{v1.instruction}")
            taught = run_once(make_env, teacher, v1, today, judge=judge, budget=budget_for(teacher_key),
                              max_steps=config["max_steps"], output_char_limit=config["output_char_limit"])
            record(taught, kind, 1)
            stop_if_capped(taught)
            print(render(taught.verdicts))
            built = build_function(make_env, build_spec, v1, taught, today, budget=budget_for(teacher_key),
                                   judge=judge)
            print(f"function: {built.status} after {len(built.attempts)} attempt(s), ${built.cost_usd:.4f}")
            if built.status == "cost_cap":
                raise CostCapReached(f"{kind}: the spend cap stopped the function build")
            if built.workflow is not None:
                (out / f"{kind}_function.py").write_text(built.workflow.source + "\n", encoding="utf-8")
            for version in (2, 3):
                task = BY_ID[f"{kind}_{version}"]
                for key, student in students.items():
                    alone = run_once(make_env, student, task, today, judge=judge, budget=budget_for(key),
                                     max_steps=config["max_steps"], output_char_limit=config["output_char_limit"])
                    record(alone, kind, version)
                    stop_if_capped(alone)
                    helped = "no function"
                    if built.workflow is not None:
                        with_fn = use_function(make_env, student, task, built.workflow, today, judge=judge,
                                               budget=budget_for(key), max_steps=config["max_steps"],
                                               output_char_limit=config["output_char_limit"])
                        record(with_fn, kind, version)
                        stop_if_capped(with_fn)
                        helped = word(with_fn)
                        print(f"\n--- {task.task_id}, {key} with the function\n{render(with_fn.verdicts)}")
                    print(f"\n--- {task.task_id}, {key} alone\n{render(alone.verdicts)}")
                    table.append((kind, version, key, word(alone), helped))
    except CostCapReached as error:
        stopped = str(error)
        print(f"\nstopped by the spend cap: {error}")
        with rows_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"run_name": run_name, "stopped": stopped,
                                     "time": datetime.now().isoformat()}) + "\n")
    spent = sum(b.spent_usd for b in budgets.values())
    print(f"\n{'kind':<11} {'version':<8} {'student':<14} {'alone':<13} with the function")
    for kind, version, key, alone, helped in table:
        print(f"{kind:<11} {version:<8} {key:<14} {alone:<13} {helped}")
    print(f"spent ${spent:.4f} at list prices | rows: {rows_path.relative_to(REPO)}")
    if stopped:
        print("the run did not finish, so the table above is partial")
        return 2
    if broken:
        print(f"{len(broken)} run(s) ended in a provider or setup error and have no verdict; run them again:")
        for line in broken:
            print("  " + line)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
