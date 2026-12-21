import { useCallback, useEffect, useRef, useState } from "react";
import { http, type Doc, type KnowledgeBase, type Workspace } from "./api";
import { Alert, GhostButton, Spinner, errorText } from "./ui";

const badge: Record<string, string> = {
  indexed: "bg-green-100 text-green-800", failed: "bg-red-100 text-red-800",
  processing: "bg-amber-100 text-amber-800", uploaded: "bg-slate-100 text-slate-700",
  deleting: "bg-slate-100 text-slate-700",
};
const size = (b: number) => (b > 1e6 ? `${(b / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1e3))} KB`);

export default function Documents({ ws, kb }: { ws: Workspace; kb: KnowledgeBase }) {
  const [docs, setDocs] = useState<Doc[] | null>(null);
  const [error, setError] = useState("");
  const [uploading, setUploading] = useState(false);
  const [over, setOver] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const canEdit = ws.role !== "viewer" && !kb.archived;
  const base = `/workspaces/${ws.id}/knowledge-bases/${kb.id}/documents`;

  const load = useCallback(
    () => http.get<Doc[]>(base).then(setDocs).catch((e) => setError(errorText(e))), [base]);
  useEffect(() => { setDocs(null); void load(); }, [load]);

  const busy = docs?.some((d) => d.status === "uploaded" || d.status === "processing");
  useEffect(() => {
    if (!busy) return;
    const timer = setInterval(() => void load(), 3000); // status updates by itself
    return () => clearInterval(timer);
  }, [busy, load]);

  async function upload(files: FileList | null) {
    if (!files?.length) return;
    setUploading(true);
    setError("");
    for (const file of Array.from(files)) {
      try { await http.upload(base, file); } catch (e) { setError(`${file.name}: ${errorText(e)}`); }
    }
    setUploading(false);
    if (fileInput.current) fileInput.current.value = "";
    await load();
  }

  const act = (p: Promise<unknown>) => p.then(load).catch((e) => setError(errorText(e)));

  return (
    <section className="space-y-4">
      <h2 className="text-lg font-medium">Documents in “{kb.name}”</h2>
      {error && <Alert kind="error">{error}</Alert>}
      {canEdit && (
        <div
          onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
          onDrop={(e) => { e.preventDefault(); setOver(false); void upload(e.dataTransfer.files); }}
          className={`rounded-lg border-2 border-dashed p-6 text-center text-sm ${over ? "border-indigo-500 bg-indigo-50" : "border-slate-300 bg-white"}`}>
          <p className="mb-2">Drag PDF, DOCX or TXT files here (max 20 MB each)</p>
          <input ref={fileInput} id="file" type="file" multiple accept=".pdf,.docx,.txt" className="sr-only" onChange={(e) => void upload(e.target.files)} />
          <label htmlFor="file" className="cursor-pointer rounded-md bg-indigo-600 px-3 py-2 font-medium text-white focus-within:ring-2 hover:bg-indigo-700">
            {uploading ? "Uploading…" : "Choose files"}
          </label>
        </div>
      )}
      {!canEdit && <p className="text-sm text-slate-600">{kb.archived ? "This knowledge base is archived." : "You can view documents but not change them."}</p>}
      {docs === null && !error && <p className="text-sm"><Spinner /> Loading…</p>}
      {docs?.length === 0 && <p className="text-sm text-slate-600">No documents yet.</p>}
      {!!docs?.length && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-100 text-slate-600">
              <tr><th className="px-3 py-2">File</th><th>Status</th><th>Size</th><th>Pages</th><th>Chunks</th><th /></tr>
            </thead>
            <tbody>
              {docs.map((d) => (
                <tr key={d.id} className="border-t border-slate-100 align-top">
                  <td className="px-3 py-2">{d.filename}{d.error && <div className="text-xs text-red-700">{d.error}</div>}</td>
                  <td><span className={`rounded px-2 py-0.5 text-xs ${badge[d.status] ?? ""}`}>{d.status}</span></td>
                  <td>{size(d.size_bytes)}</td><td>{d.page_count ?? "–"}</td><td>{d.chunk_count ?? "–"}</td>
                  <td className="space-x-2 py-1 text-right">
                    {canEdit && d.status === "failed" && <GhostButton onClick={() => void act(http.post(`${base}/${d.id}/retry`))}>Retry</GhostButton>}
                    {canEdit && <GhostButton onClick={() => confirm(`Delete ${d.filename}?`) && void act(http.del(`${base}/${d.id}`))}>Delete</GhostButton>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
