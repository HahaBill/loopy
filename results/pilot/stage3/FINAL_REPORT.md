# Stage 3 results — GPT-6.2 Sol as an AppWorld teacher

**Reusable functions beat written notes on cost over ten uses with both teachers.** At list prices, functions were cheaper in 43 of 65 comparisons with GPT-6.2 Sol and 55 of 61 with GLM-5.3-Flash. With OpenAI’s cached-input pricing, calling Sol directly was the cheapest of the three strategies in aggregate. [Final analysis](analysis_stage3.json)

## What ten uses cost

The experiment measured one scored run per eligible student, task and kind of help, then used those measurements to estimate the cost of ten uses. Each comparison pairs a student with a scenario family. The calculation charges for building and validating the skill, running the student, and calling the teacher directly when the student still fails. A failed build incurs its build cost and requires a teacher call on every use. Each student is charged the full cost of its shared function. Only tasks the teacher could solve directly enter this cost comparison. [Protocol and decision rules](../../../experiments/stage3/PROTOCOL.md)

| Teacher and pricing | Pairs where notes cost less | 95% interval for that share | Function cost vs. direct teacher | Note cost vs. direct teacher |
|---|---:|---:|---:|---:|
| Sol, list prices | 22/65 (33.8%) | 23.3–44.9% | 34.7% less | 1.5% less |
| Sol, cached-input pricing | 21/65 (32.3%) | 20.9–44.1% | 24.3% more | 54.7% more |
| GLM, list prices | 6/61 (9.8%) | 3.4–17.2% | 20.7% less | 99.4% more |

The last two columns compare total costs across eligible pairs. The intervals come from resampling all 23 scenario families 10,000 times. All three intervals fall below 50%, meeting the study’s preset rule for choosing functions over notes. The forecast that Sol’s notes would be cheaper in fewer than 20% of pairs missed the observed 33.8%. [Final analysis](analysis_stage3.json) · [GLM reference](../../../experiments/stage3/reference_before_run.json)

OpenAI reported that 86.5% of Sol’s input tokens in its solo runs were cached. That lowers the estimated direct cost per task from $0.155 to $0.035. Students still incur Nebius charges each time they use a skill. [Teacher baseline and costs](README.md)

## Which tasks the students solved with help

Sol solved **68/69 tasks** directly, compared with **65/69** for GLM. Each teacher built and validated one function per family, for 23 each. Sol also produced a written note that passed the student’s version-1 check in **33 of 68** eligible builds. The students then tried the help on versions 2 and 3. [Teacher baseline](teacher_solo_summary.json) · [Build records](teach.jsonl)

The table counts **previously failed tasks that the student went on to pass**. Each student had failed both version 1 and the held-out task when working alone. If no note passed validation, that method earned zero fixes for that family. The generic control gave the same general advice across teacher experiments.

| Student | Eligible failures | Notes (Sol vs. GLM) | Functions (Sol vs. GLM) | Generic control (Sol run vs. GLM run) |
|---|---:|---:|---:|---:|
| GPT-OSS-120B | 41 | 4 vs. 2 | 21 vs. 33 | 1 vs. 1 |
| Gemma-3-27B | 33 | 9 vs. 9 | 20 vs. 24 | 4 vs. 2 |
| MiniMax-M3.1-Flash | 34 | 10 vs. 16 | 17 vs. 30 | 14 vs. 9 |
| Nemotron-3-Super-120B | 14 | 6 vs. 10 | 5 vs. 12 | 0 vs. 3 |
| **Total** | **122** | **29 vs. 37** | **63 vs. 99** | **19 vs. 15** |

GLM’s functions fixed more failures for every student. Notes showed a different pattern for each student. Sol’s notes helped GPT-OSS more often, tied GLM on Gemma, and fixed fewer failures for MiniMax and Nemotron. Help could also spoil an existing success. With Sol’s functions, students failed 12 of 45 held-out tasks they had previously passed alone. [Student outcomes](analysis_stage3.json)

**The secondary result was inconclusive.** Sol’s notes fixed 6/14 failures for Nemotron (42.9%) and 23/108 for the other three students pooled (21.3%). The difference was 21.6 percentage points, with a 95% interval from −8.2 to +50.1. After subtracting each group’s generic-note performance, the difference was +39.2 points (95% interval +9.4 to +67.5). The protocol required both intervals to be above zero to say that the stronger student benefited more from notes. GLM met that rule in the earlier experiment. [Accuracy analysis](analysis_stage3.json) · [Protocol](../../../experiments/stage3/PROTOCOL.md)

## Run scope and spend

All four students finished on December 2, 2026, at 6:48 p.m. ET, just under four hours after the student-phase launcher started. The **372 scored student trials** included 66 with validated notes, 184 with loaded functions and 122 with generic notes. Including the 69 teacher tasks and one student retry, the run recorded 442 attempts. [Scored runs and attempts](runs.jsonl) · [Run log](../../../LOG.md)

The Stage 3 ledger recorded **$34.52 at list prices**, comprising **$18.36 on Nebius** against the $30 student budget and **$16.16 on OpenAI** including the teacher baseline. Applying OpenAI’s cached rate to the recorded teacher inputs gives an estimated **$24.20 combined**. These totals exclude the separately logged setup pings. [Spend ledger](../../spend_ledger.jsonl) · [Pricing configuration](../../../experiments/stage3/config.json)

Every Stage 3 build row identifies `gpt-6.2-sol` in `teacher_model_key`. In the analysis JSON, `list_price.per_student` contains the four students’ results with Sol, and `reference_glm_5_3_flash_list_price.per_student` contains the historical GLM comparison. The published rows record the builds and outcomes. The generated notes, function bodies and raw trajectories stay private under the project’s AppWorld data policy. [Build records](teach.jsonl) · [Analysis JSON](analysis_stage3.json)

The 23 families were selected because GLM had previously built a working function on version 1. Each student used its original solo baseline, each condition had one scored run per task, and Nemotron was the only middle-strength student. A broader ranking of teachers would require independently selected families and repeated runs. [Scenario selection](../../../experiments/stage2/scenarios_part_a.json) · [Study limits](../../../experiments/stage3/PROTOCOL.md)
