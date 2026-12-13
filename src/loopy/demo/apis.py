"""The APIs the agent sees in the demo, the same on the in-memory app and on the real Todoist adapter.

Three apps, as in AppWorld: `api_docs` (how to find the other APIs), `supervisor` (the user's profile and passwords,
and `complete_task`) and `todoist`. A backend (the in-memory app, or Bill's adapter on the real account) implements the
`TODOIST_APIS` below as methods with the same names, parameters and return shapes, and raises `ApiError` with a message
that says what to fix. `loopy.demo.sandbox` serves `api_docs` and `supervisor` itself.
"""

from __future__ import annotations

from typing import Any

PASSWORD = "demo-pass-41"  # the made-up Todoist password the supervisor app shows; not the real account's
DEFAULT_PAGE_LIMIT, MAX_PAGE_LIMIT = 5, 20
SUCCESS_OUTPUT = "Execution successful."
FAILED_PREFIX = "Execution failed."  # must match loopy.agent.react.EXECUTION_FAILED_PREFIX


class ApiError(Exception):
    """What the app answers when a call is wrong. The message says what to fix."""


ApiError.__module__ = "apis"  # tracebacks show "apis.ApiError: ...", not a file path


def _p(name: str, kind: str, description: str, required: bool = True, default: Any = None) -> dict[str, Any]:
    return {"name": name, "type": kind, "required": required, "default": default, "description": description}


_TOKEN = _p("access_token", "string", "From todoist.login.")
_PAGE = [_p("page_index", "integer", "Which page of results, starting at 0.", False, 0),
         _p("page_limit", "integer", f"Results per page, at most {MAX_PAGE_LIMIT}.", False, DEFAULT_PAGE_LIMIT)]
_TASK = {"task_id": "integer", "content": "string", "description": "string", "project_id": "integer",
         "section_id": "integer or null", "labels": ["string"], "due_date": "string YYYY-MM-DD or null"}

TODOIST_APIS: dict[str, dict[str, Any]] = {
    "login": {"description": "Log in to Todoist and get an access token for the other APIs.",
              "parameters": [_p("username", "string", "The account's email address."),
                             _p("password", "string", "The account's password.")],
              "success": {"access_token": "string"}},
    "show_projects": {"description": "List your projects, including the Inbox. Paged.",
                      "parameters": [_TOKEN] + _PAGE,
                      "success": [{"project_id": "integer", "name": "string"}]},
    "show_sections": {"description": "List the sections of one project. Paged.",
                      "parameters": [_TOKEN, _p("project_id", "integer", "The project.")] + _PAGE,
                      "success": [{"section_id": "integer", "project_id": "integer", "name": "string"}]},
    "create_section": {"description": "Create a section in a project.",
                       "parameters": [_TOKEN, _p("project_id", "integer", "The project."),
                                      _p("name", "string", "The section's name.")],
                       "success": {"message": "string", "section_id": "integer"}},
    "show_labels": {"description": "List your labels. Paged.",
                    "parameters": [_TOKEN] + _PAGE,
                    "success": [{"label_id": "integer", "name": "string"}]},
    "create_label": {"description": "Create a label. A task can only carry labels that exist.",
                     "parameters": [_TOKEN, _p("name", "string", "The label's name.")],
                     "success": {"message": "string", "label_id": "integer"}},
    "show_tasks": {"description": "List open tasks, optionally only those of one project, one section or with one "
                                  "label. Paged.",
                   "parameters": [_TOKEN, _p("project_id", "integer", "Only this project.", False),
                                  _p("section_id", "integer", "Only this section.", False),
                                  _p("label", "string", "Only tasks carrying this label name.", False)] + _PAGE,
                   "success": [_TASK]},
    "show_task": {"description": "Show one task.",
                  "parameters": [_TOKEN, _p("task_id", "integer", "The task.")],
                  "success": _TASK},
    "create_task": {"description": "Create a task. Without project_id it goes to the Inbox.",
                    "parameters": [_TOKEN, _p("content", "string", "The task's title."),
                                   _p("project_id", "integer", "The project.", False),
                                   _p("section_id", "integer", "A section of that project.", False),
                                   _p("description", "string", "Longer text under the title.", False, ""),
                                   _p("due_date", "string", "YYYY-MM-DD.", False),
                                   _p("labels", "list[string]", "Label names; each must exist.", False)],
                    "success": {"message": "string", "task_id": "integer"}},
    "update_task": {"description": "Change a task's title, description, due date or labels. Only the fields you pass "
                                   "change. labels replaces the whole list.",
                    "parameters": [_TOKEN, _p("task_id", "integer", "The task."),
                                   _p("content", "string", "New title.", False),
                                   _p("description", "string", "New description.", False),
                                   _p("due_date", "string", "New due date, YYYY-MM-DD.", False),
                                   _p("labels", "list[string]", "The new full list of label names.", False)],
                    "success": {"message": "string"}},
    "move_task": {"description": "Move a task to a section (and so to that section's project), or to a project "
                                 "outside any section.",
                  "parameters": [_TOKEN, _p("task_id", "integer", "The task."),
                                 _p("project_id", "integer", "Move to this project, outside sections.", False),
                                 _p("section_id", "integer", "Move into this section.", False)],
                  "success": {"message": "string"}},
    "delete_task": {"description": "Delete a task for good.",
                    "parameters": [_TOKEN, _p("task_id", "integer", "The task.")],
                    "success": {"message": "string"}},
}

SUPERVISOR_APIS: dict[str, dict[str, Any]] = {
    "show_profile": {"description": "Show your supervisor's name, email and phone number.", "parameters": [],
                     "success": {"first_name": "string", "last_name": "string", "email": "string",
                                 "phone_number": "string"}},
    "show_account_passwords": {"description": "Show your supervisor's app account passwords.", "parameters": [],
                               "success": [{"account_name": "string", "password": "string"}]},
    "complete_task": {"description": "Mark the assigned task as done. Pass answer if the task asks for information. "
                                     'Pass status="fail" to give up.',
                      "parameters": [_p("answer", "any", "The answer, if the task asks for one.", False),
                                     _p("status", "string", '"success" or "fail".', False, "success")],
                      "success": {"message": "string"}},
}

API_DOCS_APIS: dict[str, dict[str, Any]] = {
    "show_app_descriptions": {"description": "List the apps you can use.", "parameters": [],
                              "success": [{"name": "string", "description": "string"}]},
    "show_api_descriptions": {"description": "List the APIs of one app.",
                              "parameters": [_p("app_name", "string", "The app.")], "success": ["string"]},
    "show_api_doc": {"description": "Show one API's parameters and what it returns.",
                     "parameters": [_p("app_name", "string", "The app."), _p("api_name", "string", "The API.")],
                     "success": {"app_name": "string", "api_name": "string", "description": "string",
                                 "parameters": "list", "response_schemas": "dict"}},
}

APPS = {"api_docs": ("An app to search and explore API documentation.", API_DOCS_APIS),
        "supervisor": ("An app to access your supervisor's personal information and account passwords, and to "
                       "mark the assigned task done.", SUPERVISOR_APIS),
        "todoist": ("A to-do app: projects, sections, labels, and tasks with descriptions and due dates.",
                    TODOIST_APIS)}


def need_api(app_name: Any, api_name: Any) -> dict[str, Any]:
    if app_name not in APPS:
        raise ApiError(f"404: no app named {app_name!r}; see api_docs.show_app_descriptions()")
    apis = APPS[app_name][1]
    if api_name not in apis:
        raise ApiError(f"404: app {app_name!r} has no API named {api_name!r}; "
                       f"see api_docs.show_api_descriptions(app_name={app_name!r})")
    return apis[api_name]


def api_doc(app_name: str, api_name: str) -> dict[str, Any]:
    spec = need_api(app_name, api_name)
    return {"app_name": app_name, "api_name": api_name, "description": spec["description"],
            "parameters": spec["parameters"],
            "response_schemas": {"success": spec["success"], "failure": {"message": "string"}}}


def app_descriptions() -> list[dict[str, str]]:
    return [{"name": name, "description": text} for name, (text, _) in APPS.items()]


def api_descriptions(app_name: str) -> list[str]:
    if app_name not in APPS:
        raise ApiError(f"404: no app named {app_name!r}; see api_docs.show_app_descriptions()")
    return [f"{name} : {spec['description']}" for name, spec in APPS[app_name][1].items()]
