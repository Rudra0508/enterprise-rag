import { useCallback, useEffect, useState } from "react";
import { http, type Member, type Role, type Workspace } from "./api";
import { Alert, Button, GhostButton, errorText, input } from "./ui";

export default function Members({ ws, meId }: { ws: Workspace; meId: string }) {
  const [members, setMembers] = useState<Member[]>([]);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Role>("viewer");
  const [error, setError] = useState("");
  const isAdmin = ws.role === "admin";
  const base = `/workspaces/${ws.id}/members`;

  const load = useCallback(() => http.get<Member[]>(base).then(setMembers).catch((e) => setError(errorText(e))), [base]);
  useEffect(() => { void load(); }, [load]);

  const run = (action: Promise<unknown>) => action.then(() => { setError(""); return load(); }).catch((e) => setError(errorText(e)));

  return (
    <section className="space-y-4">
      <h2 className="text-lg font-medium">Members</h2>
      {error && <Alert kind="error">{error}</Alert>}
      <ul className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
        {members.map((m) => (
          <li key={m.user_id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm">
            <span><b>{m.display_name}</b> <span className="text-slate-500">{m.email}</span></span>
            <span className="flex items-center gap-2">
              {isAdmin ? (
                <select aria-label={`Role of ${m.email}`} className={`${input} w-28`} value={m.role}
                  onChange={(e) => run(http.patch(`${base}/${m.user_id}`, { role: e.target.value }))}>
                  <option>viewer</option><option>editor</option><option>admin</option>
                </select>
              ) : <span className="rounded bg-slate-100 px-2 py-1">{m.role}</span>}
              {(isAdmin || m.user_id === meId) && (
                <GhostButton onClick={() => confirm(m.user_id === meId ? "Leave this workspace?" : `Remove ${m.email}?`) && run(http.del(`${base}/${m.user_id}`))}>
                  {m.user_id === meId ? "Leave" : "Remove"}
                </GhostButton>
              )}
            </span>
          </li>
        ))}
      </ul>
      {isAdmin && (
        <form className="flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); void run(http.post(base, { email, role }).then(() => setEmail(""))); }}>
          <input className={`${input} max-w-xs`} type="email" required placeholder="Email of a registered user" aria-label="Email" value={email} onChange={(e) => setEmail(e.target.value)} />
          <select aria-label="Role" className={`${input} w-28`} value={role} onChange={(e) => setRole(e.target.value as Role)}>
            <option>viewer</option><option>editor</option><option>admin</option>
          </select>
          <Button type="submit">Add member</Button>
        </form>
      )}
    </section>
  );
}
