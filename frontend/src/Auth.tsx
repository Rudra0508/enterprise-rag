import { useState } from "react";
import { http, login } from "./api";
import { Alert, Button, Field, errorText } from "./ui";

type Mode = "login" | "signup" | "verify" | "forgot" | "reset";

export default function Auth({ onLoggedIn }: { onLoggedIn: () => void }) {
  const resetToken = new URLSearchParams(location.search).get("token");
  const [mode, setMode] = useState<Mode>(location.pathname === "/reset-password" ? "reset" : "login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");

  function go(next: Mode, message = "") {
    setMode(next);
    setError("");
    setInfo(message);
    if (location.pathname !== "/") history.replaceState(null, "", "/");
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      if (mode === "login") {
        await login(email, password);
        onLoggedIn();
      } else if (mode === "signup") {
        await http.post("/auth/signup", { email, password, display_name: name });
        go("verify", "We sent a 6-digit code to your email.");
      } else if (mode === "verify") {
        await http.post("/auth/verify-email", { email, otp: code });
        go("login", "Email verified. You can log in now.");
      } else if (mode === "forgot") {
        await http.post("/auth/forgot-password", { email });
        setInfo("If that email has an account, a reset link is on its way.");
      } else {
        await http.post("/auth/reset-password", { token: resetToken ?? "", new_password: password });
        go("login", "Password changed. Please log in.");
      }
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  const titles: Record<Mode, string> = {
    login: "Log in", signup: "Create your account", verify: "Verify your email",
    forgot: "Reset your password", reset: "Choose a new password",
  };
  const link = (label: string, to: Mode) => (
    <button type="button" onClick={() => go(to)} className="text-indigo-600 hover:underline">{label}</button>
  );

  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-4">
      <div className="mb-6 flex items-center gap-3">
        <span className="brand-mark" aria-hidden="true">N</span>
        <div><h1 className="text-2xl font-semibold">Enterprise RAG</h1>
          <p className="mt-1 text-sm text-slate-600">Ask your company documents and check every answer against its sources.</p>
        </div>
      </div>
      <form onSubmit={submit} className="auth-card space-y-4 rounded-2xl border border-slate-200 bg-white p-6">
        <h2 className="text-lg font-medium">{titles[mode]}</h2>
        {info && <Alert kind="ok">{info}</Alert>}
        {error && <Alert kind="error">{error}</Alert>}
        {mode === "signup" && <Field label="Display name" required value={name} onChange={(e) => setName(e.target.value)} />}
        {mode !== "reset" && <Field label="Email" type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />}
        {mode === "verify" && <Field label="6-digit code" required inputMode="numeric" pattern="\d{6}" maxLength={6} value={code} onChange={(e) => setCode(e.target.value)} />}
        {(mode === "login" || mode === "signup" || mode === "reset") && (
          <Field label={mode === "reset" ? "New password" : "Password"} type="password" required minLength={mode === "login" ? 1 : 10}
            autoComplete={mode === "login" ? "current-password" : "new-password"} value={password} onChange={(e) => setPassword(e.target.value)} />
        )}
        {(mode === "signup" || mode === "reset") && <p className="text-xs text-slate-500">At least 10 characters. Avoid common passwords.</p>}
        <Button type="submit" disabled={busy} className="w-full">{busy ? "Please wait…" : titles[mode]}</Button>
        <div className="flex justify-between text-sm">
          {mode === "login" ? <>{link("Create account", "signup")}{link("Forgot password?", "forgot")}</> : link("Back to log in", "login")}
        </div>
        {mode === "verify" && (
          <button type="button" className="text-sm text-indigo-600 hover:underline"
            onClick={() => http.post("/auth/resend-otp", { email }).then(() => setInfo("A new code was sent.")).catch((e) => setError(errorText(e)))}>
            Send a new code
          </button>
        )}
      </form>
    </main>
  );
}
