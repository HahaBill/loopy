# The real-app demo harness

> **Status, Dec 13, 2026.** Everything on our side of this harness is built and tested (tasks, checks, sandbox,
> grader, runner), and it has run only on the in-memory Todoist below. The real Todoist backend was not built, so no
> paid run of it is on file. The live demonstration on Dec 7 used the assistant instead
> ([`docs/notion-research-demo.md`](../../docs/notion-research-demo.md)), and no result in the report comes from this
> harness. The rest of this page is the design and the hand-over note as written on Dec 4, before that decision.

Loopy on a real to-do app. A strong model (the teacher) does a chore once on a real Todoist account, turns its run
into one Python function, and a weak model (the student) then does new versions of the chore with that function.
There is no AppWorld checker on a real app, so every run is graded from the account itself: yes/no checks written
before any run, read off the account after the run. Code answers every check it can. A judge model answers the two
that need reading (what a note says, how a list is laid out), and anything the judge cannot back with a quote from the
account goes to a person.

Same Loopy as the experiments: the same agent loop and prompts, the same compile step (keep a function only if it
solves version 1 again in a fresh account, two repairs at most), the same rule that the student sees only the
function's signature and docstring.

## Who does what

| Part | Owner | State |
|---|---|---|
| The tasks: three kinds, three versions each, their start states and checks | Alfredo | done, `src/loopy/demo/tasks.py` |
| The grader | Alfredo | done, `src/loopy/eval/demo_grade.py` |
| An in-memory Todoist with the same APIs, for tests and as the reference | Alfredo | done, `src/loopy/demo/fake_todoist.py` |
| The sandbox: agent code in its own process, no keys | Alfredo | done, `src/loopy/demo/sandbox.py` |
| The runner: teacher, function, students, grading, spend cap | Alfredo | done, `experiments/demo/run_demo.py` |
| **The backend: real Todoist behind the same twelve APIs** | **Bill** | to do |
| The judge model and the OpenAI key | Bill sends a capped key, Alfredo puts it in `.env` | to do |

Decision at **Saturday Dec 5, 9 PM**: if one task does not run start to finish on the real account by then, the demo
runs on AppWorld (that one already works).

## What the adapter has to be

A backend class in your own module, `TodoistBackend` say, with the same methods as `FakeTodoistApp` in
`src/loopy/demo/fake_todoist.py`:

- `reset(seed)`: empty the throwaway account, then create exactly what `seed` describes (projects, sections, labels,
  tasks). The Inbox cannot be deleted, so empty it instead. The seed format is in `src/loopy/demo/contract.py`.
- `read_state(today)`: the account now, in the same format: names instead of ids, dates as YYYY-MM-DD.
- The twelve APIs in `TODOIST_APIS` (`src/loopy/demo/apis.py`), as methods with the same names, parameters and return
  shapes, raising `ApiError` with a message that says what to fix. `login(username, password)` is ours, not
  Todoist's: check the made-up password (`PASSWORD` in `apis.py`) and return a token of your own. The real Todoist
  token stays in `.env`, read by your backend.

That is all. `loopy.demo.sandbox` does the rest: it runs the agent's code in a separate worker process with no keys
in its environment, serves `api_docs` and `supervisor`, and passes each `todoist` call to your backend. The simplest
way to write the backend: copy `FakeTodoistApp` and replace its dictionaries with calls to Todoist's API (v1). Paging
is ours: fetch everything from Todoist, then cut pages of `page_limit`.

Things to check on the throwaway account before building on them (from third-party docs, not checked by us):
labels and sections on the free plan, and moving a task into a section (`POST /api/v1/tasks/{id}/move` with
`section_id`). If one of them is not available, say so: the tasks are plain data and can change in minutes.

## Safety

- A throwaway Todoist account only, made for this. Nothing personal in it, ever.
- The agent's code is written by a model, so it never runs in the process that holds a key. The worker starts with
  `python -I`, an environment with nothing in it but what Windows needs to start Python, and an empty temporary
  folder. It reaches the account only through the twelve APIs. Inside it, imports come from a short list, `open`,
  `eval`, `exec`, `getattr` and the like are gone, paths into Python's internals are refused, and a step that runs too
  long is stopped (the worker is killed if it must be; the account keeps its changes).
- No API that sends anything outside the account (no sharing, no email, no invites).

## Is the adapter ready?

```
py experiments/demo/acceptance.py --env your_module:TodoistBackend
```

For every task it checks that `reset` recreates the seed exactly, that the task's reference solution passes every code
check through your backend, and that doing nothing fails. No model is called. The in-memory app passes all nine
(`py experiments/demo/acceptance.py`).

## Running the demo

```
py experiments/demo/run_demo.py --dry-run                                  # the plan and the cost; sends nothing
py experiments/demo/run_demo.py --env your_module:TodoistBackend --kinds reschedule --judge gpt-6.2-sol --max-usd 2
```

Teacher GLM-5.3-Flash (its functions fixed the most failures in every teacher comparison), students gpt-oss-120b and
Gemma 3 27B (the weakest), judge GPT-6.2 Sol (neither the teacher nor a student of the run). A judge is required
for reschedule and digest: a function is built only on a confirmed pass, and their note and layout checks
need one. Until the OpenAI key is in `.env`, `--judge deepseek-v4.1-flash` works on Nebius. All three kinds cost
about $0.70 at list prices without the judge, plus about $0.02 per judged check with Sol. Every priced request goes
into `results/spend_ledger.jsonl`. Rows go to `results/demo/<run>/runs.jsonl`; whole runs stay in `raw_large/`.

## The tasks

Written for this demo; no AppWorld text. Dates are relative to the day of the run.

| Kind | Version 1 (the teacher's) | Versions 2 and 3 (the students') | Judged check |
|---|---|---|---|
| reschedule | overdue Errands tasks to tomorrow, label "rescheduled", say why in the description | Home to the day after tomorrow, label "moved"; Work to today, label "catch-up" | the descriptions say the task moved because it was overdue |
| digest | a "Weekly review" task listing the Work tasks due in the next week | Home, next three days; Errands, next five days | one task per line, with its due date |
| section | a "Waiting on others" section in Home for the tasks labeled "waiting", label removed | Work, "urgent" into "Do first"; Errands, "weekend" into "Saturday" | none: code checks everything |

Each start state has more than five tasks per project (so paging matters), tasks in other projects that look like
targets (they must stay untouched), and a task due today in reschedule (due today is not overdue).
