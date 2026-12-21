# tests/unit/test_rewriting.py
import pytest

from enterprise_rag.rag.llm import LLMError
from enterprise_rag.rag.rewriting import rewrite_query


class StubLLM:
    def __init__(self, reply):
        self.reply = reply

    def generate_json(self, system, user, schema):
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


def rewrite(reply, tried=()):
    return rewrite_query(StubLLM(reply), "q", [("User", "hello")], list(tried))


def test_a_good_query_is_returned_trimmed():
    assert rewrite({"question": "  hotel limit  "}) == "hotel limit"


@pytest.mark.parametrize(
    "reply",
    [LLMError("down"), {}, {"question": ""}, {"question": 5}, {"question": "x" * 301}],
)
def test_unusable_replies_give_no_query(reply):
    assert rewrite(reply) is None


def test_a_query_that_was_already_tried_is_rejected():
    assert rewrite({"question": "Hotel Limit"}, tried=["hotel limit"]) is None
