# Stage 3b: how to run it

> **Status.** Harsh Kumar ran this stage on Dec 3, 2026. The results are in
> [`results/pilot/stage3b/`](../../results/pilot/stage3b/FINAL_REPORT.md). This page is the hand-over note Alfredo
> wrote for him before the run, kept as it was. Stage 3c (Qwen3.8-27B as the teacher) was run the same way with
> `experiments/stage3c/config.json`.

I set this up so you can run it on your own machine with one command. It's stage 3 (the one Bill is running) with
DeepSeek-V4.1-Flash as the teacher instead of GPT-6.2 Sol. The design and the rules are in `PROTOCOL.md` next to this
file. Please read it first, because nothing in it should change once you start.

Everything runs on Nebius, so you only need a Nebius account, no OpenAI key. It should cost around $25, so put about
$30 on the account to be safe. If the balance ever runs out, top it up and run the same commands again: it picks up
where it stopped. Expect a few hours unattended.

## Once, before the first run

1. **Setup.** Follow "Experiments on AppWorld" in the main `README.md`: the `.venv` for the app, `.venv-appworld` for
   AppWorld, `appworld download data --root .`, then `.venv-appworld/bin/python experiments/appworld_env_check.py`. It
   must end with `ENV GATE PASSED`.
2. **Key.** Copy `.env.example` to `.env` and fill in `NEBIUS_API_KEY`. The students have to run on Nebius because
   that's where their solo runs were made.
3. **The students' solo runs.** I'll send you a zip separately. Unzip it at the repository root and it fills
   `results/pilot/stage1/raw_large/` and `results/pilot/stage2a/raw_large/`. Those folders are gitignored, and they
   have to stay out of git because AppWorld's license doesn't let us republish its tasks.

You don't need to check prices: I checked them on Dec 2 and they're in the config.

## Run

From the repository root, in Git Bash or a Mac/Linux terminal:

```
export LOOPY_STAGE3_CONFIG=experiments/stage3b/config.json
.venv/bin/python experiments/stage3/stage3.py preflight --ping
bash experiments/stage3/run_stage3.sh
```

(On Windows the Python is `.venv/Scripts/python.exe`. In PowerShell set the config with
`$env:LOOPY_STAGE3_CONFIG="experiments/stage3b/config.json"` and run the last line from Git Bash.)

The preflight sends one tiny request to each model, shows the settings each one receives, and checks everything
above. Every model should show temperature 0. After the teacher's first 3 runs, the runner checks that the whole stage
fits under the config's spending stop. If it doesn't, it stops before spending more, so tell me if that happens.

The runner is resumable. If it stops for any reason (your laptop sleeps, Nebius has a bad hour), run the same commands
again and it continues where it stopped. Don't edit the config or the scripts in the middle. If something looks
wrong, stop and message me.

## When it finishes

It writes `results/pilot/stage3b/analysis_stage3.json` without printing the result, and adds a row to `LOG.md` with your
name. The written comparison with GLM-5.3-Flash and GPT-6.2 Sol is `results/pilot/stage3b/FINAL_REPORT.md`. Then, with
`LOOPY_STAGE3_CONFIG` still set:

```
.venv/bin/python experiments/stage3/stage3.py privacy     # must print nothing
git checkout -b harsh/stage3b-results
git add results/pilot/stage3b results/spend_ledger.jsonl LOG.md
git commit -m "Stage 3b run: DeepSeek teacher, same students"
git push -u origin harsh/stage3b-results
```

`raw_large` stays on your machine. Then tell me, and we open the result together.
