"""A worked example of the demo grader. It needs no key and spends nothing: the judge here is scripted.

    .venv/Scripts/python.exe experiments/demo/grade_example.py        (Windows)
    .venv/bin/python experiments/demo/grade_example.py                (Mac, Linux)

The task: "Make a playlist called Road Trip with my 3 most played songs, and give it a short description that says
it is for the drive to Boston."

For a real run, two things change. `state` comes from the app (a function that reads the account after the run), and
the judge is a real model:

    from loopy.agent.llm import ModelSpec, PydanticAIChat
    judge = PydanticAIChat(ModelSpec(key="judge", role="cloud", name="<model id>", base_url="<endpoint>",
                                     api_key_env="NEBIUS_API_KEY", max_tokens=300))

Use a judge that is neither the student nor the teacher of the run being graded.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from loopy.agent.llm import ModelSpec, ScriptedChat  # noqa: E402
from loopy.eval.demo_grade import Check, agreement, grade, render  # noqa: E402

MOST_PLAYED = ["Dreams", "Africa", "Heroes"]  # known before the run, from the account's play counts


def road_trip(state):
    return next(playlist for playlist in state["playlists"] if playlist["name"] == "Road Trip")


# Written before the run. Three can be answered by code. One needs reading, so it goes to the judge.
CHECKS = [
    Check("exists", "Is there a playlist named Road Trip?",
          test=lambda state: any(playlist["name"] == "Road Trip" for playlist in state["playlists"])),
    Check("songs", "Does it hold exactly the 3 most played songs?",
          test=lambda state: sorted(road_trip(state)["songs"]) == sorted(MOST_PLAYED)),
    Check("untouched", "Are the other playlists unchanged?",
          test=lambda state: [p for p in state["playlists"] if p["name"] != "Road Trip"] == [
              {"name": "Gym", "songs": ["Stronger"], "description": ""}]),
    Check("description", "Does the Road Trip playlist's description say it is for a drive to Boston?",
          part="playlists"),
]

GYM = {"name": "Gym", "songs": ["Stronger"], "description": ""}

# What the app held after a good run, and after a run where the agent stopped early and still said "Done!".
GOOD = {"playlists": [GYM, {"name": "Road Trip", "songs": ["Africa", "Dreams", "Heroes"],
                            "description": "Songs for the drive to Boston."}]}
BAD = {"playlists": [GYM, {"name": "Road Trip", "songs": ["Dreams", "Africa"], "description": ""}]}


def scripted_judge(*replies: str) -> ScriptedChat:
    return ScriptedChat(spec=ModelSpec(key="judge", role="cloud", name="scripted"), script=list(replies))


def main() -> None:
    yes = 'ANSWER: yes\nEVIDENCE: "description": "Songs for the drive to Boston."'
    no = "ANSWER: no\nEVIDENCE: The description is empty."

    print("Run 1, the app after a good run")
    good = grade(CHECKS, GOOD, scripted_judge(yes, yes))
    print(render(good))

    print("\nRun 2, the agent said it was done but added 2 songs and no description")
    print(render(grade(CHECKS, BAD, scripted_judge(no, no))))

    print("\nRun 3, the judge answers yes once and no once, so a person decides")
    print(render(grade(CHECKS, GOOD, scripted_judge(yes, no))))

    print("\nRun 1 against one of us checking the same four things by hand")
    print(agreement(good, {"exists": True, "songs": True, "untouched": True, "description": True}))


if __name__ == "__main__":
    main()
