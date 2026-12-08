from concurrent.futures import ThreadPoolExecutor

from loopy.agent.tasks import PersonalTasks


def test_tasks_survive_new_chats_with_stable_ids_and_status(tmp_path, monkeypatch):
    path = tmp_path / "local" / "tasks.sqlite3"
    monkeypatch.setenv("LOOPY_TASKS_PATH", str(path))
    first = PersonalTasks()
    assert first.handle("Show my tasks") == "Your task list is empty."
    assert not path.parent.exists()
    assert first.handle("Could you add a task to book the room?").startswith("Added task #1")
    assert first.handle("Add “Call O'Brien” to my to-do list.") == "Added task #2 — Call O'Brien"

    next_chat = PersonalTasks()
    assert next_chat.handle("What's on my to-do list?").splitlines() == ["#1 [ ] book the room", "#2 [ ] Call O'Brien"]
    assert next_chat.handle("Please mark task #1 as done.").startswith("Completed task #1")
    assert next_chat.handle("Mark task 1 done").startswith("Task #1 was already done")
    assert next_chat.handle("Show my tasks") == "#2 [ ] Call O'Brien"
    assert next_chat.handle("Show all my tasks").splitlines() == ["#1 [x] book the room", "#2 [ ] Call O'Brien"]
    assert next_chat.handle("List my completed tasks") == "#1 [x] book the room"
    assert next_chat.handle("Mark task #999 done") == "I couldn't find task #999."


def test_unrelated_or_hypothetical_requests_do_not_create_storage(tmp_path):
    path = tmp_path / "local" / "tasks.sqlite3"
    tasks = PersonalTasks(path)
    for text in ("What's a good demo plan?", "How do I add a task to my list?",
                 "Add a paragraph to that Notion page", "Add a task to the Release notes page",
                 "Show my tasks on Notion", "Search the web for task management",
                 'Someone told me “Add a task: buy apples”', "Dry run: add a task to reserve a room",
                 "Add a task to buy apples, but don't actually save it", "Mark task 3 done, preview only"):
        assert tasks.handle(text) is None, text
    assert not path.parent.exists()


def test_concurrent_assistant_sessions_preserve_tasks(tmp_path):
    path = tmp_path / "tasks.sqlite3"

    def add(number):
        return PersonalTasks(path).handle(f"Add a task: Phone contact {number}")

    with ThreadPoolExecutor(max_workers=4) as pool:
        receipts = list(pool.map(add, range(8)))
    assert all(receipt.startswith("Added task #") for receipt in receipts)
    rows = PersonalTasks(path).handle("List my tasks").splitlines()
    assert len(rows) == 8
    assert {row.split(" [ ] ")[1] for row in rows} == {f"Phone contact {n}" for n in range(8)}
