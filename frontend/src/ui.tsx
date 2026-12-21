import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from "react";

export const input =
  "w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200";

export function Button({ className = "", ...p }: ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      {...p}
      className={`rounded-md bg-indigo-600 px-3 py-2 text-sm font-medium text-white hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-300 disabled:cursor-not-allowed disabled:opacity-50 ${className}`}
    />
  );
}

export function GhostButton({ className = "", ...p }: ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      {...p}
      className={`rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-100 focus:outline-none focus:ring-2 focus:ring-indigo-200 disabled:opacity-50 ${className}`}
    />
  );
}

export function Field({ label, ...p }: InputHTMLAttributes<HTMLInputElement> & { label: string }) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block font-medium text-slate-700">{label}</span>
      <input {...p} className={input} />
    </label>
  );
}

export function Alert({ kind, children }: { kind: "error" | "ok"; children: ReactNode }) {
  const color = kind === "error" ? "border-red-200 bg-red-50 text-red-800" : "border-green-200 bg-green-50 text-green-800";
  return (
    <div role={kind === "error" ? "alert" : "status"} className={`rounded-md border px-3 py-2 text-sm ${color}`}>
      {children}
    </div>
  );
}

export function RenameDialog({
  label, value, busy, onChange, onCancel, onSubmit,
}: {
  label: string;
  value: string;
  busy: boolean;
  onChange: (value: string) => void;
  onCancel: () => void;
  onSubmit: (event: React.FormEvent<HTMLFormElement>) => void;
}) {
  return (
    <div className="rename-backdrop">
      <form role="dialog" aria-modal="true" aria-labelledby="rename-title" onSubmit={onSubmit}
        className="rename-dialog rounded-2xl border border-slate-200 bg-white p-5 shadow-xl">
        <h2 id="rename-title" className="mb-1 text-lg font-semibold">Rename {label}</h2>
        <p className="mb-4 text-sm text-slate-500">Choose a name that helps you find it later.</p>
        <label className="block text-sm font-medium" htmlFor="rename-value">Name</label>
        <input id="rename-value" className={`${input} mt-1`} value={value} onChange={(event) => onChange(event.target.value)}
          autoFocus required maxLength={200} />
        <div className="mt-5 flex justify-end gap-2">
          <GhostButton type="button" onClick={onCancel} disabled={busy}>Cancel</GhostButton>
          <Button type="submit" disabled={busy || !value.trim()}>{busy ? "Saving…" : "Save name"}</Button>
        </div>
      </form>
    </div>
  );
}

export const Spinner = () => (
  <span className="inline-block h-4 w-4 animate-spin rounded-full border-2 border-indigo-600 border-t-transparent" aria-hidden />
);

export const errorText = (e: unknown) => (e instanceof Error ? e.message : "Something went wrong.");
