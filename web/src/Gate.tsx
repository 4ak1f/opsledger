import { useCallback, useEffect, useState, type ReactNode } from "react";
import { call } from "./api";
import { Mark } from "./Brand";

interface Me { sign_in_needed: boolean; name: string; role: string }

/** Shows the sign-in form only when this installation has users. */
export function Gate({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [form, setForm] = useState({ name: "", password: "" });
  const [problem, setProblem] = useState("");
  const load = useCallback(() => call<Me>("/api/me").then(setMe, (e: Error) => setProblem(e.message)), []);
  useEffect(() => void load(), [load]);

  if (!me) return problem ? <p className="notice error" role="alert">{problem}</p> : null;
  if (me.sign_in_needed) {
    return (
      <form
        className="signin"
        onSubmit={(e) => {
          e.preventDefault();
          setProblem("");
          call("/api/login", "POST", form).then(load, (error: Error) => setProblem(error.message));
        }}
      >
        <h1><Mark />OpsLedger</h1>
        <label>Name<input autoComplete="username" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
        <label>Password<input type="password" autoComplete="current-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></label>
        <button className="primary">Sign in</button>
        {problem && <p className="notice error" role="alert">{problem}</p>}
      </form>
    );
  }
  return (
    <>
      {me.name && (
        <p className="who">
          {me.name} ({me.role}){" "}
          <button className="quiet" onClick={() => void call("/api/logout", "POST").then(load)}>Sign out</button>
        </p>
      )}
      {children}
    </>
  );
}
