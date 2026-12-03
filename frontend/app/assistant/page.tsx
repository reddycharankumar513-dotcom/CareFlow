"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { WorkspaceShell } from "@/components/WorkspaceShell";
import { apiFetch } from "@/services/api";
import { useAuthStore } from "@/hooks/useAuthStore";

type Conversation = {
  id: string; revision: number; language: string; consent: boolean;
  messages: { role: string; text: string }[]; facts: Record<string, string>;
  is_emergency: boolean; expires_at: string; response?: string;
  missing_information: string[]; links: {label:string;href:string}[]; agent_trace: {agent:string;status:string}[]; sources: { title: string; url: string }[];
};
type Language = { code: string; name: string; conversation_supported: boolean };

export default function AssistantPage() {
  const { token, activeOrganizationId } = useAuthStore();
  const [session, setSession] = useState<Conversation | null>(null);
  const [history, setHistory] = useState<{id: string; created_at: string}[]>([]);
  const [languages, setLanguages] = useState<Language[]>([]);
  const [language, setLanguage] = useState("en");
  const [consent, setConsent] = useState(false);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const generation = useRef(0);
  const pending = useRef<{message: string; language: string; revision: number; request_id: string} | null>(null);

  useEffect(() => {
    const current = ++generation.current;
    setSession(null); setHistory([]); setError(""); setText(""); pending.current = null;
    if (!token || !activeOrganizationId) return;
    Promise.all([
      apiFetch<{languages: Language[]}>("/assistant/capabilities"),
      apiFetch<{id: string; created_at: string}[]>("/assistant/conversations"),
    ]).then(([capabilities, records]) => {
      if (generation.current === current) { setLanguages(capabilities.languages); setHistory(records); }
    }).catch(e => { if (generation.current === current) setError(String(e.message)); });
    return () => { generation.current++; };
  }, [token, activeOrganizationId]);

  async function run(action: () => Promise<void>) {
    setBusy(true); setError("");
    try { await action(); } catch (e) { setError(e instanceof Error ? e.message : "Request failed"); }
    finally { setBusy(false); }
  }
  async function start() {
    const current = generation.current;
    const result = await apiFetch<Conversation>("/assistant/conversations", {
      method: "POST", body: JSON.stringify({language: language === "auto" ? "en" : language, consent}),
    });
    if (current !== generation.current) return;
    setSession(result); pending.current = null;
    const records = await apiFetch<{id: string; created_at: string}[]>("/assistant/conversations");
    if (current === generation.current) setHistory(records);
  }
  async function send(event: FormEvent) {
    event.preventDefault();
    if (!session || !text.trim() || busy) return;
    const current = generation.current;
    const payload = pending.current ?? {message: text.trim(), language, revision: session.revision, request_id: crypto.randomUUID()};
    pending.current = payload;
    await run(async () => {
      const result = await apiFetch<Conversation>(`/assistant/conversations/${session.id}/messages`, {method: "POST", body: JSON.stringify(payload)});
      if (current !== generation.current) return;
      setSession(result); setText(""); pending.current = null;
    });
  }
  async function load(id: string) {
    const current = generation.current;
    const result = await apiFetch<Conversation>(`/assistant/conversations/${id}`);
    if (current !== generation.current) return;
    setSession(result); setLanguage(result.language); pending.current = null; setText("");
  }
  function download() {
    if (!session) return;
    const url = URL.createObjectURL(new Blob([JSON.stringify(session, null, 2)], {type: "application/json"}));
    const link = document.createElement("a"); link.href = url; link.download = "careflow-conversation.json"; link.click(); URL.revokeObjectURL(url);
  }

  if (!token) return <main className="p-8"><Link href="/login">Sign in to use the CareFlow assistant</Link></main>;
  return <WorkspaceShell title="Your healthcare assistant" description="Multilingual patient support and live operational handoffs in your CareFlow organization.">
    <div className="max-w-6xl">
      <p className="rounded-xl border border-amber-200 bg-amber-50 p-4 mb-6">Development intake assistant ? clinician review required. This service cannot diagnose or prescribe. Voice and external AI integrations are unavailable. For an emergency, seek immediate professional help.</p>
      {error && <div role="alert" className="rounded-lg bg-red-50 text-red-800 p-4 mb-4">{error} {pending.current && "Retrying Send will reuse the same request to avoid duplicates."}</div>}
      <div className="grid md:grid-cols-[260px_1fr] gap-6">
        <aside className="rounded-2xl border bg-white p-5 space-y-4">
          <label className="block font-medium" htmlFor="language">Conversation language</label>
          <select id="language" className="border rounded-lg p-2 w-full" value={language} onChange={e => setLanguage(e.target.value)} disabled={busy}>
            <option value="auto">Detect script / keep current</option>
            {languages.map(l => <option key={l.code} value={l.code}>{l.name}{l.conversation_supported ? "" : " (English fallback)"}</option>)}
          </select>
          <p className="text-xs text-slate-500">Script detection is approximate. Select Hindi or Marathi explicitly when needed.</p>
          <label className="flex gap-2 text-sm"><input type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)} />I consent to storing my conversation, encrypted, for seven days. No external AI processing.</label>
          <button className="w-full bg-teal-700 text-white rounded-lg p-3 disabled:opacity-50" disabled={busy} onClick={() => run(start)}>New conversation</button>
          <p className="text-xs text-slate-500">Without consent, emergency screening remains available and your message text is not stored.</p>
          <h2 className="font-semibold pt-3">Your conversations</h2>
          <ul className="space-y-2">{history.map((h, i) => <li key={h.id}><button disabled={busy} className="text-sm underline text-teal-800" onClick={() => run(() => load(h.id))}>Conversation {i + 1} ? {new Date(h.created_at).toLocaleDateString()}</button></li>)}</ul>
        </aside>
        <section className="rounded-2xl border bg-white p-5 flex flex-col min-h-[550px]">
          {!session ? <div className="m-auto text-center text-slate-500"><h2 className="text-xl font-semibold text-slate-800 mb-2">Start with your own words</h2><p>Choose a language and start a conversation.</p></div> : <>
            <div className="flex justify-between flex-wrap gap-3 border-b pb-3 text-sm"><span>Encrypted history ? expires {new Date(session.expires_at).toLocaleDateString()}</span><div className="flex gap-4"><button onClick={download}>Export JSON</button><button disabled={busy} className="text-red-700" onClick={() => run(async () => {
              const current = generation.current;
              await apiFetch(`/assistant/conversations/${session.id}`, {method: "DELETE"});
              if (current !== generation.current) return;
              setSession(null); setHistory(h => h.filter(x => x.id !== session.id)); pending.current = null;
            })}>Delete conversation</button></div></div>
            {session.is_emergency && <div role="alert" className="bg-red-50 border border-red-300 rounded-lg p-4 mt-4 text-red-900 font-medium">{session.response ?? session.messages.at(-1)?.text}</div>}
            <div aria-live="polite" aria-relevant="additions" role="log" className="flex-1 py-4 space-y-4 max-h-[500px] overflow-y-auto">
              {session.messages.map((m, i) => <div key={i} className={`rounded-xl p-4 ${m.role === "user" ? "bg-teal-50 ml-8" : "bg-slate-100 mr-8"}`}><p className="text-xs font-semibold mb-1">{m.role === "user" ? "You" : "CareFlow"}</p><p className="whitespace-pre-wrap" lang={m.role === "assistant" ? session.language : undefined}>{m.text}</p></div>)}
              {!session.consent && session.response && <p>{session.response}</p>}
              {session.messages.length === 0 && !session.response && <p className="text-slate-500">Send a greeting to begin. Reported symptoms will be collected one question at a time.</p>}
            </div>
            {Object.keys(session.facts).length > 0 && <details className="border rounded-lg p-3 mb-4"><summary>Patient-reported summary ? clinician review needed</summary><dl>{Object.entries(session.facts).map(([key, value]) => <div key={key} className="mt-2"><dt className="font-medium capitalize">{key.replaceAll("_", " ")}</dt><dd>{value}</dd></div>)}</dl></details>}
            {session.links?.length > 0 && <nav aria-label="Assistant workflow links" className="flex flex-wrap gap-3 mb-4">{session.links.map(link => <Link key={link.href} href={link.href} className="rounded-lg bg-teal-50 text-teal-900 px-3 py-2 text-sm underline">{link.label}</Link>)}</nav>}
            {session.agent_trace?.length > 0 && <p className="text-xs text-slate-500 mb-3">Agent handoff: {session.agent_trace.filter(s => s.status !== "skipped").map(s => s.agent).join(" > ")}</p>}
            {session.sources.map(s => <a key={s.url} className="underline text-sm mb-2" href={s.url} target="_blank" rel="noreferrer">{s.title}</a>)}
            <form onSubmit={send} className="flex gap-2"><label className="sr-only" htmlFor="message">Your message</label><input id="message" value={text} maxLength={2000} onChange={e => setText(e.target.value)} disabled={busy || !!pending.current} placeholder="Type your message?" className="flex-1 min-w-0 rounded-lg border p-3" /><button className="bg-teal-700 text-white px-5 rounded-lg disabled:opacity-50" disabled={busy || !text.trim()}>{busy ? "Sending?" : pending.current ? "Retry send" : "Send"}</button></form>
          </>}
        </section>
      </div>
    </div>
  </WorkspaceShell>;
}
