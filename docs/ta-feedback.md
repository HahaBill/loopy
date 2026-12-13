# TA feedback on the proposal, and what we did with it

We discussed the project idea with our TA, Himanshu Jhawar, on October 22, 2026, before the final proposal of
October 26 ([`proposal-2026-10-26.pdf`](proposal-2026-10-26.pdf)). This page lists his points and where the final
project answers each one. Section 4.7 of the [report](../report/main.pdf) has the same account in brief.

| What the TA said | What we did | Where to look |
|---|---|---|
| Novelty is not required. Execution comes first, and an architecture built from existing parts is fine if it fits the use case. | We built one agent loop and one experiment harness and ran the study end to end before adding features. The report still places the work against the closest studies. | `src/loopy/agent/react.py`, `experiments/`, report Section 2 |
| Start narrow: a small set of specific tasks, good accuracy, then expand. Integrate one cloud model first, then add more. | The tasks are 30 AppWorld scenarios drawn by a seeded rule (23 of them in every later stage). One teacher came first (GLM-5.3-Flash, stages 1 and 2). Three more came later with nothing else changed (stages 3, 3b and 3c). | `experiments/stage1/scenarios.json`, `experiments/README.md` |
| Define exactly when a task counts as completed. | AppWorld's checker decides: the apps must end in exactly the requested state, nothing else may change, and a requested answer must be right. No model judges an experiment result. | report Section 4.1, `src/loopy/eval/` |
| Say how a failure is detected before choosing a remedy. | We tested the one signal available before a run, the student's own forecast of failure. It separated failures from passes at chance (0.51, 95% interval 0.43 to 0.59), so a system has to check the outcome instead of asking the model. | report Section 5.6 |
| Report clearly how the benchmark was built. | Every stage has a protocol written before its run: the scenario draw and its seed, the models and settings, the conditions, the units that count and the decision rules. The result rows and the analysis code are public. | `experiments/*/PROTOCOL*.md`, `EXPERIMENTS.md`, `data/README.md` |
| Start with a terminal interface; a desktop frontend can come later. | The application is a terminal app, and the same chat also runs in a browser. | `src/loopy/app/`, `docs/TUTORIAL.md` |
| A demo idea: fill out a long application form from saved personal details. | The demonstration became a personal assistant for web research and notes (Section 3.4 of the report). The hand-made form and email tasks of the proposal were dropped from the evaluation, so AppWorld's checker is the only judge of the reported results. | `docs/notion-research-demo.md`, report Section 4.7 |

## What changed since the proposal

- **Students.** The proposal planned one small local model. In the first pilot that model failed every task alone, and
  a student that fails everything cannot show a difference between forms of help. We used hosted open models of
  different strengths instead.
- **The picker.** The proposal planned a per-task picker among renting, a note and a function. Stage 1 suggested that
  the right choice depends on the student, so we measured that dependence (stage 2A) instead of building the picker.
  The report's discussion lists the inputs a picker would need.
- **Runs per task.** One run per task and condition, not three, to keep each stage within its budget. The identical
  generic note was rerun in each later stage, which measures the run-to-run noise directly.
- **Hand-made tasks.** Dropped from the evaluation, as the last row of the table says.
