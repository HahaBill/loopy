# Stage 3b results — DeepSeek-V4.1-Flash as an AppWorld teacher

**Functions are the better buy with DeepSeek, as they were with GLM-5.3-Flash and with GPT-6.2 Sol.** At list prices, a note was cheaper than a function over ten uses in 14 of 58 student–family pairs (24.1%). The 95% interval is 11.8% to 37.7%, entirely below 50%, so the preset rule labels the result **FUNCTION IS THE BETTER BUY**. The same label holds for Sol (22 of 65 pairs, 33.8%) and for GLM (6 of 61 pairs, 9.8%). [Final analysis](analysis_stage3.json) · [Sol report, pull request 7](https://github.com/HahaBill/loopy/blob/a0a6687aa2aed805e9114110f2374af1c09fb6af/results/pilot/stage3/FINAL_REPORT.md)

The accuracy result does not match GLM. DeepSeek's notes did not reliably help the stronger student more than the weaker ones. That label is **UNDECIDED**, the same label as Sol. GLM's label on these families was **CATCHES UP**.

| Outcome on the 23 families | DeepSeek-V4.1-Flash | GPT-6.2 Sol | GLM-5.3-Flash |
|---|---:|---:|---:|
| Teacher solved the task alone | 64/69 | 68/69 | 65/69 |
| Teacher solved version 1 | 20/23 | 23/23 | 23/23 |
| Student failures fixed by functions | 74/122 | 63/122 | 99/122 |
| Student failures fixed by validated notes | 26/122 | 29/122 | 37/122 |
| Student failures fixed by the generic note | 17/122 | 19/122 | 15/122 |
| Ten-use label, list price | FUNCTION IS THE BETTER BUY | FUNCTION IS THE BETTER BUY | FUNCTION IS THE BETTER BUY |
| Note-accuracy label | UNDECIDED | UNDECIDED | CATCHES UP |

Each fix counts a held-out version (2 or 3) that the student had already failed alone, in a family where the student had also failed version 1 alone. There are 122 such failures: 41 for GPT-OSS-120B, 33 for Gemma-3-27B, 34 for MiniMax-M3.1-Flash, and 14 for Nemotron-3-Super-120B. Sol and GLM passed every version 1, so all 122 were eligible for a note and a function. DeepSeek failed version 1 on three families, so 14 of the 122 never received a DeepSeek note, function, or generic note. Those 14 count as unfixed. [Protocol](../../../experiments/stage3b/PROTOCOL.md) · [Sol per-student counts](https://github.com/HahaBill/loopy/blob/a0a6687aa2aed805e9114110f2374af1c09fb6af/results/pilot/stage3/analysis_stage3.json) · [GLM reference inside this analysis](analysis_stage3.json)

## What ten uses cost

The cost question is the one fixed before the run. For each student and family, charge the build (failed builds included) plus ten uses. One use is a student run with the skill, plus a teacher call when the skill still fails. A failed build rents the teacher on every use. Each student is charged the full cost of the shared function. Only families the teacher could solve enter the comparison. The primary number is the share of pairs where the note costs less than the function at ten uses. The label is FUNCTION IS THE BETTER BUY when the whole 95% interval is below 50%. Intervals resample the 23 families 10,000 times with seed 123. [Stage 3 protocol](../../../experiments/stage3/PROTOCOL.md)

| Teacher and pricing | Pairs where the note costs less | 95% interval | Function vs. renting the teacher | Note vs. renting the teacher |
|---|---:|---:|---:|---:|
| DeepSeek, list price | 14/58 (24.1%) | 11.8–37.7% | 10.1% less | 31.2% more |
| Sol, list price | 22/65 (33.8%) | 23.3–44.9% | 34.7% less | 1.5% less |
| Sol, cached-input price | 21/65 (32.3%) | 20.9–44.1% | 24.3% more | 54.7% more |
| GLM, list price | 6/61 (9.8%) | 3.4–17.2% | 20.7% less | 99.4% more |

All four intervals sit below 50%. The function is the better buy at every price on this ladder. DeepSeek has no cheaper cached rate in the config, so its billed block equals its list-price block. The run still recorded that 92.1% of the teacher's solo input tokens were marked cached.

DeepSeek's function saves a smaller share of the rent than GLM's (10.1% against 20.7%), even though a DeepSeek rental costs about twice a GLM rental ($0.0447 against $0.0221 per task). The function fixes fewer of the failures, and each failure that remains is rented at the higher price. Sol at list price is the other way around: a rental is about seven times a GLM rental ($0.1545), the function fixes fewer failures than DeepSeek, and the function still saves the largest share (34.7%) because the avoided rentals are so expensive. Once Sol's cached input is priced at $0.10 per million tokens instead of $2.00, a direct Sol call is cheaper in aggregate than either skill. [Sol teacher baseline](https://github.com/HahaBill/loopy/blob/a0a6687aa2aed805e9114110f2374af1c09fb6af/results/pilot/stage3/README.md)

How many pairs ever pay back the build, and the median uses to get there, among the pairs where the form does pay back:

| Teacher, list price | Note pays back | Median uses, note | Function pays back | Median uses, function |
|---|---:|---:|---:|---:|
| DeepSeek | 9/58 | 4.58 | 36/58 | 0.45 |
| Sol | 21/65 | 0.78 | 40/65 | 0.29 |
| GLM | 9/61 | 6.39 | 44/61 | 1.81 |

A DeepSeek function pays back inside the first use for the median pair that pays back at all. A DeepSeek note needs about five uses, close to GLM's six, and far more than Sol's one.

The same label holds for the three weaker students alone. For Nemotron alone the interval is too wide to call, for every teacher:

| Slice | DeepSeek | Sol | GLM |
|---|---|---|---|
| Three weaker students | FUNCTION IS THE BETTER BUY, 11/50 (22.0%), interval 11.1–34.5%. Function saves 12.1% of the rent. | FUNCTION IS THE BETTER BUY, 17/58 (29.3%), interval 18.6–41.1%. Function saves 31.6%. | FUNCTION IS THE BETTER BUY, 5/54 (9.3%), interval 2.1–17.2%. Function saves 15.3%. |
| Nemotron only | UNDECIDED, 3/8 (37.5%), interval 0–75%. Function saves 2.9%. | UNDECIDED, 5/7 (71.4%), interval 33.3–100%. Function saves 49.2%. | UNDECIDED, 1/7 (14.3%), interval 0–50%. Function saves 52.2%. |

## Which tasks the students solved with help

DeepSeek solved **64 of 69 tasks** alone, against **68 of 69** for Sol and **65 of 69** for GLM. It built a validated function in **18 of 23** families. Sol and GLM each built one in all 23. DeepSeek kept a note that passed the student's own version-1 check in **32 of 59** eligible builds. Sol kept **33 of 68**. The students then tried the help on versions 2 and 3.

The table counts previously failed held-out tasks that the student then passed. If no skill was built, that method scores zero on that failure. The generic note is the same general advice in every teacher experiment. It was re-run, so the counts are not identical. DeepSeek's generic arm was not run on the 14 failures in the three families where DeepSeek failed version 1.

| Student | Eligible failures | Notes (DeepSeek / Sol / GLM) | Functions (DeepSeek / Sol / GLM) | Generic note (DeepSeek / Sol / GLM) |
|---|---:|---:|---:|---:|
| GPT-OSS-120B | 41 | 1 / 4 / 2 | 27 / 21 / 33 | 2 / 1 / 1 |
| Gemma-3-27B | 33 | 4 / 9 / 9 | 19 / 20 / 24 | 3 / 4 / 2 |
| MiniMax-M3.1-Flash | 34 | 14 / 10 / 16 | 21 / 17 / 30 | 10 / 14 / 9 |
| Nemotron-3-Super-120B | 14 | 7 / 6 / 10 | 7 / 5 / 12 | 2 / 0 / 3 |
| **Total** | **122** | **26 / 29 / 37** | **74 / 63 / 99** | **17 / 19 / 15** |

GLM's functions fixed the most failures for every student. DeepSeek's functions fixed more than Sol's for GPT-OSS (27 against 21), MiniMax (21 against 17), and Nemotron (7 against 5). Gemma is the exception, by one failure (19 against 20). Solo pass rate does not line up with this: Sol passed the most tasks alone and its functions fixed the fewest.

On the 108 failures where DeepSeek did pass version 1, the rates are 74/108 for functions (68.5%), 26/108 for notes (24.1%), and 17/108 for the generic note (15.7%). Sol's function rate on its full 122 is 63/122 (51.6%). GLM's is 99/122 (81.1%).

Notes do not follow the same order. Sol's notes fixed more of GPT-OSS's failures than either open teacher (4, against 1 and 2). On Gemma, Sol and GLM tied at 9 and DeepSeek fixed 4. On MiniMax, DeepSeek's 14 sits between Sol's 10 and GLM's 16, and the generic note alone fixed 10 of MiniMax's 30 note-eligible failures, so a large part of that note count also shows up with generic advice. On Nemotron, DeepSeek's note fixed 7 of 14, Sol's 6 of 14, and GLM's 10 of 14.

Help can also spoil a success. Among held-out tasks the student had passed alone, and for which a skill existed:

| Teacher | Broken by a function | Broken by a note |
|---|---:|---:|
| DeepSeek | 6 of 29 | 2 of 6 |
| Sol | 12 of 45 | 4 of 10 |
| GLM | 4 of 45 | 2 of 9 |

DeepSeek's denominators are smaller because it shipped 18 functions, not 23, so fewer already-passed tasks had a function to apply. Per student, DeepSeek functions broke 1 of 3 GPT-OSS successes, 1 of 3 Gemma, 2 of 6 MiniMax, and 2 of 17 Nemotron.

## The note and the stronger student

The secondary question asks whether Nemotron's note fix rate exceeds the three weaker students' rate by enough that the 95% interval stays above zero. The result can be quoted as the thesis only when the same is true after subtracting each group's generic-note rate. Clusters are the 23 families. The bootstrap is 10,000 resamples, seed 123.

| | DeepSeek | Sol | GLM |
|---|---|---|---|
| Nemotron, note | 7/14 (50%) | 6/14 (42.9%) | 10/14 (71.4%) |
| Weaker three, note | 19/94 (20.2%) | 23/108 (21.3%) | 27/108 (25.0%) |
| Difference | +29.8 points | +21.6 points | +46.4 points |
| 95% interval | −6.2 to +60.5 | −8.2 to +50.1 | +13.7 to +72.1 |
| Difference net of the generic note | +31.5 points | +39.2 points | +36.1 points |
| 95% interval, net | −15.1 to +75.5 | +9.4 to +67.5 | +2.2 to +68.1 |
| Label | UNDECIDED | UNDECIDED | CATCHES UP |

DeepSeek's weaker-student denominator is 94 rather than 108 because 14 failures sit in families where DeepSeek failed version 1, and those failures are outside the note-eligible set. Nemotron had none of its 14 failures in those three families, so its denominator matches the other two teachers.

GLM is the only teacher whose interval on the raw difference stays above zero, and the only one whose net interval does too. Sol's net interval is above zero, but its raw interval includes zero, so the protocol does not call it CATCHES UP. DeepSeek's raw interval and its net interval both include zero. The point estimates still point the same way: Nemotron's note rate is higher. The sample is one middle student and 14 tasks, and the interval is too wide to use.

On functions the gap runs the other way for DeepSeek and for Sol. DeepSeek's weaker students passed 67 of 94 function trials (71.3%) and Nemotron passed 7 of 14 (50%). Sol's weaker students passed 58 of 108 (53.7%) and Nemotron passed 5 of 14 (35.7%). GLM's function rate is high in both groups: 87 of 108 (80.6%) and 12 of 14 (85.7%).

## The teacher alone

DeepSeek-V4.1-Flash (`deepseek-ai/DeepSeek-V4.1-Flash-1017`) ran all 69 tasks on Nebius at temperature 0, seed 123, and a 4,000-token output limit. That is the stage 1 setting. Sol ran at OpenAI's default temperature, with reasoning and a 16,000-token output limit. GLM ran at temperature 0 and 4,000 tokens. One scored run per task. The resource rows below sum the recorded attempts. Success uses that scored run. DeepSeek and Sol had 69 attempts. GLM had 70, because one task was retried. [DeepSeek run rows](runs.jsonl) · [Sol and GLM resource table](https://github.com/HahaBill/loopy/blob/a0a6687aa2aed805e9114110f2374af1c09fb6af/results/pilot/stage3/teacher_solo_summary.json)

| Across the same 69 tasks | DeepSeek-V4.1-Flash | GPT-6.2 Sol | GLM-5.3-Flash |
|---|---:|---:|---:|
| Passed | 64 | 68 | 65 |
| Version 1 | 20/23 | 23/23 | 23/23 |
| Versions 2 and 3 | 44/46 | 45/46 | 42/46 |
| Difficulty 1 | 25/27 | 27/27 | 27/27 |
| Difficulty 2 | 18/18 | 18/18 | 18/18 |
| Difficulty 3 | 21/24 | 23/24 | 20/24 |
| Requests | 1,257 | 838 | 1,283 |
| Steps | 1,188 | 769 | 1,213 |
| Mean steps per task | 17.22 | 11.14 | 17.58 |
| Sum of task wall time | 2,412.8 s | 1,837.39 s | 4,429.78 s |
| Mean task wall time | 34.97 s | 26.63 s | 64.20 s |
| Input tokens | 9,496,919 | 5,021,006 | 9,532,515 |
| Output tokens | 196,233 | 61,993 | 195,055 |
| List-price spend on the solo rows | $3.084554 | $10.661942 | $1.527405 |
| Mean list price per task | $0.044704 | $0.154521 | $0.022136 |

DeepSeek's input and step counts sit next to GLM's. Its wall time sits between GLM and Sol. Its list price per task is about twice GLM and about three and a half times smaller than Sol. Of DeepSeek's input tokens, 8,749,696 (92.1%) were cached. Sol cached 86.5% of its inputs, and the Sol report's usage-based estimate with the cached rate is $2.406738, about $0.0349 a task. DeepSeek's config does not apply a cached discount.

Both Sol and GLM passed every task DeepSeek missed. Sol's only miss on these 69 is `90adc3f_2`, which DeepSeek passed. GLM's four misses are `0de03ea_2`, `0de03ea_3`, `2c544f9_3`, and `986aa4e_3`, and DeepSeek passed all four. So 59 tasks were passed by all three teachers. DeepSeek added no pass that the other two both missed.

DeepSeek's five failures:

| Task | Difficulty | Steps | Stop | Failure | Checker | List price | Forecast of failure |
|---|---:|---:|---|---|---:|---:|---:|
| `042a9fc_1` | 3 | 50 | max steps | bug | 4/5 | $0.238040 | 0.15 |
| `0de03ea_1` | 3 | 12 | completed | quality | 4/5 | $0.025497 | 0.10 |
| `7847649_1` | 1 | 11 | completed | quality | 1/2 | $0.013504 | 0.10 |
| `7847649_3` | 1 | 9 | completed | quality | 1/2 | $0.011314 | 0.05 |
| `986aa4e_2` | 3 | 50 | max steps | bug | 5/10 | $0.189112 | 0.10 |

The protocol, written before this run, said DeepSeek had failed version 1 of `0de03ea` and `7847649` in stage 1, and might fail them again. It did. `042a9fc_1` is an additional version-1 failure in this run. Two of the five failures are bug-level (the run hit the step cap). Three are quality-level (the run finished and the checker still failed).

## What got built

Functions, one shared function per family, checked on version 1:

| Outcome | Families |
|---|---|
| Validated | 18 |
| Teacher failed version 1, so no build | 3 (`042a9fc`, `0de03ea`, `7847649`) |
| Reply cut off before a whole function | 1 (`a30375d`, $0.3057) |
| Built, then failed the check | 1 (`986aa4e`: the function called `complete_task`, $0.1015) |

Notes, one per student and family, kept only when that student then passes version 1 with the note:

| Student | Validated | Failed the check | Cut off | Skipped, student passed version 1 | Skipped, teacher failed version 1 |
|---|---:|---:|---:|---:|---:|
| GPT-OSS-120B | 4 | 15 | 0 | 1 | 3 |
| Gemma-3-27B | 8 | 7 | 0 | 5 | 3 |
| MiniMax-M3.1-Flash | 12 | 3 | 1 | 5 | 2 |
| Nemotron-3-Super-120B | 8 | 1 | 0 | 13 | 1 |
| **Total** | **32** | **26** | **1** | **24** | **9** |

GPT-OSS received a usable note in 4 families and failed the check in 15. That is why its note fixed 1 of 41 held-out failures. MiniMax received a usable note in 12 families, the most of the four, and its note fixed 14 failures. Function builds cost $0.865164 in total. Note builds cost $5.705281. [Build records](teach.jsonl)

## What each student run cost

These are the scored runs in this folder, including the reused solo runs that the analysis carries along. Mean cost is list price. Median steps are the agent's steps. [Analysis, `cost_and_steps_by_arm`](analysis_stage3.json)

| Student | Arm | Runs | Passed | Mean cost | Median steps |
|---|---|---:|---:|---:|---:|
| GPT-OSS-120B | alone | 69 | 4 | $0.01222 | 13 |
| GPT-OSS-120B | checked note | 8 | 1 | $0.01654 | 11.5 |
| GPT-OSS-120B | function | 36 | 30 | $0.0015 | 2 |
| GPT-OSS-120B | generic note | 35 | 2 | $0.01689 | 13 |
| Gemma-3-27B | alone | 69 | 10 | $0.010487 | 14 |
| Gemma-3-27B | checked note | 16 | 4 | $0.009614 | 12 |
| Gemma-3-27B | function | 36 | 28 | $0.003 | 2 |
| Gemma-3-27B | generic note | 29 | 3 | $0.009707 | 13 |
| MiniMax-M3.1-Flash | alone | 69 | 16 | $0.067566 | 26 |
| MiniMax-M3.1-Flash | checked note | 24 | 16 | $0.040164 | 16 |
| MiniMax-M3.1-Flash | function | 36 | 26 | $0.055139 | 19 |
| MiniMax-M3.1-Flash | generic note | 30 | 10 | $0.10305 | 31.5 |
| Nemotron-3-Super-120B | alone | 69 | 39 | $0.048443 | 15 |
| Nemotron-3-Super-120B | checked note | 16 | 9 | $0.056803 | 19.5 |
| Nemotron-3-Super-120B | function | 36 | 26 | $0.035469 | 7.5 |
| Nemotron-3-Super-120B | generic note | 14 | 2 | $0.062985 | 19 |

With a DeepSeek function, GPT-OSS and Gemma finish in a median of 2 steps and pass 30 of 36 and 28 of 36 runs. MiniMax's function runs still take a median of 19 steps. The pass counts in this table include version 1 and tasks the student could already solve, so they are larger than the "failures fixed" counts above.

Sol's students ran 184 function trials, 46 per student, and passed 23, 27, 27, and 32 of them. DeepSeek's students ran 144 function trials, 36 per student, and passed 30, 28, 26, and 26. Sol ran ten more trials per student because it shipped five more functions. Those extra families are ones DeepSeek did not validate, so the two pass rates are not a paired comparison.

## Run scope and spend

Harsh Kumar ran this stage on December 3, 2026, from 6:01 p.m. to 11:05 p.m. ET, on commit `521d1bf`. The config is `experiments/stage3b/config.json`, hash `51239ba1`. Prices were read from Nebius on December 2: $0.30 per million input tokens and $1.20 per million output tokens for the teacher. The four students are unchanged from part A: GPT-OSS-120B, Gemma-3-27B, MiniMax-M3.1-Flash, and Nemotron-3-Super-120B, all on Nebius, temperature 0, seed 123.

The file has 385 runs and no redo. Of those, 69 are the teacher alone, 64 are checked notes (32 notes, two held-out versions), 144 are functions (18 functions, four students, two versions), and 108 are generic notes. The calibration check after the first three teacher runs passed: mean cost $0.1264, projected further spend $22.60, and $23.62 left under the stop. No teacher reply in that check was cut off by the output limit. The first three tasks include `042a9fc_1`, which hit 50 steps and cost $0.238, so the projection sat well above the eventual mean of $0.045. [Calibration](calibration.json) · [Run log](../../../LOG.md)

List-price spend on the stage 3b ledger is **$20.083671**, plus **$0.000562** for the five setup pings. The analysis splits the $20.08 into $13.513285 on run rows and $6.570445 on builds. The protocol's estimate was $20 to $25, with a hard stop of $40 on the shared Nebius account. The run finished inside both.

Sol's stage 3 ledger was $34.52 at list prices ($18.36 on Nebius and $16.16 on OpenAI), and about $24.20 after the cached-input rate. GLM's teaching runs are the earlier stage 1 and part A runs; this file does not restate their full ledger.

## Predictions written on December 2

The protocol stated these before any stage 3b run.

| Prediction | Result |
|---|---|
| DeepSeek passes 62 to 69 of the 69 tasks alone. | Met. It passed 64. |
| FUNCTION IS THE BETTER BUY, and the note is cheaper in under 20% of pairs. | The label is met. The "under 20%" part is not: the note was cheaper in 24.1% of pairs. Sol missed the same forecast (33.8% against under 20%). |
| Over ten uses the function saves a larger share of the rent than GLM's 21%. | Missed. The function saved 10.1%. |
| Accuracy: CATCHES UP. | Missed. The label is UNDECIDED. Sol's label was also UNDECIDED. |

## What the three teachers say together

The cost label does not move when the teacher changes or when the rent goes from about $0.022 (GLM) to $0.045 (DeepSeek) to $0.155 (Sol, list price). Compile first, and keep the note as the fallback, at every price tried here.

The accuracy label does move, and it moves for both new teachers. GLM's "the stronger student gets more from a note" result did not come back with DeepSeek or with Sol. The protocol's rule for this stage was: a difference that shows up only with Sol is about price; a difference that shows up with both new teachers is about which model wrote the help. The accuracy result is the second kind.

The function-fix counts are a third pattern. GLM fixed 99 of 122 failures, DeepSeek 74, Sol 63. Price and solo pass rate both increase from GLM to DeepSeek to Sol. Function fixes do not. On these families, the cheapest teacher wrote the functions that fixed the most failures.

## How the three teachers wrote

The three teachers were given the same instructions. A function must be one `workflow(apis, ...)` with a parameter for every value that can change, no `complete_task` inside it, and a docstring. A note must be at most 12 lines, must name the first step where the student went wrong, must say whether that miss was procedural or a capability miss, and must not include the full solution or values that fit only this version. [Compile prompt](../../../src/loopy/skills/compile.py) · [Note prompt](../../../src/loopy/skills/coach.py)

The text they wrote is not in git. A function and a note quote the AppWorld task, so they stay in `raw_large/`, which git ignores. GLM's 23 functions are in `results/pilot/functions_encrypted/glm-5.3-flash_stage1.tar.gz.enc`. The password is not in the repository. Sol's functions were not added as an archive. DeepSeek's functions and every teacher's notes are only in the `raw_large/skills/` folders on the machines that ran them. A line-by-line diff needs those folders, opened locally. What follows is the difference the build records do hold.

### Functions: how much they wrote

Output tokens on the final build record, summed over the attempts in that record. A short number is a short reply. It is not a count of lines in the saved file.

| | DeepSeek | Sol | GLM |
|---|---:|---:|---:|
| Validated functions | 18 of 23 | 23 of 23 | 23 of 23 |
| Validated on the first reply | 9 of 18 | 13 of 23 | 11 of 23 |
| Output tokens, median | 9,967 | 1,314 | 31,785 |
| Output tokens, shortest to longest | 2,260 to 75,303 | 427 to 6,419 | 1,908 to 308,806 |
| Mean attempts on a validated function | 1.67 | 1.52 | 1.87 |

Sol writes a short function and usually finishes it in one or two tries. GLM writes a long one. DeepSeek sits between them when the function validates, and it is the only one of the three that failed to deliver a function on a family the other two finished.

The families where the length gap is largest:

| Family | DeepSeek | Sol | GLM |
|---|---|---|---|
| `a30375d` | Cut off. One reply, 248,283 output tokens, no whole function. | Built on the first reply, 603 tokens. | Built on the third attempt, 36,649 tokens. |
| `13547f5` | Built on the third attempt, 75,303 tokens. | Built on the first reply, 427 tokens. | Built on the first reply, 3,873 tokens. |
| `986aa4e` | Three attempts, 69,212 tokens, then rejected: the function called `complete_task`. | Built on the second attempt, 4,217 tokens. | Built on the second attempt, 120,785 tokens. |
| `042a9fc` | No function. The teacher failed version 1. | Built on the second attempt, 2,911 tokens. | Built on the third attempt, 308,806 tokens. |
| `f861c32` | Built on the first reply, 10,847 tokens. | Built on the second attempt, 3,383 tokens. | Built on the second attempt, 158,997 tokens. |

Sol's working style is to compress the solution into a small function. GLM's is to keep writing. DeepSeek sometimes does the same and runs past the output limit (`a30375d`) or breaks the format rule (`986aa4e`). [DeepSeek build records](teach.jsonl) · [Sol build records](https://github.com/HahaBill/loopy/blob/a0a6687aa2aed805e9114110f2374af1c09fb6af/results/pilot/stage3/teach.jsonl) · [GLM build records](../stage1/teach.jsonl)

### Notes: where they said the student went wrong

The note text is not in the build record. The record does keep the teacher's diagnosis: the step number of the student's first wrong step, and whether the miss was procedural (wrong steps or wrong order) or a capability miss (right steps, broken code).

On the notes that validated, for the four students:

| | DeepSeek | Sol | GLM |
|---|---:|---:|---:|
| Validated notes | 32 | 33 | 43 |
| Called the miss procedural | 24 | 28 | 34 |
| Called the miss a capability miss | 8 | 5 | 9 |
| First wrong step, median | 4 | 4 | 7 |
| First wrong step, mean | 7.31 | 3.94 | 8.65 |

All three mostly say the student took a wrong step, not that the student was unable to carry out a right one. On the 59 student–family pairs that all three tried, they agreed on that label 46 times.

They do not agree on where the run first went wrong. Of the 21 notes all three validated, they named the same step 6 times. The median gap between the earliest and latest step they named is 5. Sol points earlier. GLM points later. DeepSeek's median matches Sol's, and its mean is pulled up by late steps that match GLM.

Five validated notes where DeepSeek and GLM named the same step and Sol named an earlier one:

| Student | Family | DeepSeek | Sol | GLM | Label DeepSeek / Sol / GLM |
|---|---|---:|---:|---:|---|
| Nemotron | `2c544f9` | 13 | 2 | 13 | procedural / procedural / procedural |
| Nemotron | `b6d1104` | 16 | 8 | 16 | procedural / procedural / procedural |
| MiniMax | `3aa1a22` | 10 | 7 | 10 | capability / procedural / capability |
| MiniMax | `5a83b05` | 12 | 6 | 12 | procedural / procedural / procedural |
| GPT-OSS | `552869a` | 4 | 3 | 4 | procedural / procedural / procedural |

Sol's note strategy is to treat an early step as the fork. DeepSeek and GLM more often let the student run further before they call a step the first mistake. That is a difference in the diagnosis. It is not yet a difference in the sentences of the note, which are not in this checkout.

## Limits

The 23 families were chosen because GLM had already built a working function on version 1. That selection favors GLM's functions. A ranking of teachers would need families that were not picked that way.

One run per task and arm. One middle student, so the accuracy interval is wide. DeepSeek, GLM, and Sol all pass most of these 69 tasks alone (64, 65, and 68), so a higher solo pass rate here is a few tasks, not a different kind of teacher. The students' solo runs are reused from stage 1 and part A. Temperature 0 makes that close to a rerun. DeepSeek and the students share Nebius. Sol's students also ran on Nebius, while Sol itself ran on OpenAI. Fourteen of the 122 failures were never attempted under a DeepSeek skill, because the teacher failed version 1, so the generic-note comparison covers 108 DeepSeek trials and 122 trials for the other two teachers.
