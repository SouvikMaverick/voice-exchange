import { Headphones, LayoutGrid, Mic, MicOff, Paperclip, RotateCcw, SendHorizonal, Volume2, VolumeX, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, getUserId, upload } from "../api";
import { Blocks } from "../chat/Blocks";
import type { Attachment, ChatMessage, ChatResponse } from "../chat/types";
import { Button, useAsync } from "../components/ui";
import { speak, stopSpeaking, useSpeechInput } from "../lib/speech";
import { extractFrames } from "../lib/video";
import { useUser } from "../user";

const hasDevanagari = (s: string) => /[\u0900-\u097F]/.test(s);
const storeKey = (uid: number | null) => `vx_chat_${uid ?? "anon"}`;
let counter = 0;
const nextId = () => `${Date.now()}-${counter++}`;
const FILLERS = ["One moment.", "Let me check.", "Sure, give me a second."];
const FILLERS_HI = ["एक मिनट।", "ज़रा रुकिए।", "एक सेकंड।"];
const MEDIA_FILLER = { en: "Let me take a look.", hi: "ज़रा देखकर बताता हूँ।" };
const serverLanguage = (bcp47: string): "hi" | "en" => (bcp47 === "hi-IN" ? "hi" : "en");

/** Keep spoken replies short; the full text and cards stay on screen. */
function spoken(text: string): string {
  const flat = text.replace(/\s+/g, " ").trim();
  const parts = flat.match(/[^.!?।]+[.!?।]?/g) ?? [flat];
  let out = "";
  for (const p of parts) {
    if ((out + p).length > 230 && out) break;
    out += p;
  }
  const last = parts[parts.length - 1];
  if (last && last.includes("?") && !out.includes(last)) out += " " + last.trim();
  return out.trim() || flat.slice(0, 230);
}

const STARTERS = {
  provider: [
    "I have a commercial kitchen in Koramangala available after 3 PM for ₹1,500 per day",
    "What capacity of mine is sitting idle?",
    "Anything waiting for my approval?",
    "Which resources are in demand?",
  ],
  buyer: [
    "I want to start a cloud kitchen in Bengaluru with a budget of ₹40,000",
    "Find cold storage near HSR Layout",
    "Where is demand growing for commercial kitchens?",
    "Show my enquiries",
  ],
};

function load(uid: number | null): { sessionId: string | null; messages: ChatMessage[] } {
  try {
    const raw = sessionStorage.getItem(storeKey(uid));
    if (raw) return JSON.parse(raw);
  } catch {
    /* corrupt storage: start fresh */
  }
  return { sessionId: null, messages: [] };
}

function Typed({ text }: { text: string }) {
  const tokens = useMemo(() => text.split(/(\s+)/), [text]);
  const [n, setN] = useState(0);
  useEffect(() => {
    if (n >= tokens.length) return;
    const t = setTimeout(() => setN((x) => x + 2), 28);
    return () => clearTimeout(t);
  }, [n, tokens]);
  return <>{tokens.slice(0, n).join("")}</>;
}

export default function Chat() {
  const { user, users, switchUser } = useUser();
  const activeUid = user?.id ?? getUserId();
  const initial = useRef(load(activeUid)).current;
  const [messages, setMessages] = useState<ChatMessage[]>(initial.messages);
  const [sessionId, setSessionId] = useState<string | null>(initial.sessionId);
  const [input, setInput] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState<number | null>(null);
  const [voiceOut, setVoiceOut] = useState(localStorage.getItem("vx_voice_out") !== "off");
  const [bargeIn, setBargeIn] = useState(localStorage.getItem("vx_barge") === "on");
  const [lang, setLang] = useState("en-IN");
  const [handsFree, setHandsFree] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const status = useAsync(() => api.get<{ enabled: boolean }>("/ai/status"), []);

  // Refs let long-lived speech callbacks see current values.
  const busyRef = useRef(false);
  const handsFreeRef = useRef(false);
  const voiceOutRef = useRef(voiceOut);
  const bargeRef = useRef(bargeIn);
  const langRef = useRef(lang);
  const sessionRef = useRef(sessionId);
  const speakingRef = useRef(false);
  const tokenRef = useRef(0);
  const endRef = useRef<HTMLDivElement>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const speechRef = useRef<ReturnType<typeof useSpeechInput> | null>(null);
  handsFreeRef.current = handsFree;
  voiceOutRef.current = voiceOut;
  bargeRef.current = bargeIn;
  langRef.current = lang;
  sessionRef.current = sessionId;

  const interrupt = useCallback(() => {
    tokenRef.current++;
    speakingRef.current = false;
    setSpeaking(false);
    stopSpeaking();
  }, []);

  const bufferRef = useRef("");
  const interimRef = useRef("");
  const timerRef = useRef<ReturnType<typeof setTimeout>>();
  const sendRef = useRef<(t: string) => void>(() => {});
  const [heard, setHeard] = useState("");

  // Send what was heard once the user has been quiet long enough; sentences that sound unfinished get extra time.
  const flush = (): boolean => {
    clearTimeout(timerRef.current);
    const t = `${bufferRef.current} ${interimRef.current}`.trim();
    bufferRef.current = "";
    interimRef.current = "";
    setHeard("");
    if (!t) return false;
    speechRef.current?.abort();
    sendRef.current(t);
    return true;
  };
  const armTimer = () => {
    clearTimeout(timerRef.current);
    const t = `${bufferRef.current} ${interimRef.current}`.trim();
    setHeard(t);
    if (!t) return;
    const unfinished = /(\b(and|but|or|for|at|to|with|of|in|on|the|a|an|my|is|are|from|until|till|after|before|per|about|because|so|that|if|then)|(और|का|की|के|में|से|को|पर|लेकिन|क्योंकि|तो|कि))[\s,.]*$/i.test(t);
    timerRef.current = setTimeout(flush, unfinished ? 3500 : 2000);
  };

  const speech = useSpeechInput(
    (t) => {
      if (!t) return;
      bufferRef.current = `${bufferRef.current} ${t}`.trim();
      interimRef.current = "";
      armTimer();
    },
    {
      continuous: true,
      onEnded: () => {
        if (flush()) return;
        // With barge-in the recognizer idles while the assistant talks; that silence is not "stop".
        if (speakingRef.current && bargeRef.current) return;
        setHandsFree(false);
      },
      onInterim: (t) => {
        interimRef.current = t;
        armTimer();
        if (speakingRef.current && bargeRef.current && t.trim().length > 2) interrupt();
      },
    },
  );
  speechRef.current = speech;
  sendRef.current = (t: string) => void send(t);

  useEffect(() => () => clearTimeout(timerRef.current), []);

  useEffect(() => {
    if (activeUid === null) return;
    const slim = messages.slice(-60).map(({ fresh: _f, ...m }) => ({ ...m, attachments: m.attachments?.map((a) => ({ name: a.name, kind: a.kind })) }));
    sessionStorage.setItem(storeKey(activeUid), JSON.stringify({ sessionId, messages: slim }));
  }, [messages, sessionId, activeUid]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, busy]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") interrupt();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [interrupt]);

  const push = (m: Omit<ChatMessage, "id">) => setMessages((prev) => [...prev.map((x) => (x.fresh ? { ...x, fresh: false } : x)), { ...m, id: nextId() }]);

  const afterReply = useCallback(
    async (text: string, replyLang?: string) => {
      let completed = true;
      if (voiceOutRef.current) {
        // Headphones mode keeps listening while the assistant talks so the user can cut in by voice.
        if (handsFreeRef.current && bargeRef.current) speechRef.current?.start(langRef.current);
        const token = ++tokenRef.current;
        speakingRef.current = true;
        setSpeaking(true);
        await speak(spoken(text), replyLang ?? (hasDevanagari(text) ? "hi-IN" : langRef.current));
        completed = tokenRef.current === token;
        if (completed) {
          speakingRef.current = false;
          setSpeaking(false);
        }
      }
      if (completed && handsFreeRef.current && !busyRef.current) speechRef.current?.start(langRef.current);
    },
    [],
  );

  const receive = useCallback(
    (res: ChatResponse) => {
      setSessionId(res.session_id);
      if (res.lang) {
        langRef.current = res.lang; // the next listen follows the language the conversation is in
        setLang(res.lang);
      }
      push({ role: "assistant", text: res.reply, blocks: res.blocks, suggestions: res.suggestions, pending: res.pending, fresh: true });
      afterReply(res.reply, res.lang);
    },
    [afterReply],
  );

  const fail = useCallback((message: string) => {
    push({ role: "assistant", text: message, error: true });
    if (handsFreeRef.current) setHandsFree(false);
  }, []);

  async function send(text: string, toSend: File[] = files) {
    const t = text.trim();
    if (busyRef.current || (!t && toSend.length === 0)) return;
    clearTimeout(timerRef.current);
    bufferRef.current = "";
    interimRef.current = "";
    setHeard("");
    interrupt();
    speechRef.current?.abort();
    setNotice(null);
    const attachments: Attachment[] = toSend.map((f) => ({ name: f.name, kind: f.type.startsWith("video") ? "video" : "image", url: URL.createObjectURL(f) }));
    setMessages((prev) => [...prev.map((m) => ({ ...m, fresh: false, resolved: m.pending ? true : m.resolved })), { id: nextId(), role: "user", text: t, attachments }]);
    setInput("");
    setFiles([]);
    busyRef.current = true;
    setBusy(true);
    // A short spoken cue keeps a voice conversation from going silent while the server works.
    const cueLang = serverLanguage(langRef.current);
    const filler = voiceOutRef.current
      ? setTimeout(() => {
          const pool = cueLang === "hi" ? FILLERS_HI : FILLERS;
          speak(toSend.length ? MEDIA_FILLER[cueLang] : pool[Math.floor(Math.random() * pool.length)], langRef.current);
        }, 2200)
      : undefined;
    try {
      const fd = new FormData();
      fd.append("text", t);
      fd.append("language", cueLang);
      if (sessionRef.current) fd.append("session_id", sessionRef.current);
      const video = toSend.find((f) => f.type.startsWith("video"));
      for (const f of toSend) fd.append("files", f);
      if (video) {
        const { frames, duration } = await extractFrames(video, 6);
        if (duration > 60) throw new Error(`That video is ${Math.round(duration)} seconds long. Please send a clip of 60 seconds or less.`);
        frames.forEach((b, i) => fd.append("frames", b, `frame${i}.jpg`));
        if (duration) fd.append("duration_seconds", String(duration));
      }
      setProgress(toSend.length ? 0 : null);
      const res = await upload<ChatResponse>("/chat/message", fd, setProgress);
      clearTimeout(filler);
      receive(res);
    } catch (e) {
      clearTimeout(filler);
      stopSpeaking();
      fail((e as Error).message);
    } finally {
      busyRef.current = false;
      setBusy(false);
      setProgress(null);
    }
  }

  async function decide(msg: ChatMessage, decision: "confirm" | "cancel") {
    if (!msg.pending || busyRef.current) return;
    interrupt();
    busyRef.current = true;
    setBusy(true);
    setMessages((prev) => prev.map((m) => (m.id === msg.id ? { ...m, resolved: true } : m)));
    try {
      receive(await api.post<ChatResponse>("/chat/confirm", { session_id: sessionRef.current, action_id: msg.pending.id, decision, language: serverLanguage(langRef.current) }));
    } catch (e) {
      fail((e as Error).message);
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }

  function startTalking() {
    setHandsFree(true);
    handsFreeRef.current = true;
    speech.start(lang);
  }

  function toggleMic() {
    if (speakingRef.current) {
      interrupt(); // cut the assistant off and take the floor
      startTalking();
      return;
    }
    if (handsFree || speech.listening) {
      if (flush()) return; // tapping the mic while talking means "I'm done"
      setHandsFree(false);
      handsFreeRef.current = false;
      speech.abort();
      return;
    }
    startTalking();
  }

  function reset() {
    interrupt();
    speech.abort();
    setHandsFree(false);
    setMessages([]);
    setSessionId(null);
    sessionStorage.removeItem(storeKey(user?.id ?? null));
  }

  function addFiles(list: FileList | File[] | null) {
    if (!list) return;
    // Copy now: clearing the input afterwards empties a live FileList.
    const picked = Array.from(list);
    const ok = picked.filter((f) => /^(image|video)\//.test(f.type));
    if (ok.length < picked.length) setNotice("Only photos and videos can be attached.");
    if (ok.length) setFiles((prev) => [...prev, ...ok].slice(0, 10));
  }

  const lastAssistant = [...messages].reverse().find((m) => m.role === "assistant");
  const starters = user?.user_type === "buyer" ? STARTERS.buyer : STARTERS.provider;
  const canSend = input.trim().length > 0 || files.length > 0;
  const listening = speech.listening;
  const previews = useMemo(() => files.map((f) => ({ f, url: f.type.startsWith("image") ? URL.createObjectURL(f) : null })), [files]);

  return (
    <div
      className="flex h-screen flex-col bg-slate-50"
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        addFiles(e.dataTransfer.files);
      }}
    >
      <header className="flex items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 py-3">
        <div className="flex items-center gap-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-brand-400 to-brand-600 text-white"><Mic className="h-4 w-4" /></span>
          <div className="text-sm font-semibold tracking-wide">VOICE EXCHANGE</div>
        </div>
        <div className="flex items-center gap-1.5 text-sm">
          <span className={`hidden rounded-full px-2.5 py-1 text-xs font-medium sm:inline ${status.data?.enabled ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"}`}>
            {status.data ? (status.data.enabled ? "Gemini" : "Rules-only") : "…"}
          </span>
          <select
            value={user?.id ?? ""}
            onChange={(e) => switchUser(Number(e.target.value))}
            className="max-w-[9.5rem] rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs"
            aria-label="Switch demo user"
          >
            {users.map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}
          </select>
          <IconBtn
            label={bargeIn ? "Headphones mode on: you can talk over the assistant" : "Headphones mode: talk over the assistant (use headphones)"}
            active={bargeIn}
            onClick={() => { const v = !bargeIn; setBargeIn(v); localStorage.setItem("vx_barge", v ? "on" : "off"); }}
          >
            <Headphones className="h-4 w-4" />
          </IconBtn>
          <IconBtn label={voiceOut ? "Mute spoken replies" : "Unmute spoken replies"} onClick={() => { const v = !voiceOut; setVoiceOut(v); localStorage.setItem("vx_voice_out", v ? "on" : "off"); if (!v) interrupt(); }}>
            {voiceOut ? <Volume2 className="h-4 w-4" /> : <VolumeX className="h-4 w-4" />}
          </IconBtn>
          <IconBtn label="New conversation" onClick={reset}><RotateCcw className="h-4 w-4" /></IconBtn>
          <Link to="/dashboard" aria-label="Classic view" title="Classic view" className="rounded-lg p-2 text-slate-500 hover:bg-slate-100"><LayoutGrid className="h-4 w-4" /></Link>
        </div>
      </header>

      <main className="flex-1 overflow-y-auto">
        <div className="mx-auto w-full max-w-3xl px-4 py-6">
          {messages.length === 0 ? (
            <div className="flex flex-col items-center pt-10 text-center sm:pt-20">
              <button
                onClick={toggleMic}
                disabled={!speech.supported}
                aria-label="Start talking"
                className="flex h-28 w-28 items-center justify-center rounded-full bg-gradient-to-br from-brand-400 to-brand-600 text-white shadow-lg shadow-brand-500/30 transition hover:scale-105 disabled:opacity-50"
              >
                <Mic className="h-12 w-12" />
              </button>
              <h1 className="mt-6 text-2xl font-semibold text-slate-900">{user ? `Hi ${user.name.split(" ")[0]}, ` : ""}what would you like to do?</h1>
              <p className="mt-2 max-w-md text-sm text-slate-500">
                {speech.supported ? "Tap the mic and just talk. " : "Type below. "}Say what you have or what you need, in English or Hindi, and add photos or a short video if you like.
                {speech.supported && " Speaking Hindi? Tap EN next to the mic to switch to हि."}
              </p>
              <div className="mt-8 grid w-full gap-2 sm:grid-cols-2">
                {starters.map((s) => (
                  <button key={s} onClick={() => send(s)} className="rounded-2xl border border-slate-200 bg-white p-3 text-left text-sm text-slate-700 shadow-sm transition hover:border-brand-500">
                    {s}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="space-y-5">
              {messages.map((m) => (
                <div key={m.id} className={m.role === "user" ? "flex justify-end" : "flex gap-3"}>
                  {m.role === "assistant" && (
                    <span className="mt-1 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-brand-400 to-brand-600 text-white"><Mic className="h-3.5 w-3.5" /></span>
                  )}
                  <div className={m.role === "user" ? "max-w-[85%]" : "min-w-0 flex-1"}>
                    {m.role === "user" ? (
                      <div className="rounded-3xl rounded-br-md bg-brand-500 px-4 py-2.5 text-sm text-white">
                        {m.attachments && m.attachments.length > 0 && (
                          <div className="mb-2 flex flex-wrap gap-2">
                            {m.attachments.map((a, i) =>
                              a.url ? (
                                a.kind === "image" ? <img key={i} src={a.url} alt={a.name} className="h-20 w-20 rounded-xl object-cover" /> : <video key={i} src={a.url} className="h-20 rounded-xl" muted />
                              ) : (
                                <span key={i} className="rounded-lg bg-white/20 px-2 py-1 text-xs">{a.kind}: {a.name}</span>
                              ),
                            )}
                          </div>
                        )}
                        {m.text && <div className="whitespace-pre-line">{m.text}</div>}
                      </div>
                    ) : (
                      <>
                        <div className={`whitespace-pre-line text-[15px] leading-relaxed ${m.error ? "text-rose-700" : "text-slate-800"}`}>
                          {m.fresh ? <Typed text={m.text} /> : m.text}
                        </div>
                        {m.blocks && m.blocks.length > 0 && <Blocks blocks={m.blocks} />}
                        {m.pending && (
                          <div className={`mt-3 rounded-2xl border p-3 ${m.resolved ? "border-slate-200 bg-slate-100 opacity-60" : "border-brand-500/40 bg-violet-50"}`}>
                            <div className="text-sm font-medium text-slate-800">{m.pending.summary}</div>
                            {!m.resolved && (
                              <div className="mt-2 flex flex-wrap items-center gap-2">
                                <Button className="px-4 py-1.5" onClick={() => decide(m, "confirm")} disabled={busy}>{m.pending.confirm_label}</Button>
                                <Button variant="secondary" className="px-4 py-1.5" onClick={() => decide(m, "cancel")} disabled={busy}>Not now</Button>
                                <span className="text-xs text-slate-500">or just say “yes”</span>
                              </div>
                            )}
                          </div>
                        )}
                      </>
                    )}
                  </div>
                </div>
              ))}
              {busy && (
                <div className="flex items-center gap-3">
                  <span className="flex h-7 w-7 items-center justify-center rounded-full bg-gradient-to-br from-brand-400 to-brand-600 text-white"><Mic className="h-3.5 w-3.5" /></span>
                  <div className="flex items-center gap-1.5 text-slate-400">
                    <Dot d="0ms" /><Dot d="150ms" /><Dot d="300ms" />
                    {progress !== null && progress < 100 && <span className="ml-2 text-xs">uploading {progress}%</span>}
                    {progress === 100 && <span className="ml-2 text-xs">looking at it…</span>}
                  </div>
                </div>
              )}
              {!busy && lastAssistant && !lastAssistant.pending && lastAssistant.suggestions && lastAssistant.suggestions.length > 0 && (
                <div className="flex flex-wrap gap-2 pl-10">
                  {lastAssistant.suggestions.map((s) => (
                    <button key={s} onClick={() => send(s)} className="rounded-full border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-700 hover:border-brand-500">{s}</button>
                  ))}
                </div>
              )}
              <div ref={endRef} />
            </div>
          )}
        </div>
      </main>

      <footer className="border-t border-slate-200 bg-white px-4 pb-4 pt-3">
        <div className="mx-auto max-w-3xl">
          {speaking && (
            <div className="mb-2 flex items-center justify-center gap-2 text-xs text-slate-500">
              <span className="flex items-end gap-0.5">{[0, 1, 2, 3].map((i) => <span key={i} className="w-1 animate-pulse rounded bg-brand-500" style={{ height: `${8 + ((i * 5) % 9)}px`, animationDelay: `${i * 120}ms` }} />)}</span>
              Speaking…
              <button onClick={() => { interrupt(); if (handsFreeRef.current) speech.start(langRef.current); }} className="rounded-full bg-slate-100 px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-200">
                Interrupt (Esc)
              </button>
            </div>
          )}
          {notice && <div className="mb-2 text-xs text-amber-700">{notice}</div>}
          {previews.length > 0 && (
            <div className="mb-2 flex flex-wrap gap-2">
              {previews.map(({ f, url }, i) => (
                <div key={i} className="relative">
                  {url ? (
                    <img src={url} alt={f.name} className="h-14 w-14 rounded-xl object-cover" />
                  ) : (
                    <div className="flex h-14 items-center rounded-xl bg-slate-800 px-3 text-xs text-white">{f.name.slice(0, 14)}</div>
                  )}
                  <button onClick={() => setFiles((p) => p.filter((_, j) => j !== i))} aria-label="Remove" className="absolute -right-1 -top-1 rounded-full bg-slate-700 p-0.5 text-white"><X className="h-3 w-3" /></button>
                </div>
              ))}
            </div>
          )}
          {speech.error && <div className="mb-2 text-xs text-rose-600">{speech.error}</div>}
          <div className={`flex items-end gap-2 rounded-3xl border bg-white p-2 shadow-sm transition ${listening ? "border-brand-500 ring-2 ring-brand-500/20" : "border-slate-300"}`}>
            <input
              ref={fileInput}
              type="file"
              accept="image/*,video/*"
              multiple
              hidden
              onChange={(e) => {
                addFiles(e.target.files);
                e.target.value = "";
              }}
            />
            <button onClick={() => fileInput.current?.click()} aria-label="Attach photos or video" className="rounded-full p-2.5 text-slate-500 hover:bg-slate-100"><Paperclip className="h-5 w-5" /></button>
            {listening ? (
              <div className="flex min-h-[2.5rem] flex-1 items-center gap-3 px-1 text-sm text-slate-600">
                <span className="flex items-end gap-0.5">{[0, 1, 2, 3].map((i) => <span key={i} className="w-1 animate-pulse rounded bg-brand-500" style={{ height: `${10 + ((i * 7) % 12)}px`, animationDelay: `${i * 120}ms` }} />)}</span>
                <span className="truncate">{heard || "Listening… tap the mic when you're done"}</span>
              </div>
            ) : (
              <textarea
                value={input}
                onChange={(e) => {
                  interrupt();
                  setInput(e.target.value);
                }}
                onFocus={interrupt}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    send(input);
                  }
                }}
                rows={1}
                placeholder={handsFree ? "Voice conversation on" : "Message, or tap the mic and talk"}
                className="max-h-32 min-h-[2.5rem] flex-1 resize-none bg-transparent px-1 py-2 text-[15px] placeholder:text-slate-400 focus:outline-none"
              />
            )}
            {speech.supported && (
              <button onClick={() => setLang((l) => (l === "en-IN" ? "hi-IN" : "en-IN"))} aria-label="Switch speech language" className="rounded-full px-2 py-1 text-xs font-medium text-slate-500 hover:bg-slate-100">
                {lang === "en-IN" ? "EN" : "हि"}
              </button>
            )}
            {canSend ? (
              <button onClick={() => send(input)} disabled={busy} aria-label="Send" className="rounded-full bg-brand-500 p-2.5 text-white hover:bg-brand-600 disabled:opacity-50"><SendHorizonal className="h-5 w-5" /></button>
            ) : speech.supported ? (
              <button
                onClick={toggleMic}
                aria-label={speaking ? "Interrupt and talk" : handsFree || listening ? "Stop voice conversation" : "Start voice conversation"}
                className={`rounded-full p-2.5 text-white ${handsFree || listening ? "animate-pulse bg-rose-500" : "bg-brand-500 hover:bg-brand-600"}`}
              >
                {handsFree || listening ? <MicOff className="h-5 w-5" /> : <Mic className="h-5 w-5" />}
              </button>
            ) : null}
          </div>
          <div className="mt-2 text-center text-[11px] text-slate-400">
            {speech.supported ? "Tap the mic for a hands-free conversation; tap it again, press Esc, or start typing to interrupt. " : "Voice needs Chrome or Edge. "}
            Nothing is published, sent or booked without your yes.
          </div>
        </div>
      </footer>
    </div>
  );
}

const Dot = ({ d }: { d: string }) => <span className="h-2 w-2 animate-bounce rounded-full bg-slate-400" style={{ animationDelay: d }} />;

function IconBtn({ children, label, onClick, active }: { children: React.ReactNode; label: string; onClick: () => void; active?: boolean }) {
  return (
    <button onClick={onClick} aria-label={label} title={label} className={`rounded-lg p-2 hover:bg-slate-100 ${active ? "bg-violet-100 text-brand-600" : "text-slate-500"}`}>
      {children}
    </button>
  );
}
