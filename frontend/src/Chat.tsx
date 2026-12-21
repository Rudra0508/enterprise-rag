import { useCallback, useEffect, useRef, useState } from "react";
import { http, type ChatReply, type Citation, type Conversation, type KnowledgeBase, type Message, type Workspace } from "./api";
import { Alert, Button, GhostButton, RenameDialog, Spinner, errorText, input } from "./ui";

export default function Chat({ ws, kb }: { ws: Workspace; kb: KnowledgeBase }) {
  const [convs, setConvs] = useState<Conversation[]>([]);
  const [active, setActive] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [question, setQuestion] = useState("");
  const [seconds, setSeconds] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [source, setSource] = useState<Citation | null>(null);
  const [rated, setRated] = useState<Record<string, number>>({});
  const [renameTarget, setRenameTarget] = useState<Conversation | null>(null);
  const [renameTitle, setRenameTitle] = useState("");
  const [renameBusy, setRenameBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  const base = `/workspaces/${ws.id}`;

  const loadConvs = useCallback(
    () => http.get<Conversation[]>(`${base}/conversations`).then(setConvs).catch((e) => setError(errorText(e))), [base]);
  useEffect(() => { void loadConvs(); }, [loadConvs]);
  useEffect(() => { setActive(null); setMessages([]); setSource(null); }, [kb.id]);
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth" }); }, [messages, seconds]);

  useEffect(() => {
    if (seconds === null) return;
    const t = setTimeout(() => setSeconds(seconds + 1), 1000);
    return () => clearTimeout(t);
  }, [seconds]);

  async function open(id: string) {
    setActive(id); setSource(null); setError("");
    try {
      setMessages((await http.get<{ messages: Message[] }>(`${base}/conversations/${id}`)).messages);
    } catch (e) { setError(errorText(e)); }
  }

  function renameChat(conversation: Conversation) {
    setRenameTarget(conversation);
    setRenameTitle(conversation.title);
  }

  async function saveChatRename(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!renameTarget) return;
    const title = renameTitle.trim();
    if (!title) return;
    setRenameBusy(true);
    try {
      const updated = await http.patch<Conversation>(`${base}/conversations/${renameTarget.id}`, { title });
      setConvs((items) => items.map((item) => item.id === updated.id ? updated : item));
      setRenameTarget(null);
      setError("");
    } catch (e) { setError(errorText(e)); }
    finally { setRenameBusy(false); }
  }

  async function deleteChat(conversation: Conversation) {
    if (!confirm(`Delete chat “${conversation.title}” and its messages?`)) return;
    try {
      await http.del(`${base}/conversations/${conversation.id}`);
      setConvs((items) => items.filter((item) => item.id !== conversation.id));
      if (active === conversation.id) { setActive(null); setMessages([]); setSource(null); }
      setError("");
    } catch (e) { setError(errorText(e)); }
  }

  async function send(e: React.FormEvent) {
    e.preventDefault();
    const text = question.trim();
    if (!text || seconds !== null) return;
    const startedAt = performance.now();
    setQuestion(""); setError(""); setSeconds(0);
    setMessages((m) => [...m, { id: `tmp-${m.length}`, role: "user", content: text, citations: [], insufficient_evidence: false }]);
    try {
      const r = await http.post<ChatReply>(`${base}/chat`, { knowledge_base_id: kb.id, question: text, conversation_id: active });
      const responseSeconds = Number(((performance.now() - startedAt) / 1000).toFixed(1));
      setMessages((m) => [...m, { id: r.message_id, role: "assistant", content: r.answer, citations: r.citations,
        insufficient_evidence: r.insufficient_evidence, summary: r.retrieval_summary, response_seconds: responseSeconds }]);
      if (!active) { setActive(r.conversation_id); void loadConvs(); }
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSeconds(null);
    }
  }

  const rate = (id: string, rating: 1 | -1) =>
    http.post(`${base}/messages/${id}/feedback`, { rating }).then(() => setRated((r) => ({ ...r, [id]: rating }))).catch((e) => setError(errorText(e)));

  const list = convs.filter((c) => c.knowledge_base_id === kb.id);

  return (
    <div className="chat-layout grid gap-4 lg:grid-cols-[15rem_minmax(0,1fr)_19rem]">
      <aside aria-label="Conversations" className="conversation-list space-y-2 rounded-2xl border border-slate-200 bg-white p-3">
        <div className="px-1 pb-1"><p className="text-xs font-semibold uppercase tracking-wide text-slate-500">History</p></div>
        <GhostButton className="w-full" onClick={() => { setActive(null); setMessages([]); setSource(null); }}>+ New chat</GhostButton>
        {list.length === 0 && <p className="text-xs text-slate-500">No conversations yet.</p>}
        {list.map((c) => (
          <div key={c.id} className="conversation-entry flex items-center gap-1">
            <button onClick={() => void open(c.id)} aria-current={c.id === active} title={c.title}
              className={`conversation-item min-w-0 flex-1 truncate rounded-lg px-3 py-2 text-left text-sm hover:bg-slate-200 ${c.id === active ? "is-active bg-slate-200 font-medium" : ""}`}>
              {c.title}
            </button>
            <div className="conversation-actions flex shrink-0 gap-1">
              <button onClick={() => void renameChat(c)} aria-label={`Rename chat ${c.title}`} title="Rename chat" className="conversation-action">✎</button>
              <button onClick={() => void deleteChat(c)} aria-label={`Delete chat ${c.title}`} title="Delete chat" className="conversation-action is-delete">×</button>
            </div>
          </div>
        ))}
      </aside>

      <section className="chat-panel flex min-h-[32rem] flex-col rounded-2xl border border-slate-200 bg-white">
        <div className="chat-messages flex-1 space-y-5 overflow-y-auto p-5" aria-live="polite">
          {messages.length === 0 && seconds === null && (
            <div className="empty-chat mx-auto mt-10 max-w-md text-center">
              <span className="empty-chat-icon" aria-hidden="true">✦</span>
              <h2 className="mt-3 text-lg font-semibold">Ask your documents</h2>
              <p className="mt-2 text-sm text-slate-500">Search “{kb.name}” in plain language. Answers include source passages so you can check the details.</p>
            </div>
          )}
          {messages.map((m) => (
            <div key={m.id} className={m.role === "user" ? "text-right" : ""}>
              <div className={`message-bubble inline-block max-w-full rounded-2xl px-4 py-3 text-left text-sm ${m.role === "user" ? "user-bubble bg-indigo-600 text-white" : "assistant-bubble bg-slate-100"}`}>
                <p className="whitespace-pre-wrap">{m.content}</p>
              </div>
              {m.role === "assistant" && (
                <div className="mt-1 space-y-1 text-xs">
                  <span className={`rounded px-2 py-0.5 ${m.insufficient_evidence ? "bg-amber-100 text-amber-800" : "bg-green-100 text-green-800"}`}>
                    {m.insufficient_evidence ? "Not enough evidence" : `Supported by ${m.citations.length} source${m.citations.length === 1 ? "" : "s"}`}
                  </span>
                  {m.response_seconds !== undefined && <span className="ml-2 text-slate-500">Answered in {m.response_seconds.toFixed(1)}s</span>}
                  {m.citations.map((c, i) => (
                    <button key={c.chunk_id} onClick={() => setSource(c)} aria-label={`Open source ${i + 1}: ${c.filename}${c.page ? `, page ${c.page}` : ""}`} className="citation-chip ml-1 mt-1 inline-flex items-center gap-1.5 rounded-full border border-slate-300 px-2.5 py-1 hover:bg-slate-100">
                      <span className="citation-number">{i + 1}</span><span>{c.filename}{c.page ? ` · p. ${c.page}` : ""}</span>
                    </button>
                  ))}
                  {!m.id.startsWith("tmp-") && (
                    <span className="ml-2">
                      <button aria-label="Helpful" disabled={rated[m.id] !== undefined} onClick={() => void rate(m.id, 1)} className={rated[m.id] === 1 ? "opacity-100" : "opacity-60 hover:opacity-100"}>👍</button>{" "}
                      <button aria-label="Not helpful" disabled={rated[m.id] !== undefined} onClick={() => void rate(m.id, -1)} className={rated[m.id] === -1 ? "opacity-100" : "opacity-60 hover:opacity-100"}>👎</button>
                    </span>
                  )}
                  {m.summary && m.summary.attempts > 1 && <div className="text-slate-500">Searched {m.summary.attempts} times: {m.summary.queries.join(" → ")}</div>}
                </div>
              )}
            </div>
          ))}
          {seconds !== null && (
            <p className="text-sm text-slate-600"><Spinner /> Searching your documents and writing an answer… {seconds}s
              <span className="block text-xs text-slate-500">Local models can take a minute or two.</span></p>
          )}
          <div ref={end} />
        </div>
        {error && <div className="px-4"><Alert kind="error">{error}</Alert></div>}
        <form onSubmit={send} className="flex gap-2 p-3">
          <input className={input} aria-label="Your question" placeholder="Ask a question…" maxLength={1000} value={question} onChange={(e) => setQuestion(e.target.value)} />
          <Button type="submit" disabled={seconds !== null || !question.trim()}>Send</Button>
        </form>
      </section>

      <aside aria-label="Source passages" className="source-panel rounded-2xl border border-slate-200 bg-white p-4 text-sm">
        <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Evidence</p>
        <h3 className="mb-3 text-base font-semibold">Source passages</h3>
        {source ? (
          <>
            <div className="source-meta mb-3 rounded-xl bg-slate-50 p-3">
              <p className="break-words font-semibold">{source.filename}</p>
              <p className="mt-1 text-xs text-slate-500">{source.page ? `Page ${source.page}` : "Text document"}{source.heading ? ` · ${source.heading}` : ""}</p>
            </div>
            <blockquote className="source-quote border-l-4 border-indigo-400 pl-3 leading-relaxed text-slate-700">“{source.quote}”</blockquote>
            <p className="mt-4 text-xs text-slate-500">Open the numbered source beside an answer to inspect its supporting passage.</p>
          </>
        ) : <p className="text-slate-500">Each answer lists the documents it used. Select a citation to read the passage behind it.</p>}
      </aside>
      {renameTarget && <RenameDialog label="chat" value={renameTitle} busy={renameBusy}
        onChange={setRenameTitle} onCancel={() => setRenameTarget(null)} onSubmit={saveChatRename} />}
    </div>
  );
}
