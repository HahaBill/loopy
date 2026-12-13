"""Loopy's steps on any demo environment, the same steps the experiments ran on AppWorld.

    run_once        reset the account to a task's start state, run one model on it, read the state, grade it
    build_function  the teacher turns its passing run into one function; the function is kept only if it solves
                    version 1 again in a fresh account (up to `max_repairs` repairs), as in the experiments
    use_function    the student runs a task with the function defined and its signature and docstring shown

The prompts are the experiments' own (loopy.skills.compile and loopy.agent.react). What changes is the checker: on a
real app there is none, so `loopy.demo.tasks` checks the account's state instead, and a check the code cannot answer
goes to the judge or to a person.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable

from loopy.agent.llm import ChatModel, ModelSpec, PydanticAIChat
from loopy.agent.react import Budget, CostCapReached, RunTrace, run_task
from loopy.demo.tasks import DemoTask
from loopy.eval.demo_grade import Verdict, grade, task_passed
from loopy.skills.compile import CompiledWorkflow, build_compile_prompt, build_repair_prompt, parse_compile_reply
from loopy.skills.teach import complete_uncut, stop_status

MakeEnv = Callable[[], Any]  # returns an object with reset, execute, read_state and supervisor (loopy.demo.contract)


def close(env: Any) -> None:
    """Stop the environment's worker, if it has one."""
    closer = getattr(env, "close", None)
    if callable(closer):
        closer()


@dataclass
class RunResult:
    task_id: str
    model: str
    arm: str  # "alone", "function" or "validation"
    passed: bool | None  # None: no check failed, but a person still has to decide a judged one
    verdicts: list[Verdict]
    state: dict[str, Any]
    trace: RunTrace | None = None
    output: str = ""  # the validation's output (validation runs have no trace)
    judge_error: str | None = None  # the judge's provider failed: its checks are undecided, the run is kept

    def summary(self) -> dict[str, Any]:
        trace = self.trace
        return {"task_id": self.task_id, "model": self.model, "arm": self.arm, "passed": self.passed,
                **({"judge_error": self.judge_error} if self.judge_error else {}),
                "checks": {v.check_id: v.passed for v in self.verdicts},
                "decided_by": {v.check_id: v.decided_by for v in self.verdicts},
                "steps": len(trace.steps) if trace else None,
                "stop_reason": trace.stop_reason if trace else None,
                "execution_failures": trace.n_execution_failures if trace else None,
                **({"cost_usd": trace.totals()["cost_usd"]} if trace else {})}


@dataclass
class BuildResult:
    task_id: str
    status: str  # built, failed_validation, validation_unconfirmed, cut_off, cost_cap, no_teacher_pass,
    #              teacher_unconfirmed
    workflow: CompiledWorkflow | None
    attempts: list[dict[str, Any]] = field(default_factory=list)
    cost_usd: float = 0.0


NO_VERDICT = ("cost_cap", "model_error", "preload_error")  # stops that say nothing about the model at the task


def grade_kept(checks, state: dict[str, Any], judge: ChatModel | None) -> tuple[list[Verdict], str | None]:
    """Grades a finished run; if the judge's provider fails, grades without the judge and says why.

    The run is paid for and its final state is read by the time it is graded. An error from the judge must not lose
    it: the checks code can decide are decided, the judged ones stay undecided for a person, and the error is kept
    with the result. A spending stop is not handled here; the callers decide what a stop means for them.
    """
    try:
        return grade(checks, state, judge=judge), None
    except CostCapReached:
        raise
    except Exception as error:
        if judge is None:
            raise
        return grade(checks, state, judge=None), f"{type(error).__name__}: {str(error)[:300]}"


def run_once(make_env: MakeEnv, model: ChatModel, task: DemoTask, today: date, *, arm: str = "alone",
             guidance: str | None = None, preload_code: str | None = None, judge: ChatModel | None = None,
             budget: Budget | None = None, max_steps: int = 50, output_char_limit: int = 8000) -> RunResult:
    env = make_env()
    try:
        env.reset(task.seed(today))
        trace = run_task(env, model, task.instruction, env.supervisor, max_steps=max_steps,
                         output_char_limit=output_char_limit, guidance=guidance, preload_code=preload_code,
                         forecast=False, budget=budget)
        state = env.read_state()
    finally:
        close(env)
    # A run the cap stopped is kept ungraded by the judge (whose request the cap would refuse too); if the cap is
    # reached while grading, the run is kept the same way. Either way its trace and state survive for the record.
    judge_error = None
    try:
        verdicts, judge_error = grade_kept(task.checks(today), state,
                                           None if trace.stop_reason in NO_VERDICT else judge)
    except CostCapReached as error:
        verdicts = grade(task.checks(today), state, judge=None)
        trace.stop_reason, trace.error = "cost_cap", f"during grading: {error}"
    # A run that a spending stop, the provider or the setup ended has no verdict, whatever its account looks like:
    # nothing may be built from it or counted for it. The checks stay in the record for whoever reads the run.
    passed = None if trace.stop_reason in NO_VERDICT else task_passed(verdicts)
    return RunResult(task.task_id, model.spec.key, arm, passed, verdicts, state, trace, judge_error=judge_error)


def build_function(make_env: MakeEnv, teacher: ModelSpec, task: DemoTask, teacher_run: RunResult, today: date, *,
                   budget: Budget, judge: ChatModel | None = None, max_repairs: int = 2,
                   make_chat: Callable[[ModelSpec], ChatModel] = PydanticAIChat) -> BuildResult:
    """The experiments' compile step. A function counts only if every check passes on version 1 in a fresh account.

    A check nobody has decided (a judged check without a judge) is not a pass: the teacher's run and the validation
    must both be confirmed passes, or nothing is built and the unresolved result stays in the record."""
    if teacher_run.trace is None or teacher_run.passed is not True:
        status = "no_teacher_pass" if teacher_run.passed is False else "teacher_unconfirmed"
        return BuildResult(task.task_id, status, None)
    steps = [dataclasses.asdict(step) for step in teacher_run.trace.steps]
    messages = [{"role": "user", "content": build_compile_prompt(task.instruction, steps)}]
    result = BuildResult(task.task_id, "failed_validation", None)
    for attempt in range(1, max_repairs + 2):
        reply, usage = complete_uncut(teacher, messages, budget, make_chat=make_chat)
        result.cost_usd += usage["cost_usd"]
        if stop_status(usage):
            result.status = stop_status(usage)
            return result
        try:
            workflow = parse_compile_reply(reply.text)
        except (ValueError, SyntaxError) as error:
            result.attempts.append({"attempt": attempt, "parse_error": f"{type(error).__name__}: {error}"})
            messages += [{"role": "assistant", "content": reply.text},
                         {"role": "user", "content": f"Your reply could not be used: {type(error).__name__}: "
                                                     f"{error}. Reply again in exactly the required format."}]
            continue
        check = validate(make_env, task, workflow, today, judge=judge)
        result.attempts.append({"attempt": attempt, "passed": check.passed, "output": check.output[:2000],
                                "checks": {v.check_id: v.passed for v in check.verdicts}})
        if check.passed is True:
            result.status, result.workflow = "built", workflow
            return result
        if check.passed is None:  # no check failed, but one is undecided: not built, kept for a person to review
            result.status = "validation_unconfirmed"
            return result
        messages += [{"role": "assistant", "content": reply.text},
                     {"role": "user", "content": build_repair_prompt(check.output, passed_checker=False)}]
    return result


def validate(make_env: MakeEnv, task: DemoTask, workflow: CompiledWorkflow, today: date, *,
             judge: ChatModel | None = None) -> RunResult:
    """Run the function with the call it was built with, in a fresh account, and grade the account."""
    env = make_env()
    try:
        env.reset(task.seed(today))
        execution = env.execute(workflow.validation_code())
        state = env.read_state()
    finally:
        close(env)
    verdicts, judge_error = grade_kept(task.checks(today), state, judge)
    return RunResult(task.task_id, "function", "validation", task_passed(verdicts), verdicts, state,
                     output=execution.output, judge_error=judge_error)


def use_function(make_env: MakeEnv, student: ChatModel, task: DemoTask, workflow: CompiledWorkflow, today: date, *,
                 judge: ChatModel | None = None, budget: Budget | None = None, max_steps: int = 50,
                 output_char_limit: int = 8000) -> RunResult:
    """The student's run with the function. Same limits as its run alone, so the two can be compared."""
    return run_once(make_env, student, task, today, arm="function", guidance=workflow.guidance(),
                    preload_code=workflow.source, judge=judge, budget=budget, max_steps=max_steps,
                    output_char_limit=output_char_limit)
