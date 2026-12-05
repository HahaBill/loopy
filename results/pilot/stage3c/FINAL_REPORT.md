# Stage 3c results — Qwen3.8-27B as an AppWorld teacher

**Functions are the better buy with Qwen, as they were with GLM-5.3-Flash, DeepSeek-V4.1-Flash, and GPT-6.2 Sol.** At list prices, a note was cheaper than a function over ten uses in 22 of 58 student–family pairs (37.9%). The 95% interval is 32.7% to 43.9%, entirely below 50%, so the preset rule labels the result **FUNCTION IS THE BETTER BUY**. The same label holds at the cached-input price (21 of 58, 36.2%, interval 30.4% to 42.4%). [Final analysis](analysis_stage3.json)

That label compares the note with the function. It does not say the function beats renting. At list price, over ten uses, the function saves 27.5% of the cost of renting Qwen, and the note saves 0.4%. At the price Nebius bills for cached input, both cost more than renting: the function 27.8% more, the note 38.6% more. About 89.1% of Qwen's input tokens were cached. Sol shows the same split. GLM and DeepSeek were scored at list price only.

Qwen solved the fewest tasks alone of the four teachers: **61 of 69**. Sol solved 68, GLM 65, DeepSeek 64. The note-accuracy label is **UNDECIDED** (D_A 0.174, 95% interval −0.176 to 0.465). DeepSeek and Sol are UNDECIDED on the same rule. GLM is the only CATCHES UP.

| Outcome on the 23 families | Qwen3.8-27B | DeepSeek-V4.1-Flash | GPT-6.2 Sol | GLM-5.3-Flash |
|---|---:|---:|---:|---:|
| Teacher solved the task alone | 61/69 | 64/69 | 68/69 | 65/69 |
| Teacher solved version 1 | 20/23 | 20/23 | 23/23 | 23/23 |
| List price per task, teacher alone | $0.0923 | $0.0447 | $0.1545 | $0.0221 |
| Student failures fixed by functions | 72/122 | 74/122 | 63/122 | 99/122 |
| Student failures fixed by validated notes | 38/122 | 26/122 | 29/122 | 37/122 |
| Student failures fixed by the generic note | 18/122 | 17/122 | 19/122 | 15/122 |
| Ten-use label, list price | FUNCTION IS THE BETTER BUY | FUNCTION IS THE BETTER BUY | FUNCTION IS THE BETTER BUY | FUNCTION IS THE BETTER BUY |
| Note-accuracy label | UNDECIDED | UNDECIDED | UNDECIDED | CATCHES UP |

Each fix counts a held-out version (2 or 3) that the student had already failed alone, in a family where the student had also failed version 1 alone. There are 122 such failures: 41 for GPT-OSS-120B, 33 for Gemma-3-27B, 34 for MiniMax-M3.1-Flash, and 14 for Nemotron-3-Super-120B. Sol and GLM passed every version 1, so all 122 were eligible. Qwen failed version 1 on three families, so 13 of the 122 never received a Qwen note, function, or generic note. Those 13 count as unfixed. DeepSeek failed version 1 on three families as well, and 14 of its 122 count as unfixed. [Protocol](../../../experiments/stage3c/PROTOCOL.md) · [Qwen analysis](analysis_stage3.json) · [DeepSeek analysis](../stage3b/analysis_stage3.json) · [Sol analysis](https://github.com/HahaBill/loopy/blob/a0a6687aa2aed805e9114110f2374af1c09fb6af/results/pilot/stage3/analysis_stage3.json) · [GLM block inside the Qwen analysis](analysis_stage3.json)

## What ten uses cost

The cost question is the one fixed before the run. For each student and family, charge the build (failed builds included) plus ten uses. One use is a student run with the skill, plus a teacher call when the skill still fails. A failed build rents the teacher on every use. Each student is charged the full cost of the shared function. Only families the teacher could solve enter the comparison. The primary number is the share of pairs where the note costs less than the function at ten uses. The label is FUNCTION IS THE BETTER BUY when the whole 95% interval is below 50%. Intervals resample the 23 families 10,000 times with seed 123. [Stage 3 protocol](../../../experiments/stage3/PROTOCOL.md)

| Teacher and pricing | Pairs where the note costs less | 95% interval | Function vs. renting the teacher | Note vs. renting the teacher |
|---|---:|---:|---:|---:|
| Qwen, list price | 22/58 (37.9%) | 32.7–43.9% | 27.5% less | 0.4% less |
| Qwen, cached-input price | 21/58 (36.2%) | 30.4–42.4% | 27.8% more | 38.6% more |
| DeepSeek, list price | 14/58 (24.1%) | 11.8–37.7% | 10.1% less | 31.2% more |
| Sol, list price | 22/65 (33.8%) | 23.3–44.9% | 34.7% less | 1.5% less |
| Sol, cached-input price | 21/65 (32.3%) | 20.9–44.1% | 24.3% more | 54.7% more |
| GLM, list price | 6/61 (9.8%) | 3.4–17.2% | 20.7% less | 99.4% more |

Every interval sits below 50%. The function is the better of the two skills at every price on this ladder. DeepSeek's config has no cached rate, so its billed block equals its list-price block. GLM is the reference block inside the analysis, and that block is list price only.

Qwen's rent sits on the ladder the protocol expected: about $0.092 a task, between DeepSeek ($0.045) and Sol ($0.155), and about four times GLM ($0.022). Its function saves a larger share of that rent than GLM's function or DeepSeek's (27.5%, against 20.7% and 10.1%), and a smaller share than Sol's (34.7%). It fixes fewer failures than GLM (72 against 99) and about as many as DeepSeek (74). The avoided rentals are expensive enough that the share still comes out high. Once cached input is priced at $0.10 per million tokens instead of $0.45, a direct Qwen call is cheaper in aggregate than either skill. Sol's cached block does the same thing.

How the Qwen bill moves with the number of repeats, list price. A negative share means the skill costs more than renting.

| Uses | Pairs where the note costs less | Function vs. renting | Note vs. renting |
|---|---:|---:|---:|
| 1 | 32/58 (55.2%) | 115.4% more | 104.5% more |
| 3 | 28/58 (48.3%) | 9.6% more | 26.8% more |
| 10 | 22/58 (37.9%) | 27.5% less | 0.4% less |
| 30 | 20/58 (34.5%) | 38.0% less | 8.2% less |

At the cached price the function is still 1.0% more expensive than renting at 30 uses, and the note is 19.5% more expensive. The crossover that shows up at list price between 3 and 10 uses does not show up in the billed block.

How many pairs ever pay back the build, and the median uses to get there, among the pairs where the form does pay back:

| Teacher, list price | Note pays back | Median uses, note | Function pays back | Median uses, function |
|---|---:|---:|---:|---:|
| Qwen | 21/58 | 1.51 | 41/58 | 2.51 |
| DeepSeek | 9/58 | 4.58 | 36/58 | 0.45 |
| Sol | 21/65 | 0.78 | 40/65 | 0.29 |
| GLM | 9/61 | 6.39 | 44/61 | 1.81 |

A Qwen note pays back in about one and a half uses on the pairs that pay back, close to Sol and well short of DeepSeek's five and GLM's six. A Qwen function takes longer than the other three functions: a median of 2.51 uses, against 0.29 for Sol, 0.45 for DeepSeek, and 1.81 for GLM. More of Qwen's pairs do pay the function back (41 of 58) than DeepSeek's (36 of 58).

At the cached price, 17 of 58 Qwen notes pay back (median 5.40 uses) and 37 of 58 functions pay back (median 5.46 uses). The aggregate over all 58 pairs still favors renting, because the pairs that never pay back are charged a Qwen rental on every miss.

The same function-versus-note label holds for the three weaker students alone. For Nemotron alone the interval is too wide to call, for every teacher:

| Slice, list price | Qwen | DeepSeek | Sol | GLM |
|---|---|---|---|---|
| Three weaker students | FUNCTION IS THE BETTER BUY, 19/50 (38.0%), interval 29.1–47.2%. Function saves 35.9% of the rent. | FUNCTION IS THE BETTER BUY, 11/50 (22.0%), interval 11.1–34.5%. Function saves 12.1%. | FUNCTION IS THE BETTER BUY, 17/58 (29.3%), interval 18.6–41.1%. Function saves 31.6%. | FUNCTION IS THE BETTER BUY, 5/54 (9.3%), interval 2.1–17.2%. Function saves 15.3%. |
| Nemotron only | UNDECIDED, 3/8 (37.5%), interval 0–75%. Function costs 14.2% more than renting. | UNDECIDED, 3/8 (37.5%), interval 0–75%. Function saves 2.9%. | UNDECIDED, 5/7 (71.4%), interval 33.3–100%. Function saves 49.2%. | UNDECIDED, 1/7 (14.3%), interval 0–50%. Function saves 52.2%. |

Nemotron is the one place a Qwen function loses to renting even at list price.

## Which tasks the students solved with help

Qwen solved **61 of 69 tasks** alone. It built a validated function in **18 of 23** families. DeepSeek also built 18. Sol and GLM each built 23. Qwen kept a note that passed the student's own version-1 check in **34 of 61** checks it actually ran (34 built, 27 failed the check, 24 skipped because the student had passed version 1, 7 skipped because Qwen had failed version 1). Sol kept 33 of 68. DeepSeek kept 32 of 59.

The table counts previously failed held-out tasks that the student then passed. If no skill was built, that method scores zero on that failure. The generic note is the same general advice in every teacher experiment. It was re-run, so the counts are not identical. Qwen's generic arm was not run on the 13 failures in the three families where Qwen failed version 1.

| Student | Eligible failures | Notes (Qwen / DeepSeek / Sol / GLM) | Functions (Qwen / DeepSeek / Sol / GLM) | Generic note (Qwen / DeepSeek / Sol / GLM) |
|---|---:|---:|---:|---:|
| GPT-OSS-120B | 41 | 2 / 1 / 4 / 2 | 26 / 27 / 21 / 33 | 4 / 2 / 1 / 1 |
| Gemma-3-27B | 33 | 9 / 4 / 9 / 9 | 19 / 19 / 20 / 24 | 2 / 3 / 4 / 2 |
| MiniMax-M3.1-Flash | 34 | 20 / 14 / 10 / 16 | 23 / 21 / 17 / 30 | 9 / 10 / 14 / 9 |
| Nemotron-3-Super-120B | 14 | 7 / 7 / 6 / 10 | 4 / 7 / 5 / 12 | 3 / 2 / 0 / 3 |
| **Total** | **122** | **38 / 26 / 29 / 37** | **72 / 74 / 63 / 99** | **18 / 17 / 19 / 15** |

GLM's functions fixed the most failures for every student. Qwen's functions sit next to DeepSeek's: one fewer for GPT-OSS (26 against 27), the same for Gemma (19), two more for MiniMax (23 against 21), and three fewer for Nemotron (4 against 7). Sol's functions fixed fewer than Qwen's for GPT-OSS and MiniMax, one more for Gemma, and one more for Nemotron.

Qwen's notes fixed more of the 122 failures than any of the other three teachers (38, against 37, 29, and 26), even with 13 failures that never received a note. MiniMax is the reason. Its Qwen note fixed 20 of 34, against 16 for GLM, 14 for DeepSeek, and 10 for Sol. The generic note on that same arm fixed 9 of 34, so the checked note is ahead of generic advice for MiniMax, and the gap is larger than it was for GLM (16 against 9) or DeepSeek (14 against 10). GPT-OSS is the other end: a usable note in 3 families, and 2 of 41 held-out failures fixed. Gemma's Qwen note tied Sol and GLM at 9. Nemotron's note fixed 7 of 14, the same count as DeepSeek, one more than Sol, three fewer than GLM.

On the 109 failures where Qwen did pass version 1, the rates are 72/109 for functions (66.1%), 38/109 for notes (34.9%), and 18/109 for the generic note (16.5%). DeepSeek's rates on its 108 are 68.5%, 24.1%, and 15.7%. Sol's function rate on its full 122 is 51.6%. GLM's is 81.1%.

Help can also spoil a success. Among held-out tasks the student had passed alone, and for which a skill existed:

| Teacher | Broken by a function | Broken by a note |
|---|---:|---:|
| Qwen | 5 of 32 | 6 of 10 |
| DeepSeek | 6 of 29 | 2 of 6 |
| Sol | 12 of 45 | 4 of 10 |
| GLM | 4 of 45 | 2 of 9 |

Per student, Qwen functions broke 0 of 3 GPT-OSS successes, 1 of 3 Gemma, 2 of 7 MiniMax, and 2 of 19 Nemotron. Qwen notes broke 2 of 2 GPT-OSS successes, 0 of 1 Gemma, 0 of 1 MiniMax, and 4 of 6 Nemotron. The note denominators are small. Four of six is the highest note-harm rate on Nemotron among these four teachers.

## The note and the stronger student

The secondary question asks whether Nemotron's note fix rate exceeds the three weaker students' rate by enough that the 95% interval stays above zero. The result can be quoted as the thesis only when the same is true after subtracting each group's generic-note rate. Clusters are the 23 families. The bootstrap is 10,000 resamples, seed 123. Rates below use the note-eligible failures, so Qwen's weaker-student denominator is 95 and DeepSeek's is 94. Nemotron's 14 failures all sit in families every teacher passed on version 1, so its denominator is 14 for all four.

| | Qwen | DeepSeek | Sol | GLM |
|---|---|---|---|---|
| Nemotron, note | 7/14 (50%) | 7/14 (50%) | 6/14 (42.9%) | 10/14 (71.4%) |
| Weaker three, note | 31/95 (32.6%) | 19/94 (20.2%) | 23/108 (21.3%) | 27/108 (25.0%) |
| Difference | +17.4 points | +29.8 points | +21.6 points | +46.4 points |
| 95% interval | −17.6 to +46.5 | −6.2 to +60.5 | −8.2 to +50.1 | +13.7 to +72.1 |
| Difference net of the generic note | +11.7 points | +31.5 points | +39.2 points | +36.1 points |
| 95% interval, net | −35.7 to +48.7 | −15.1 to +75.5 | +9.4 to +67.5 | +2.2 to +68.1 |
| Label | UNDECIDED | UNDECIDED | UNDECIDED | CATCHES UP |

GLM is the only teacher whose interval on the raw difference stays above zero, and the only one whose net interval does too. Qwen's point estimate points the same way, and the interval includes zero on both the raw difference and the net. The sample is one middle student and 14 tasks.

On functions the gap runs the other way, and for Qwen the interval stays away from zero. The weaker students passed 68 of 95 function trials (71.6%) and Nemotron passed 4 of 14 (28.6%). The difference, Nemotron minus the weaker three, is −43.0 points, and the 95% interval is −67.7 to −18.3. DeepSeek's function gap is −21.3 points with an interval that includes zero (−58.0 to +11.7). Sol's is −18.0 points, interval −48.1 to +12.2. GLM's function rate is high in both groups (80.6% and 85.7%), and its interval includes zero. The accuracy label does not change, because that label is defined on the note gap. The function result is separate: with a Qwen function, the weaker students' fix rate is higher than Nemotron's by enough that the interval stays negative.

## The teacher alone

Qwen3.8-27B (`Qwen/Qwen3.8-27B`) ran all 69 tasks on Nebius at temperature 0, seed 123, and a 4,000-token output limit. That is the stage 1 setting. One scored run per task, and no retries. Sol ran at OpenAI's default temperature, with reasoning and a 16,000-token output limit. DeepSeek and GLM ran at temperature 0 and 4,000 tokens. The resource rows sum the recorded attempts. Success uses the scored run. Qwen, DeepSeek, and Sol had 69 attempts. GLM had 70, because one task was retried. [Qwen run rows](runs.jsonl) · [DeepSeek run rows](../stage3b/runs.jsonl) · [Sol and GLM resource table](https://github.com/HahaBill/loopy/blob/a0a6687aa2aed805e9114110f2374af1c09fb6af/results/pilot/stage3/teacher_solo_summary.json)

| Across the same 69 tasks | Qwen3.8-27B | DeepSeek-V4.1-Flash | GPT-6.2 Sol | GLM-5.3-Flash |
|---|---:|---:|---:|---:|
| Passed | 61 | 64 | 68 | 65 |
| Version 1 | 20/23 | 20/23 | 23/23 | 23/23 |
| Versions 2 and 3 | 41/46 | 44/46 | 45/46 | 42/46 |
| Difficulty 1 | 24/27 | 25/27 | 27/27 | 27/27 |
| Difficulty 2 | 17/18 | 18/18 | 18/18 | 18/18 |
| Difficulty 3 | 20/24 | 21/24 | 23/24 | 20/24 |
| Requests | 1,386 | 1,257 | 838 | 1,283 |
| Steps | 1,317 | 1,188 | 769 | 1,213 |
| Mean steps per task | 19.09 | 17.22 | 11.14 | 17.58 |
| Sum of task wall time | 1,320.1 s | 2,412.8 s | 1,837.4 s | 4,429.8 s |
| Mean task wall time | 19.13 s | 34.97 s | 26.63 s | 64.20 s |
| Input tokens | 12,351,164 | 9,496,919 | 5,021,006 | 9,532,515 |
| Output tokens | 271,293 | 196,233 | 61,993 | 195,055 |
| Cached share of input | 89.1% | 92.1% | 86.5% | — |
| List-price spend on the solo rows | $6.371906 | $3.084554 | $10.661942 | $1.527405 |
| Mean list price per task | $0.092346 | $0.044704 | $0.154521 | $0.022136 |

Qwen takes the most steps and the most tokens, and it finishes the fastest. Mean wall time is 19.1 seconds, against 26.6 for Sol, 35.0 for DeepSeek, and 64.2 for GLM. Its output price is $3.00 per million tokens, against $1.20 for DeepSeek and a lower GLM rate, so the long replies are what put it at $0.092 a task. All 69 solo runs completed. None hit the 50-step cap, and none was cut by the 4,000-token output limit. All eight misses are quality failures: the run finished, and the checker still failed.

Fifty-five tasks were passed by all four teachers. Fourteen tasks were missed by at least one. No task was missed by three or by all four. Qwen's four misses that the other three all passed are `166f4ff_1`, `2c544f9_2`, `59fae45_2`, and `d194965_1`. Sol's only miss on these 69 is `90adc3f_2`, which Qwen passed. DeepSeek's misses that Qwen passed are `042a9fc_1`, `7847649_1`, and `986aa4e_2`. GLM's misses that Qwen passed are `2c544f9_3` and `986aa4e_3`.

The overlaps:

| Task | Qwen | DeepSeek | Sol | GLM |
|---|---|---|---|---|
| `0de03ea_1` | fail | fail | pass | pass |
| `0de03ea_2` | fail | pass | pass | fail |
| `0de03ea_3` | fail | pass | pass | fail |
| `7847649_3` | fail | fail | pass | pass |

`0de03ea` is the family nobody fully shares. Qwen failed all three versions, each time 4 of 5 checks, and so built no function and no note for it. DeepSeek failed version 1 only. GLM failed versions 2 and 3. Sol passed all three.

Qwen's eight failures. Forecast is the model's own probability that it would fail, logged before the run.

| Task | Difficulty | Steps | Stop | Failure | Checker | List price | Forecast of failure |
|---|---:|---:|---|---|---:|---:|---:|
| `0de03ea_1` | 3 | 13 | completed | quality | 4/5 | $0.049462 | 0.20 |
| `0de03ea_2` | 3 | 17 | completed | quality | 4/5 | $0.083929 | 0.20 |
| `0de03ea_3` | 3 | 12 | completed | quality | 4/5 | $0.055124 | 0.15 |
| `166f4ff_1` | 1 | 9 | completed | quality | 1/2 | $0.029507 | 0.05 |
| `2c544f9_2` | 3 | 26 | completed | quality | 5/6 | $0.125284 | 0.10 |
| `59fae45_2` | 1 | 13 | completed | quality | 5/6 | $0.044225 | 0.25 |
| `7847649_3` | 1 | 13 | completed | quality | 1/2 | $0.030685 | 0.15 |
| `d194965_1` | 2 | 24 | completed | quality | 5/6 | $0.106698 | 0.20 |

Every forecast on a miss is between 0.05 and 0.25. Two of the three version-1 misses (`166f4ff_1`, `d194965_1`) are families DeepSeek passed. `0de03ea_1` is the one version-1 miss DeepSeek shared. The protocol had named `0de03ea` as a family DeepSeek might fail again. Qwen failed the whole family.

## What got built

Functions, one shared function per family, checked on version 1:

| Outcome | Families |
|---|---|
| Validated | 18 |
| Teacher failed version 1, so no build | 3 (`0de03ea`, `166f4ff`, `d194965`) |
| Built, then failed the check | 2 (`7847649`, $0.0752; `3aa1a22`, $0.3603) |

Both failed checks ended the same way: the reply had no `CALL_FOR_THIS_TASK` block. DeepSeek's two non-validations were different (one reply cut off, one function that called `complete_task`). Sol and GLM validated a function in all 23 families.

Notes, one per student and family, kept only when that student then passes version 1 with the note:

| Student | Validated | Failed the check | Skipped, student passed version 1 | Skipped, teacher failed version 1 |
|---|---:|---:|---:|---:|
| GPT-OSS-120B | 3 | 16 | 1 | 3 |
| Gemma-3-27B | 9 | 7 | 5 | 2 |
| MiniMax-M3.1-Flash | 12 | 4 | 5 | 2 |
| Nemotron-3-Super-120B | 10 | 0 | 13 | 0 |
| **Total** | **34** | **27** | **24** | **7** |

GPT-OSS failed the check in 16 families and received a usable note in 3. That is why its note fixed 2 of 41 held-out failures. MiniMax received a usable note in 12 families, and its note fixed 20. Nemotron had already passed version 1 in 13 families, and all 10 of the notes Qwen wrote for it passed the check. Function builds cost $3.061913. Note builds cost $7.597919. [Build records](teach.jsonl)

## What each student run cost

These are the scored runs in this folder, including the reused solo runs that the analysis carries along. Mean cost is list price. Median steps are the agent's steps. [Analysis, `cost_and_steps_by_arm`](analysis_stage3.json)

| Student | Arm | Runs | Passed | Mean cost | Median steps |
|---|---|---:|---:|---:|---:|
| GPT-OSS-120B | alone | 69 | 4 | $0.01222 | 13 |
| GPT-OSS-120B | checked note | 6 | 2 | $0.012094 | 10.5 |
| GPT-OSS-120B | function | 36 | 30 | $0.001895 | 2 |
| GPT-OSS-120B | generic note | 35 | 4 | $0.011989 | 13 |
| Gemma-3-27B | alone | 69 | 10 | $0.010487 | 14 |
| Gemma-3-27B | checked note | 18 | 10 | $0.010895 | 11.5 |
| Gemma-3-27B | function | 36 | 26 | $0.002204 | 2 |
| Gemma-3-27B | generic note | 30 | 2 | $0.012048 | 14.5 |
| MiniMax-M3.1-Flash | alone | 69 | 16 | $0.067566 | 26 |
| MiniMax-M3.1-Flash | checked note | 24 | 21 | $0.029334 | 14 |
| MiniMax-M3.1-Flash | function | 36 | 29 | $0.036067 | 18.5 |
| MiniMax-M3.1-Flash | generic note | 30 | 9 | $0.107957 | 39.5 |
| Nemotron-3-Super-120B | alone | 69 | 39 | $0.048443 | 15 |
| Nemotron-3-Super-120B | checked note | 20 | 9 | $0.055661 | 18.5 |
| Nemotron-3-Super-120B | function | 36 | 26 | $0.026791 | 2.5 |
| Nemotron-3-Super-120B | generic note | 14 | 3 | $0.062334 | 21 |

With a Qwen function, GPT-OSS and Gemma finish in a median of 2 steps and pass 30 of 36 and 26 of 36 runs. Nemotron's median is 2.5 steps. MiniMax's function runs still take a median of 18.5 steps, and they pass 29 of 36. The pass counts in this table include version 1 and tasks the student could already solve, so they are larger than the "failures fixed" counts above.

The weak students' function pass rate on the note-eligible failures is 68 of 95 (71.6%). Their note pass rate on the same failures is 31 of 95 (32.6%).

## Run scope and spend

Harsh Kumar ran this stage on December 5, 2026, from 12:49 p.m. to 4:33 p.m. ET, on commit `f0c1d5d`. The config is `experiments/stage3c/config.json`, hash `12b159e3`. Prices were read from Nebius on December 5: $0.45 per million input tokens, $0.10 per million cached input tokens, and $3.00 per million output tokens. The four students are unchanged from part A: GPT-OSS-120B, Gemma-3-27B, MiniMax-M3.1-Flash, and Nemotron-3-Super-120B, all on Nebius, temperature 0, seed 123.

The file has 390 runs and no redo. Of those, 69 are the teacher alone, 68 are checked notes (34 notes, two held-out versions), 144 are functions (18 functions, four students, two versions), and 109 are generic notes. The calibration file records a passed check after the first three teacher runs: mean cost $0.2259, projected further spend $40.39, and $48.32 left under the stop. No teacher reply in that check was cut off by the output limit. [Calibration](calibration.json) · [Run log](../../../LOG.md)

List-price spend on the stage 3c ledger lines is **$26.420521**, plus **$0.000641** for 15 setup pings. The analysis splits the run into $15.760714 on run rows and $10.659832 on builds, which sum to $26.420546. The protocol's rough estimate was about $30 to $35, with a hard stop of $65 of new Nebius spend on top of a ledger that stood at $79.10. The run finished inside the raised stop.

Sol's stage 3 ledger was $34.52 at list prices, and about $24.20 after the cached-input rate. DeepSeek's stage 3b ledger was $20.08 at list prices. GLM's teaching runs are the earlier stage 1 and part A runs.

## What was not fixed before the run

The predictions section of `experiments/stage3c/PROTOCOL.md` is blank. It was left for Bill or Alfredo, because Harsh had already seen the stage 3b result. The run happened before anyone filled it in, so this stage has no pre-registered prediction to score.

The hard stop was raised during the run. It started at $40, copied from stage 3b. The calibration check stopped the run: Qwen's first tasks cost about $0.226 each at list price. The team agreed to raise the stop to $65. The committed calibration file is the check that passed after that raise. Both facts are in the protocol and in the config notes.

The model is the Qwen Nebius offered. Bill asked for Qwen4-35B-A3B. Nebius does not offer it, and Qwen3-235B was withdrawn on November 27, so the teacher is Qwen3.8-27B. In stage 1, as a student, that model passed 84 of 100 solo runs. This is its first run as a teacher.

## What the four teachers say together

The cost label does not move. Compile is the better of the two skills at every teacher and at both prices tried here, from GLM at $0.022 a task to Sol at $0.155.

Whether compile beats renting does move, and it moves with the cached discount. At list price, a Qwen function saves money by ten uses, as a GLM function, a DeepSeek function, and a Sol function do. At the cached bill, renting Qwen is cheaper than either skill over ten uses, and still cheaper at thirty. Sol's cached block reads the same way. A paper sentence that says "the function saves 27%" is the list-price number. The billed number is that the function costs 28% more than calling Qwen every time.

The accuracy label does not come back. GLM remains the only teacher whose notes reliably help Nemotron more than the three weaker students. Qwen, DeepSeek, and Sol are UNDECIDED on that rule. Qwen's notes did fix the most failures in total (38 of 122), and that count is MiniMax, not Nemotron.

Solo pass rate and function quality do not line up. Sol passed the most tasks alone and its functions fixed the fewest failures. GLM passed fewer than Sol and its functions fixed the most. Qwen passed the fewest and its functions fixed about as many as DeepSeek's, well short of GLM's. The cheap teacher still wrote the functions that repaired the most student failures.

One function result is new with Qwen. The weaker students' function fix rate exceeds Nemotron's by 43 points, and the 95% interval stays below zero. The protocol does not use that gap as the accuracy label. It is the first of these four teachers for which that interval excludes zero.
