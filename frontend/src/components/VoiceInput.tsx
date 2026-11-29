import { Mic, MicOff } from "lucide-react";
import { useState } from "react";
import { LANGS, useSpeechInput } from "../lib/speech";
import { inputCls } from "./ui";

interface Props {
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
  rows?: number;
}

/** Textarea with a push-to-talk microphone. Falls back to typing where Web Speech is unsupported. */
export default function VoiceInput({ value, onChange, placeholder, rows = 4 }: Props) {
  const [lang, setLang] = useState("en-IN");
  const speech = useSpeechInput((text) => onChange(value ? `${value} ${text}` : text));

  return (
    <div>
      <div className="relative">
        <textarea
          className={`${inputCls} pr-14`}
          rows={rows}
          value={value + (speech.interim ? ` ${speech.interim}` : "")}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
          readOnly={speech.listening}
        />
        {speech.supported && (
          <button
            type="button"
            onClick={() => (speech.listening ? speech.stop() : speech.start(lang))}
            aria-label={speech.listening ? "Stop recording" : "Start recording"}
            className={`absolute right-3 top-3 flex h-10 w-10 items-center justify-center rounded-full text-white transition ${
              speech.listening ? "animate-pulse bg-rose-500" : "bg-brand-500 hover:bg-brand-600"
            }`}
          >
            {speech.listening ? <MicOff className="h-5 w-5" /> : <Mic className="h-5 w-5" />}
          </button>
        )}
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-slate-500">
        {speech.supported ? (
          <>
            <span>Speak in</span>
            {LANGS.map((l) => (
              <button
                key={l.code}
                type="button"
                onClick={() => setLang(l.code)}
                className={`rounded-full px-2.5 py-1 ${lang === l.code ? "bg-brand-500 text-white" : "bg-slate-100 text-slate-700 hover:bg-slate-200"}`}
              >
                {l.label}
              </button>
            ))}
            {speech.listening && <span className="text-rose-600">Listening… tap the mic to stop</span>}
          </>
        ) : (
          <span>Voice input is not supported in this browser (use Chrome or Edge). You can type instead.</span>
        )}
        {speech.error && <span className="text-rose-600">{speech.error}</span>}
      </div>
    </div>
  );
}
