import { useCallback, useEffect, useState } from "react";
import { http, logout, refreshSession, setSessionLostHandler, type KnowledgeBase, type User, type Workspace } from "./api";
import Auth from "./Auth";
import Chat from "./Chat";
import Documents from "./Documents";
import Members from "./Members";
import ThemeControl from "./ThemeControl";
import { Alert, Button, GhostButton, RenameDialog, Spinner, errorText, input } from "./ui";

type Tab = "chat" | "documents" | "members";

export default function App() {
  const [user, setUser] = useState<User | null | undefined>(undefined); // undefined = checking
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [wsId, setWsId] = useState<string | null>(localStorage.getItem("ws"));
  const [kbs, setKbs] = useState<KnowledgeBase[]>([]);
  const [kbId, setKbId] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("chat");
  const [newName, setNewName] = useState("");
  const [error, setError] = useState("");
  const [renameTarget, setRenameTarget] = useState<{ kind: "workspace" | "knowledge base"; id: string } | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const [renameBusy, setRenameBusy] = useState(false);

  const loadSession = useCallback(async () => {
    try {
      const [me, list] = await Promise.all([http.get<User>("/users/me"), http.get<Workspace[]>("/workspaces")]);
      setUser(me);
      setWorkspaces(list);
    } catch {
      setUser(null);
    }
  }, []);

  useEffect(() => {
    setSessionLostHandler(() => setUser(null));
    void refreshSession().then((ok) => (ok ? loadSession() : setUser(null)));
  }, [loadSession]);

  const ws = workspaces.find((w) => w.id === wsId) ?? null;
  const kb = kbs.find((k) => k.id === kbId) ?? null;
  const canEdit = ws !== null && ws.role !== "viewer";

  const loadKbs = useCallback(async (workspaceId: string, select?: string) => {
    const list = await http.get<KnowledgeBase[]>(`/workspaces/${workspaceId}/knowledge-bases`);
    setKbs(list);
    setKbId((current) => select ?? (list.some((k) => k.id === current) ? current : (list[0]?.id ?? null)));
  }, []);

  useEffect(() => {
    if (!wsId || !ws) { setKbs([]); setKbId(null); return; }
    localStorage.setItem("ws", wsId);
    loadKbs(wsId).catch((e) => setError(errorText(e)));
  }, [wsId, ws, loadKbs]);

  async function createWorkspace(e: React.FormEvent) {
    e.preventDefault();
    try {
      const created = await http.post<Workspace>("/workspaces", { name: newName });
      setWorkspaces((w) => [...w, created]);
      setWsId(created.id);
      setNewName("");
      setError("");
    } catch (err) { setError(errorText(err)); }
  }

  function renameWorkspace() {
    if (!ws || ws.role !== "admin") return;
    setRenameTarget({ kind: "workspace", id: ws.id });
    setRenameValue(ws.name);
  }

  function renameKb() {
    if (!ws || !kb || !canEdit || kb.archived) return;
    setRenameTarget({ kind: "knowledge base", id: kb.id });
    setRenameValue(kb.name);
  }

  async function saveRename(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!renameTarget || !ws) return;
    const name = renameValue.trim();
    if (!name) return;
    setRenameBusy(true);
    try {
      if (renameTarget.kind === "workspace") {
        const updated = await http.patch<Workspace>(`/workspaces/${renameTarget.id}`, { name });
        setWorkspaces((items) => items.map((item) => item.id === updated.id ? updated : item));
      } else {
        await http.patch<KnowledgeBase>(`/workspaces/${ws.id}/knowledge-bases/${renameTarget.id}`, { name });
        await loadKbs(ws.id, renameTarget.id);
      }
      setRenameTarget(null);
      setError("");
    } catch (err) { setError(errorText(err)); }
    finally { setRenameBusy(false); }
  }

  async function deleteWorkspace() {
    if (!ws || ws.role !== "admin") return;
    if (!confirm(`Permanently delete “${ws.name}” and all of its knowledge bases, documents, and chats?`)) return;
    if (prompt(`Type “${ws.name}” to confirm workspace deletion`) !== ws.name) return;
    try {
      await http.del(`/workspaces/${ws.id}`);
      setWorkspaces((items) => items.filter((item) => item.id !== ws.id));
      setWsId(null);
      setKbs([]);
      setKbId(null);
      localStorage.removeItem("ws");
      setError("");
    } catch (err) { setError(errorText(err)); }
  }

  async function createKb() {
    const name = prompt("Name of the new knowledge base?")?.trim();
    if (!name || !ws) return;
    try {
      const created = await http.post<KnowledgeBase>(`/workspaces/${ws.id}/knowledge-bases`, { name });
      await loadKbs(ws.id, created.id);
      setTab("documents");
    } catch (err) { setError(errorText(err)); }
  }

  async function deleteKb() {
    if (!ws || !kb || !canEdit) return;
    if (!confirm(`Permanently delete “${kb.name}”, including all its documents and chats?`)) return;
    try {
      await http.del(`/workspaces/${ws.id}/knowledge-bases/${kb.id}`);
      await loadKbs(ws.id);
      setError("");
    } catch (err) { setError(errorText(err)); }
  }

  async function archiveKb() {
    if (!ws || !kb || !confirm(`Archive “${kb.name}”? It stays readable but no new documents can be added.`)) return;
    try {
      await http.post(`/workspaces/${ws.id}/knowledge-bases/${kb.id}/archive`);
      await loadKbs(ws.id);
    } catch (err) { setError(errorText(err)); }
  }

  if (user === undefined) return <p className="p-8 text-sm"><Spinner /> Loading…</p>;
  if (user === null) return <><div className="theme-floating"><ThemeControl /></div><Auth onLoggedIn={() => { setUser(undefined); void loadSession(); }} /></>;

  return (
    <div className="app-shell mx-auto max-w-7xl px-4 pb-10">
      <header className="app-header flex flex-wrap items-center gap-3 py-4">
        <div className="brand-lockup mr-2">
          <span className="brand-mark" aria-hidden="true">N</span>
          <div><h1 className="text-lg font-semibold">Enterprise RAG</h1>
            <span className="hidden text-xs text-slate-500 sm:block">Your team knowledge, with sources</span>
          </div>
        </div>
        <select aria-label="Workspace" className={`${input} w-44`} value={ws?.id ?? ""} onChange={(e) => setWsId(e.target.value || null)}>
          <option value="">{workspaces.length ? "Choose workspace…" : "No workspace yet"}</option>
          {workspaces.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
        </select>
        {ws && (
          <>
            <select aria-label="Knowledge base" className={`${input} w-44`} value={kb?.id ?? ""} onChange={(e) => setKbId(e.target.value)}>
              {kbs.length === 0 && <option value="">No knowledge base</option>}
              {kbs.map((k) => <option key={k.id} value={k.id}>{k.name}{k.archived ? " (archived)" : ""}</option>)}
            </select>
            {canEdit && <GhostButton onClick={() => void createKb()}>+ Knowledge base</GhostButton>}
            {canEdit && kb && !kb.archived && <GhostButton onClick={() => void renameKb()}>Rename base</GhostButton>}
            {canEdit && kb && <GhostButton onClick={() => void deleteKb()}>Delete base</GhostButton>}
            {canEdit && kb && !kb.archived && <GhostButton onClick={() => void archiveKb()}>Archive</GhostButton>}
            <span className="rounded bg-slate-200 px-2 py-1 text-xs">you are {ws.role}</span>
            {ws.role === "admin" && <GhostButton onClick={() => void renameWorkspace()}>Rename workspace</GhostButton>}
            {ws.role === "admin" && <GhostButton onClick={() => void deleteWorkspace()}>Delete workspace</GhostButton>}
          </>
        )}
        <span className="ml-auto text-sm text-slate-600">{user.display_name}</span>
        <ThemeControl />
        <GhostButton onClick={() => void logout().then(() => { setUser(null); setWorkspaces([]); setWsId(null); })}>Log out</GhostButton>
      </header>

      {error && <div className="mb-4"><Alert kind="error">{error}</Alert></div>}

      {!ws ? (
        <section className="max-w-md space-y-3 rounded-lg border border-slate-200 bg-white p-6">
          <h2 className="text-lg font-medium">{workspaces.length ? "Choose or create a workspace" : "Create your first workspace"}</h2>
          <p className="text-sm text-slate-600">A workspace holds your team, its knowledge bases and documents.</p>
          <form onSubmit={createWorkspace} className="flex gap-2">
            <input className={input} required maxLength={100} aria-label="Workspace name" placeholder="e.g. Acme Corp" value={newName} onChange={(e) => setNewName(e.target.value)} />
            <Button type="submit">Create</Button>
          </form>
        </section>
      ) : (
        <>
          <nav aria-label="Sections" className="section-nav mb-4 flex gap-1 border-b border-slate-200">
            {(["chat", "documents", "members"] as Tab[]).map((t) => (
              <button key={t} onClick={() => setTab(t)} aria-current={tab === t}
                className={`section-tab px-4 py-2 text-sm capitalize ${tab === t ? "is-active border-b-2 border-indigo-600 font-medium" : "text-slate-600 hover:text-slate-900"}`}>
                {t}
              </button>
            ))}
          </nav>
          {tab === "members" && <Members ws={ws} meId={user.id} />}
          {tab !== "members" && !kb && (
            <p className="text-sm text-slate-600">{canEdit ? "Create a knowledge base to get started." : "No knowledge base yet. Ask an editor to create one."}</p>
          )}
          {tab === "documents" && kb && <Documents ws={ws} kb={kb} />}
          {tab === "chat" && kb && <Chat key={`${ws.id}-${kb.id}`} ws={ws} kb={kb} />}
        </>
      )}
      {renameTarget && <RenameDialog label={renameTarget.kind} value={renameValue} busy={renameBusy}
        onChange={setRenameValue} onCancel={() => setRenameTarget(null)} onSubmit={saveRename} />}
    </div>
  );
}
