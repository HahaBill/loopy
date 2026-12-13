import pytest

from loopy.research.intent import DraftSave, match_page_request, mentions_notion_save
from loopy.research.page_authoring import PageRequest


@pytest.mark.parametrize(("command", "reference", "title"), [
    ('Awesome, I want to learn this later on my Notion. Can you create a new Notion page titled with '
     '"AI topic: Perceptron" and put the information there?', "the information", "AI topic: Perceptron"),
    ("Make a page in my Notion workspace called Class notes and add this to it.", "this", "Class notes"),
    ("Make a page in Notion called Class notes, and then put that information in there.", "that information", "Class notes"),
    ("Please create a Notion page named “Study: weights?!” with the information above.", "the information above",
     "Study: weights?!"),
    ('Create a page titled "Lecture" in Notion and copy what you just explained into the new page.',
     "what you just explained", "Lecture"),
    ("Put that content into a new Notion page with the title Review", "that content", "Review"),
])
def test_existing_content_reference_resolves_to_a_save(command, reference, title):
    request = match_page_request(command)
    assert isinstance(request, DraftSave) and (request.reference, request.title) == (reference, title)
    assert request.bare_reference and request.refers_to_last_reply


@pytest.mark.parametrize("command", [
    "Awesome, I want to learn later, could you create a new Notion page and put all of the information there?",
    "Make a new page in Notion using all of the information above.",
    "Create a new Notion page with everything.",
])
def test_explicit_new_page_can_take_its_title_and_content_from_context(command):
    save = match_page_request(command)
    assert isinstance(save, DraftSave) and save.create_new and save.bare_reference and not save.title


@pytest.mark.parametrize(("body", "names_answer"), [
    ("Include your last answer.", True),
    ("Copy the research brief into it.", False),
])
def test_explicit_body_reference_distinguishes_an_answer_from_a_research_brief(body, names_answer):
    request = match_page_request("Create a Notion page named Class notes. " + body)
    assert isinstance(request, DraftSave)
    assert request.title == "Class notes" and request.names_answer is names_answer
    assert not request.bare_reference


@pytest.mark.parametrize("instructions", [
    "with research",
    "with a checklist for a first-year student",
    "and add the information about how a perceptron learns",
])
def test_new_authoring_instruction_keeps_its_requested_content(instructions):
    request = match_page_request(f"Could you create a Notion page titled with “Lecture” {instructions}")
    assert request == PageRequest("Lecture", instructions=instructions)


@pytest.mark.parametrize("separator", [": ", " with the following Markdown:\r\n", "\r\n"])
def test_typed_content_that_looks_like_a_reference_stays_literal(separator):
    body = "and put the information there?  \r\n"
    request = match_page_request('Create a Notion page titled with "Exact: text"' + separator + body)
    assert request == PageRequest("Exact: text", markdown=body)


@pytest.mark.parametrize("command", [
    'How would I create a Notion page titled "Class notes" with the information above?',
    'Explain the request “Can you create a Notion page titled "Class notes" and put the information there?”',
    'I want to learn this later. Please do not create a Notion page titled "Class notes" with the information.',
    'I want to learn this later. If I agree, create a Notion page titled "Class notes" with the information.',
    'I want to learn this later. Can you create a page titled "Life in Notion" and put the information there?',
    'I want to learn this later. Can you create a page titled "Notes" with text: in Notion',
])
def test_an_explicit_request_must_name_notion_as_its_destination(command):
    assert match_page_request(command) is None


def test_unrecognized_lead_in_can_prompt_for_clarification_without_authorizing_a_create():
    request = 'Create a Notion page titled "Class notes" and put the information there.'
    assert match_page_request("Here is a sample. " + request) is None
    assert mentions_notion_save("Here is a sample. " + request)
    assert not mentions_notion_save('Explain this quoted request. “' + request + '”')
