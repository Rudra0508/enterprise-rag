from enterprise_rag.rag.answering import _citation_excerpt


def test_citation_excerpt_shows_two_sentences_around_supporting_sentence():
    text = (
        "The handbook introduces the company. "
        "Employees should read this section before booking any trip. "
        "The policy also describes domestic travel. "
        "Working from another country is not permitted without written approval from "
        "People Operations and Finance before travel. "
        "The approval must be obtained before departure. "
        "The employee should record the approved location in the HR system. "
        "This section concludes with contact details."
    )

    excerpt = _citation_excerpt(
        text,
        "Can an employee work from another country temporarily without written approval?",
        "No, written approval from People Operations and Finance is required before travel.",
    )

    assert excerpt == (
        "Employees should read this section before booking any trip. "
        "The policy also describes domestic travel. "
        "Working from another country is not permitted without written approval from "
        "People Operations and Finance before travel. "
        "The approval must be obtained before departure. "
        "The employee should record the approved location in the HR system."
    )
