"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import ApiStatus from "@/components/ApiStatus";
import { Button, ErrorBox } from "@/components/ui";
import { useAuth } from "@/lib/auth";

const DEMO_PASSWORD = "demo1234";
const DEMO_USERS = [
  {
    email: "builder@nordhafen.example",
    name: "Lena Hartmann",
    role: "Builder",
    does: "Edits extraction templates, runs the eval bench, compares models and prompts.",
  },
  {
    email: "reviewer@nordhafen.example",
    name: "Jonas Weber",
    role: "Reviewer",
    does: "Accounts payable clerk: works the human review tasks, uploads invoices.",
  },
];

export default function LoginPage() {
  const { login } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const signIn = async (address: string, secret: string) => {
    setBusy(true);
    setError(null);
    try {
      await login(address, secret);
      router.replace("/");
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  };

  return (
    <main className="mx-auto grid min-h-screen max-w-5xl items-center gap-10 px-6 py-12 lg:grid-cols-2">
      <section>
        <div className="mb-5 inline-flex items-center gap-2 rounded-full bg-teal-50 px-3 py-1 text-xs font-medium text-teal-800 ring-1 ring-teal-200">
          Intelligent document processing demo
        </div>
        <h1 className="text-4xl font-semibold tracking-tight text-slate-900">Invoice IDP Studio</h1>
        <p className="mt-4 text-slate-600">
          Supplier invoices arrive at <strong>Nordhafen Logistik GmbH</strong>. An LLM extracts the fields into a JSON
          schema, deterministic rules check them, and only uncertain documents go to a person. An evaluation bench
          compares models and prompts on accuracy, latency and cost.
        </p>
        <ul className="mt-6 space-y-2 text-sm text-slate-600">
          <li>• Demo mode replays recorded model responses: no API key needed.</li>
          <li>• Every document records its path through the BPMN process.</li>
          <li>• Data resets every night.</li>
        </ul>
        <div className="mt-6">
          <ApiStatus />
        </div>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="text-lg font-semibold text-slate-900">Try it: pick a role</h2>
        <div className="mt-4 space-y-3">
          {DEMO_USERS.map((user) => (
            <button
              key={user.email}
              disabled={busy}
              onClick={() => signIn(user.email, DEMO_PASSWORD)}
              className="w-full rounded-xl border border-slate-200 p-4 text-left transition hover:border-teal-600 hover:bg-teal-50/40 disabled:opacity-60"
            >
              <div className="font-medium text-slate-900">
                Log in as {user.role} <span className="font-normal text-slate-500">· {user.name}</span>
              </div>
              <div className="mt-1 text-sm text-slate-500">{user.does}</div>
            </button>
          ))}
        </div>

        <form
          className="mt-6 space-y-3 border-t border-slate-100 pt-5"
          onSubmit={(event) => {
            event.preventDefault();
            signIn(email, password);
          }}
        >
          <p className="text-xs text-slate-500">
            Or sign in by hand (password <code>{DEMO_PASSWORD}</code>):
          </p>
          <input
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            placeholder="Email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <input
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            placeholder="Password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          <Button type="submit" disabled={busy} className="w-full">
            Sign in
          </Button>
          <ErrorBox error={error} />
        </form>
      </section>
    </main>
  );
}
