# The real-app demo (Mon Dec 7)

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
| The runner: teacher, function, students, grading, spend cap | Alfredo | done, `experiments/demo/run_demo.py` |
| **The adapter: real Todoist behind the same APIs** | **Bill** | to do |
| The judge model and the OpenAI key | Bill sends a capped key, Alfredo puts it in `.env` | to do |

Decision at **Saturday Dec 5, 9 PM**: if one task does not run start to finish on the real account by then, the demo
runs on AppWorld (that one already works).

## What the adapter has to be

A callable, for example `make_env()` in your own module, that returns an object with:

- `reset(seed)`: empty the throwaway account, then create exactly what `seed` describes (projects, sections, labels,
  tasks). The Inbox cannot be deleted, so empty it instead. The seed format is in `src/loopy/demo/contract.py`.
- `execute(code)`: run one step of the agent's Python, in a namespace that persists between steps, with `apis` defined.
  Return an object with `.output` (what the code printed; `"Execution successful."` if it printed nothing;
  `"Execution failed. "` followed by the traceback on an error) and `.task_completed` (True once the code has called
  `apis.supervisor.complete_task()`).
- `read_state()`: the account now, in the format in `contract.py`: names instead of ids, dates as YYYY-MM-DD.
- `supervisor`: a dict with `first_name`, `last_name`, `email`, `phone_number` (made up, for the prompt).

`apis` has three apps, as in AppWorld:

- `apis.api_docs`: `show_app_descriptions()`, `show_api_descriptions(app_name)`, `show_api_doc(app_name, api_name)`.
- `apis.supervisor`: `show_profile()`, `show_account_passwords()` (a made-up password for "todoist"),
  `complete_task(answer=None, status="success")`.
- `apis.todoist`: the twelve APIs in `TODOIST_APIS` in `fake_todoist.py`, with the same parameters and the same return
  shapes. `login(username, password)` is ours, not Todoist's: check the made-up password and return a token of your
  own. The real Todoist token stays in `.env` and never reaches the agent.

The simplest way to get all of this right: copy `FakeTodoistEnvironment` and replace `FakeTodoistApp`'s storage with
calls to Todoist's API (v1). Everything above the storage (docs, supervisor, paging, error messages, the restricted
`execute`) can stay as it is. Paging is ours too: fetch everything from Todoist, then cut pages of `page_limit`.

Things to check on the throwaway account before building on them (from third-party docs, not checked by us):
labels and sections on the free plan, and moving a task into a section (`POST /api/v1/tasks/{id}/move` with
`section_id`). If one of them is not available, say so: the tasks are plain data and can change in minutes.

## Safety

- A throwaway Todoist account only, made for this. Nothing personal in it, ever.
- The agent's code is written by a model. Run `execute` in its own process (a subprocess per run is enough), with
  only the adapter in reach, the module allowlist and the time limit from the fake. The fake's restrictions keep tests
  from touching the machine by accident; they are not a sandbox.
- No API that sends anything outside the account (no sharing, no email, no invites).

## Is the adapter ready?

```
py experiments/demo/acceptance.py --env your_module:make_env
```

For every task it checks that `reset` recreates the seed exactly, that the task's reference solution passes every code
check through your `execute`, and that doing nothing fails. No model is called. The in-memory app passes all nine
(`py experiments/demo/acceptance.py`).

## Running the demo

```
py experiments/demo/run_demo.py --dry-run                                  # the plan and the cost; sends nothing
py experiments/demo/run_demo.py --env your_module:make_env --kinds reschedule --judge gpt-6.2-sol --max-usd 2
```

Teacher GLM-5.3-Flash (its functions fixed the most failures in every teacher comparison), students gpt-oss-120b and
Gemma 3 27B (the weakest), judge GPT-6.2 Sol (neither the teacher nor a student of the run). All three kinds cost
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
