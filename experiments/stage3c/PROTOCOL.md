# Stage 3c: Qwen3.8-27B as the teacher, the same students

**DRAFT, not approved. Drafted Dec 5, 2026 for Bill and Alfredo to review, before any stage 3c run. To be run by Harsh
Kumar on his own Nebius account.** Bill suggested a Qwen teacher on Dec 5. Stage 1, part A, part B, stage 3, stage 3b
and their protocols are not changed by anything here, and their rows are read, never written.

## What it is

Stage 3 (`experiments/stage3/PROTOCOL.md`) with one change: the teacher is **Qwen3.8-27B** instead of GPT-6.2 Sol.
Everything else is stage 3's, word for word: the same 23 scenarios, the same four students (gpt-oss-120b,
Gemma-3-27B, MiniMax-M3.1-Flash, Nemotron-3-Super-120B) with their solo runs reused, the same arms, the same measures and
labels, the same calibration stop, and the same code (`experiments/stage3/stage3.py` and `run_stage3.sh`, pointed at
`experiments/stage3c/config.json`).

## Why this teacher

The Qwen asked for (Qwen4-35B-A3B) is not offered by Nebius, and Qwen3-235B was withdrawn on Nov 27. Qwen3.8-27B is the
only Qwen model on Nebius strong enough to teach. It adds a fourth rung to the price ladder, between DeepSeek and Sol:

| Teacher | Rent per task, list price | Solo on these tasks |
|---|---|---|
| GLM-5.3-Flash (stage 1, part A) | $0.022 | 65 of 69 |
| DeepSeek-V4.1-Flash (stage 3b) | $0.045 | 64 of 69 |
| **Qwen3.8-27B (this stage)** | about $0.10 (its stage 1 solo runs, as a student) | 84 of 100 solo runs in stage 1 |
| GPT-6.2 Sol (stage 3) | $0.155 | 68 of 69 |

It is also a third open model family as teacher (after Zhipu and DeepSeek).

## Deviations

None planned. Qwen3.8-27B takes temperature 0, seed 123 and a 4,000-token output limit, the settings of stage 1, where
it ran as a student and was never cut by the output limit (90 of 91 runs completed, 1 stopped at its cost cap).
It has never been a teacher here, so how well it writes functions and notes is untested.

**Prices checked Dec 5, 2026** on Nebius (public endpoint, base): $0.45 in, $0.10 cached in, $3.00 out, the same as stage 1.

## Two things it cannot have

- **Scenarios it fails alone have no function and no note from it,** as in stage 3b, so fewer units may count.
- **The teacher and the students share one provider,** so they share one stop: $65 on Nebius from a ledger of $79.10,
  with new requests stopping $1 before it. (First $40, copied from 3b. The calibration check stopped the run on Dec 5 at
  $0.226 a teacher run, list price; the team agreed to raise it to $65. About 85% of the input is cached, so the bill is
  about 40% of list.) The calibration check after the teacher's first 3 runs keeps $15 aside for
  the students.

## Money

Rough estimate from stage 3b's costs, not a protocol number: the teacher's 69 solo runs about $7, its function and note
builds about $10 to $14 (its output costs 2.5 times DeepSeek's), the students' runs with its help about $13 to $15.
About $30 to $35 in all by this estimate; the calibration runs projected about $41 at list price (about $16 to $18
billed). Hard stop $65.

## Predictions, written before the run

**To be written by Bill or Alfredo before the run.** (Harsh has seen stage 3b's result, so he should not write them.)

- Qwen3.8-27B passes __ to __ of the 69 tasks alone.
- Primary (cost question at 10 uses): __
- Share of renting cost the function saves over 10 uses, compared with GLM (21%), DeepSeek (10%) and Sol (35%): __
- Accuracy label: __

## What each result means

- **The same labels as with Sol (a teacher of about the same price band):** __
- **The same labels as with GLM and DeepSeek:** __
- **Labels unlike all three:** __

## Limits

One run per task and arm. One middle student. Qwen3.8-27B was measured solo as a student, not as a teacher, so its
function and note quality is unknown before the run.
