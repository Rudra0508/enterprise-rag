# src/enterprise_rag/rag/rewriting.py
"""Ask the model for a better search query. Anything unusable falls back to 'no new query'."""

from enterprise_rag.rag.llm import LLMError

SYSTEM_PROMPT = """You write search queries for a document search engine.
Write ONE standalone search query for the user's question.
- Use the earlier conversation to replace words like "it", "that" or "and for X?".
- If earlier queries are listed, they found nothing useful: use different words and synonyms.
- Output only the query. Do not answer the question."""

SCHEMA = {
    "type": "object",
    "properties": {"question": {"type": "string"}},
    "required": ["question"],
}

MAX_QUERY_CHARS = 300


def rewrite_query(llm, question: str, history, tried: list[str]) -> str | None:
    past = "\n".join(f"{role}: {text}" for role, text in history)
    prompt = (
        (f"Earlier conversation:\n{past}\n\n" if past else "")
        + (f"Earlier queries that failed: {tried}\n\n" if tried else "")
        + f"Question: {question}"
    )
    try:
        result = llm.generate_json(SYSTEM_PROMPT, prompt, SCHEMA)
    except LLMError:
        return None  # the answer step will report the model problem if it persists
    query = result.get("question")
    if not isinstance(query, str):
        return None
    query = query.strip()
    if not query or len(query) > MAX_QUERY_CHARS:
        return None
    if query.lower() in {t.lower() for t in tried}:
        return None  # searching the same words again cannot help
    return query
