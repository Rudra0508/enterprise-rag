# tests/unit/test_llm.py
import httpx
import pytest

from enterprise_rag.rag.llm import LLMError, OllamaClient


def make_client(handler):
    http = httpx.Client(base_url="http://ollama", transport=httpx.MockTransport(handler))
    return OllamaClient("http://ollama", "m", "30m", 5, client=http)


def test_returns_parsed_json():
    client = make_client(lambda r: httpx.Response(200, json={"message": {"content": '{"a": 1}'}}))
    assert client.generate_json("s", "u", {}) == {"a": 1}


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(404, json={"error": "model not found"}),
        httpx.Response(200, json={"message": {"content": "not json"}}),
        httpx.Response(200, json={"message": {"content": "[1, 2]"}}),
    ],
)
def test_bad_replies_raise_llm_error(response):
    with pytest.raises(LLMError):
        make_client(lambda r: response).generate_json("s", "u", {})


def test_unreachable_server_raises_llm_error():
    def refuse(request):
        raise httpx.ConnectError("down")

    with pytest.raises(LLMError):
        make_client(refuse).generate_json("s", "u", {})
