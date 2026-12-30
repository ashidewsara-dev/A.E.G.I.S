from datetime import datetime
import pytest
from app.core.dates import extract_due
from app.core.intent import detect

NOW = datetime(2026, 12, 23, 10, 0)  # a Wednesday


@pytest.mark.parametrize("text,intent", [
    ("What's the time?", "time"), ("Open Chrome.", "open"), ("Open YouTube", "open"),
    ("Please open Google Chrome", "open"), ("Search Google for Python tutorials.", "search_google"),
    ("Open my A.E.G.I.S. project folder.", "open_folder"), ("Show my system memory usage.", "system_info"),
    ("Remember that I have a meeting tomorrow.", "note_create"),
    ("Save a note about my software engineering project.", "note_create"),
    ("Show my recent notes.", "note_list"), ("Find my project notes.", "note_search"),
    ("Delete this note.", "note_delete"),
    ("Add a task to finish my project documentation tomorrow.", "task_create"),
    ("Show my pending tasks.", "task_list"), ("Mark my assignment as completed.", "task_complete"),
    ("What's overdue?", "task_list"),
    ("How do I open a file in Python?", "chat"), ("Explain how sorting works", "chat"),
    ("Open source software is interesting, why?", "chat"),
])
def test_spec_examples(text, intent):
    assert detect(text).name == intent


def test_arguments():
    assert detect("Search Google for Python tutorials").args["query"] == "Python tutorials"
    assert detect("Open Google Chrome").args["name"] == "Chrome"


@pytest.mark.parametrize("text,title,due", [
    ("finish docs tomorrow", "finish docs", datetime(2026, 12, 24, 23, 59)),
    ("call Sam at 5pm", "call Sam", datetime(2026, 12, 23, 17, 0)),
    ("call Sam at 9:30 a.m.", "call Sam", datetime(2026, 12, 24, 9, 30)),
    ("submit report on Friday at 14:00", "submit report", datetime(2026, 12, 25, 14, 0)),
    ("stretch in 20 minutes", "stretch", datetime(2026, 12, 23, 10, 20)),
    ("read chapter 5", "read chapter 5", None),
])
def test_due_dates(text, title, due):
    assert extract_due(text, NOW) == (title, due)
