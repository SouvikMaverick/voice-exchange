import { Layers, Search, Volume2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import ListingCard from "../components/ListingCard";
import { Badge, Button, Card, EmptyState, ErrorBox, PageHeader } from "../components/ui";
import VoiceInput from "../components/VoiceInput";
import { inr } from "../lib/format";
import { speak } from "../lib/speech";
import type { Requirement, SearchResult } from "../types";

interface SearchResponse {
  requirement: Requirement;
  results: SearchResult[];
  period_days: number;
}

const EXAMPLES = ["I need a commercial kitchen in Koramangala under ₹20,000", "I want to start a cloud kitchen in Bengaluru with a budget of ₹40,000", "मुझे गोदाम चाहिए व्हाइटफील्ड में"];

export default function Discover() {
  const [text, setText] = useState("");
  const [res, setRes] = useState<SearchResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function search(q = text) {
    if (!q.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const r = await api.post<SearchResponse>("/search", { text: q });
      setRes(r);
      speak(
        r.results.length
          ? `I found ${r.results.length} matching resources. The best match is ${r.results[0].listing.name}.`
          : "I could not find a matching resource.",
      );
    } catch (e) {
      setError((e as Error).message);
      setRes(null);
    } finally {
      setBusy(false);
    }
  }

  const req = res?.requirement;
  const fusionLink = `/fusion?q=${encodeURIComponent(text)}`;

  return (
    <div>
      <PageHeader title="Discover" subtitle="Don't search. Speak or type what you need and AI will find real, available listings." />
      <Card className="p-5">
        <VoiceInput value={text} onChange={setText} rows={2} placeholder="e.g. I want to start a cloud kitchen in Bengaluru with a budget of ₹40,000" />
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <Button onClick={() => search()} busy={busy} disabled={!text.trim()}>
            <Search className="h-4 w-4" /> Find resources
          </Button>
          {EXAMPLES.map((e) => (
            <button key={e} className="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-600 hover:bg-slate-200" onClick={() => { setText(e); search(e); }}>
              {e}
            </button>
          ))}
        </div>
      </Card>

      {error && <div className="mt-4"><ErrorBox message={error} /></div>}

      {req && res && (
        <div className="mt-6">
          <Card className="mb-4 flex flex-wrap items-center gap-3 p-4 text-sm">
            <span className="font-medium">AI understood:</span>
            {req.category_labels.map((c) => <Badge key={c} className="bg-violet-100 text-violet-800">{c}</Badge>)}
            {req.location && <Badge>Area: {req.location}</Badge>}
            {req.budget && <Badge>Budget: {inr(req.budget)}</Badge>}
            <Badge className="bg-slate-100 text-slate-500">via {req.source}</Badge>
            <button className="ml-auto text-slate-400 hover:text-slate-700" aria-label="Read results aloud" onClick={() => res.results[0] && speak(`Best match is ${res.results[0].listing.name}, ${res.results[0].reasons.join(". ")}`)}>
              <Volume2 className="h-4 w-4" />
            </button>
            {req.categories.length > 1 && (
              <Link to={fusionLink} className="flex items-center gap-1 rounded-xl bg-brand-500 px-3 py-1.5 text-white hover:bg-brand-600">
                <Layers className="h-4 w-4" /> Assemble a bundle
              </Link>
            )}
          </Card>

          {res.results.length === 0 ? (
            <EmptyState title="No matching listings yet" hint="Try a different area or category, or list your own resource." />
          ) : (
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {res.results.map((r) => (
                <ListingCard key={r.listing.id} listing={r.listing} reasons={r.reasons} score={r.score} footer={r.estimated_cost !== null ? <span className="text-xs text-slate-500">≈ {inr(r.estimated_cost)} for {res.period_days} days</span> : undefined} />
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
