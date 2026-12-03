# The functions the teachers wrote (encrypted)

A function here is the code a teacher model wrote after it solved an AppWorld task. The functions quote the tasks, so
we treat them as derived from AppWorld's protected data. AppWorld's license says a public copy of that data, or of
anything derived from it, has to be encrypted (the exact sentence is in `data/LICENSE` after
`appworld download data --root .`). This repository is public, so the functions are here only as encrypted archives.

Please never commit a function, a note or a trajectory unencrypted. Opened, they belong in `results/**/raw_large/`,
which git ignores.

| File | What is inside |
| --- | --- |
| `glm-5.3-flash_stage1.tar.gz.enc` | The 23 functions GLM-5.3-Flash wrote in stage 1, one for each scenario in `experiments/stage2/scenarios_part_a.json`. For each scenario: `compiled_workflow.py` (the function) and `compiled_guidance.txt` (the text the student was shown). 46 files. These are the functions used in stage 1, in part A and as the GLM side of stage 3's comparison. |

## Open an archive

The password is not in the repository. Ask Alfredo for it. Then, from the repository root, in a Mac or Linux terminal
or in Git Bash, with `PASSWORD` replaced:

```
openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -md sha256 -pass pass:PASSWORD \
  -in results/pilot/functions_encrypted/glm-5.3-flash_stage1.tar.gz.enc | tar -xzf -
```

The files land in `results/pilot/stage1/raw_large/skills/shared/<scenario>/`. A wrong password ends with an error and
writes nothing useful. It needs OpenSSL 1.1.1 or newer, or LibreSSL 2.9.1 or newer (`openssl version` shows which).

## Add another teacher's functions

Same password, same settings. For the functions GPT-6.2 Sol wrote in stage 3, from the repository root:

```
tar -czf - results/pilot/stage3/raw_large/skills/shared/*/compiled_workflow.py \
           results/pilot/stage3/raw_large/skills/shared/*/compiled_guidance.txt \
  | openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -md sha256 -salt -pass pass:PASSWORD \
      -out results/pilot/functions_encrypted/gpt-6.2-sol_stage3.tar.gz.enc
```

Then add a row to the table above and commit only the `.enc` file and this README.
