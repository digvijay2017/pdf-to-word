import pytest

from editable_pdf.reading import is_sentence


@pytest.mark.parametrize(
    "text",
    ["Fill in every field and give the form to the garden office.", "Bring the form back before the end of May!"],
)
def test_a_full_sentence_is_no_heading(text: str) -> None:
    assert is_sentence(text)


@pytest.mark.parametrize(
    "text",
    ["What it cost", "1.", "3.2. Results of the year.", "Smith & Co.", "How do I apply for a plot in the garden?",
     "Harbour Lane Garden: the year in numbers"],
)  # fmt: skip
def test_a_heading_stays_a_heading(text: str) -> None:
    assert not is_sentence(text)
