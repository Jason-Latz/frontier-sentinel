import pytest

from frontier_assistant.jsonfix import parse_model_json


@pytest.mark.parametrize("raw", [
    '{"answer_text": "Refer now.", "symptoms": ["fever"]}',
    '```json\n{"answer_text": "Refer now.", "symptoms": ["fever"]}\n```',
    'Here is the JSON:\n{"answer_text": "Refer now.", "symptoms": ["fever",],}\nHope this helps.',
    "{'answer_text': 'Refer now.', 'symptoms': ['fever']}",
    '{"answer_text": "Refer now.", "symptoms": ["fever"], "animal_deaths_nearby": None, "x": True}',
    '<start_of_turn>model\n{\u201canswer_text\u201d: \u201cRefer now.\u201d, \u201csymptoms\u201d: [\u201cfever\u201d]}',
])
def test_repairs_common_mistakes(raw):
    obj = parse_model_json(raw)
    assert obj["answer_text"] == "Refer now." and obj["symptoms"] == ["fever"]


def test_truncated_output_is_closed():
    obj = parse_model_json('{"answer_text": "Refer now.", "symptoms": ["fever", "vomiting"], "danger_signs": ["unab')
    assert obj["answer_text"] == "Refer now." and obj["symptoms"] == ["fever", "vomiting"]


def test_braces_inside_strings():
    assert parse_model_json('{"answer_text": "use {gloves}", "a": 1}')["answer_text"] == "use {gloves}"


@pytest.mark.parametrize("raw", [None, "", "I cannot help with that.", "[1, 2, 3]"])
def test_unusable_returns_none(raw):
    assert parse_model_json(raw) is None
