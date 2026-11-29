import { useCallback, useEffect, useRef, useState } from "react";

// Minimal typings for the non-standard Web Speech API.
interface SpeechRecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((e: { resultIndex: number; results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }> }) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
}
type Ctor = new () => SpeechRecognitionLike;

const getCtor = (): Ctor | null => {
  const w = window as unknown as { SpeechRecognition?: Ctor; webkitSpeechRecognition?: Ctor };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
};

export const LANGS = [
  { code: "en-IN", label: "English" },
  { code: "hi-IN", label: "हिन्दी" },
];

interface Options {
  /** Keep listening across pauses (dictation) instead of stopping after one utterance (conversation). */
  continuous?: boolean;
  /** Called when recognition stops; `gotResult` is false when nothing was heard. */
  onEnded?: (gotResult: boolean) => void;
  /** Called with live partial text; used to detect the user talking over the assistant. */
  onInterim?: (text: string) => void;
}

export function useSpeechInput(onText: (finalText: string) => void, options: Options = {}) {
  const supported = typeof window !== "undefined" && getCtor() !== null;
  const [listening, setListening] = useState(false);
  const [interim, setInterim] = useState("");
  const [error, setError] = useState<string | null>(null);
  const rec = useRef<SpeechRecognitionLike | null>(null);
  const active = useRef(false);
  const got = useRef(false);
  const cb = useRef(onText);
  cb.current = onText;
  const opts = useRef(options);
  opts.current = options;

  const stop = useCallback(() => rec.current?.stop(), []);
  const abort = useCallback(() => {
    // Detach first so the old instance's late onend/onresult events are ignored.
    const r = rec.current;
    rec.current = null;
    active.current = false;
    setListening(false);
    setInterim("");
    r?.abort();
  }, []);

  const start = useCallback((lang: string) => {
    const C = getCtor();
    if (!C || active.current) return;
    setError(null);
    got.current = false;
    const r = new C();
    r.lang = lang;
    r.continuous = opts.current.continuous ?? true;
    r.interimResults = true;
    r.onresult = (e) => {
      if (rec.current !== r) return;
      let live = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const res = e.results[i];
        if (res.isFinal) {
          got.current = true;
          cb.current(res[0].transcript.trim());
        } else live += res[0].transcript;
      }
      setInterim(live);
      if (live) opts.current.onInterim?.(live);
    };
    r.onerror = (e) => {
      if (e.error !== "no-speech" && e.error !== "aborted") {
        setError(e.error === "not-allowed" ? "Microphone permission was denied." : `Speech recognition error: ${e.error}`);
      }
      setListening(false);
    };
    r.onend = () => {
      if (rec.current !== r) return;
      active.current = false;
      setListening(false);
      setInterim("");
      opts.current.onEnded?.(got.current);
    };
    rec.current = r;
    try {
      active.current = true;
      r.start();
      setListening(true);
    } catch {
      active.current = false;
      setListening(false);
    }
  }, []);

  useEffect(() => () => rec.current?.abort(), []);
  return { supported, listening, interim, error, start, stop, abort };
}

export const stopSpeaking = () => {
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
};

/** Speaks text and resolves when finished (or immediately if speech is unavailable). */
export function speak(text: string, lang = "en-IN"): Promise<void> {
  return new Promise((resolve) => {
    if (!("speechSynthesis" in window) || !text.trim()) return resolve();
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = lang;
    u.onend = () => resolve();
    u.onerror = () => resolve();
    window.speechSynthesis.speak(u);
  });
}
