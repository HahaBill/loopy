"""The real-app demo: Loopy on a real to-do app (Todoist), graded from the app's state.

contract.py      what an app environment must provide, and the state format every check reads
fake_todoist.py  an in-memory app with that interface: the reference for the real adapter, and the test bed
tasks.py         the demo tasks: three kinds, three versions each, with their start states and checks
pipeline.py      Loopy's steps on any such environment: solo runs, building and checking a function, using it
"""
