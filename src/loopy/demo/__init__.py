"""The real-app demo: Loopy on a real to-do app (Todoist), graded from the app's state.

contract.py      what an app environment must provide, and the state format every check reads
apis.py          the APIs the agent sees, and their documentation
sandbox.py       the environment: the account stays in this process, the agent's code runs in a worker without keys
fake_todoist.py  an in-memory account behind those APIs: the reference for the real backend, and the test bed
tasks.py         the demo tasks: three kinds, three versions each, with their start states and checks
pipeline.py      Loopy's steps on any such environment: solo runs, building and checking a function, using it
"""
