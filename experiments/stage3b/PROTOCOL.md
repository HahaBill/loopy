# Stage 3b: DeepSeek-V4.1-Flash as the teacher, the same students

**Designed by Alfredo Frontera, Wed Dec 2, 2026, before any stage 3b run. To be run by Harsh Kumar on his own Nebius
account.** Bill suggested DeepSeek as a teacher on Nov 27. Stage 1, part A, part B, stage 3 and their protocols are not
changed by anything here, and their rows are read, never written.

## What it is

Stage 3 (`experiments/stage3/PROTOCOL.md`) with one change: the teacher is **DeepSeek-V4.1-Flash** instead of GPT-6.2
Sol. Everything else is stage 3's, word for word: the same 23 scenarios, the same four students (gpt-oss-120b,
Gemma-3-27B, MiniMax-M3.1-Flash, Nemotron-3-Super-120B) with their solo runs reused, the same arms, the same measures and
labels, the same calibration stop, and the same code (`experiments/stage3/stage3.py` and `run_stage3.sh`, pointed at
`experiments/stage3b/config.json`).

## Why this teacher

With three teachers the study has a price ladder at about the same strength:

| Teacher | Rent per task, list price | Solo on these 69 tasks |
|---|---|---|
| GLM-5.3-Flash (stage 1, part A) | $0.022 | 65 of 69 |
| DeepSeek-V4.1-Flash (this stage) | $0.040 (its stage 1 solo runs) | 66 of 69 in stage 1 |
| GPT-6.2 Sol (stage 3) | $0.155 (Bill's teacher runs) | 68 of 69 |

DeepSeek is a second open model family at nearly GLM-5.3-Flash's price. So it separates "a different teacher" from
"a dearer teacher": if a result changes with Sol but not with DeepSeek, the price did it; if it changes with both, the
teacher did.

## No deviations

DeepSeek-V4.1-Flash takes temperature 0 like every teacher before Sol. A request to a stand-in server on Dec 2 carried
temperature 0, seed 123 and an output limit of 4,000 tokens, the settings of stage 1. Unlike stage 3, nothing about the
teacher differs from the earlier runs. All five models answered a test request on Nebius that day, at the prices of
November.

## Two things it cannot have

- **DeepSeek failed 2 of the 23 version 1 tasks alone in stage 1** (0de03ea and 7847649). If it fails them again, those
  two scenarios have no function and no note from it, and fewer units count than in stage 3.
- **The teacher and the students share one provider,** so they share one stop: $40 on Nebius, with new requests
  stopping $1 before it. The calibration check after the teacher's first 3 runs keeps $15 aside for the students.

## Money

About $20 to $25 in all, from our own costs: the teacher's 69 solo runs about $3, its function and note builds about
$5, the students' runs with its help about $14. Hard stop $40.

## Predictions, written now

- DeepSeek passes 62 to 69 of the 69 tasks alone (66 in stage 1, at the same settings).
- **Primary: FUNCTION IS THE BETTER BUY,** with the note cheaper over 10 uses in under 20% of rows (chance about 80%).
  At twice GLM-5.3-Flash's rent, renting the failures a note leaves unfixed costs a little more, which helps the
  function.
- Over 10 uses the function saves a larger share of the renting cost than with GLM-5.3-Flash (21%), because renting
  costs more.
- Accuracy: CATCHES UP again (chance about 55%), with a wide interval because Nemotron is the only middle student.

## What each result means

- **The same labels as with GLM-5.3-Flash:** the findings hold for a second open-model teacher at about the same price.
  Taken with stage 3, any difference that shows up only with Sol is about price.
- **A different label:** the earlier results depend on which teacher wrote the help, not only on what it costs.

## Limits

One run per task and arm. One middle student. DeepSeek's solo pass rate is close to GLM-5.3-Flash's and Sol's, so this
stage cannot tell a stronger teacher from a dearer one.
