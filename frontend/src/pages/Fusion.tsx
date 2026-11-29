import { AlertTriangle, Layers, Send } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api";
import ListingCard from "../components/ListingCard";
import { Badge, Button, Card, EmptyState, ErrorBox, inputCls, Notice, PageHeader, StatusBadge, useAsync } from "../components/ui";
import VoiceInput from "../components/VoiceInput";
import { inr } from "../lib/format";
import { speak } from "../lib/speech";
import type { Bundle } from "../types";

const AVAIL_LABEL: Record<string, string> = {
  compatible: "Time windows overlap",
  limited_overlap: "Limited time overlap",
  no_common_window: "No common time window",
  unknown: "Timing unconfirmed",
};

export default function Fusion() {
  const [params] = useSearchParams();
  const [text, setText] = useState(params.get("q") ?? "");
  const [budget, setBudget] = useState("");
  const [days, setDays] = useState("10");
  const [bundle, setBundle] = useState<Bundle | null>(null);
  const [busy, setBusy] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const past = useAsync(() => api.get<Bundle[]>("/fusion/bundles"), []);

  async function generate() {
    setBusy(true);
    setError(null);
    try {
      const b = await api.post<Bundle>("/fusion/generate", {
        text,
        budget: budget ? Number(budget) : undefined,
        period_days: Number(days) || 10,
      });
      setBundle(b);
      speak(`I assembled a bundle of ${b.items.length} resources for ${Math.round(b.estimated_total)} rupees.`);
      past.reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    if (params.get("q")) generate();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function enquire() {
    if (!bundle) return;
    setSending(true);
    setError(null);
    try {
      setBundle(await api.post<Bundle>(`/fusion/bundles/${bundle.id}/enquire`));
      past.reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSending(false);
    }
  }

  const over = bundle?.budget ? bundle.estimated_total > bundle.budget : false;
  const pct = bundle?.budget ? Math.min(100, (bundle.estimated_total / bundle.budget) * 100) : 0;
  const sent = bundle && !["proposed", "partial"].includes(bundle.status);

  return (
    <div>
      <PageHeader title="Resource Fusion" subtitle="Describe a business. AI breaks it into the resources it needs and assembles a bundle from real listings. Missing resources are reported as gaps, never invented." />
      <Card className="p-5">
        <VoiceInput value={text} onChange={setText} rows={2} placeholder="I want to establish a cloud kitchen in Bengaluru with a budget of ₹40,000" />
        <div className="mt-3 flex flex-wrap items-end gap-3">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">Budget override (₹)</label>
            <input className={`${inputCls} w-40`} type="number" min={0} value={budget} onChange={(e) => setBudget(e.target.value)} placeholder="from your words" />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">Rental period (days)</label>
            <input className={`${inputCls} w-32`} type="number" min={1} max={365} value={days} onChange={(e) => setDays(e.target.value)} />
          </div>
          <Button onClick={generate} busy={busy} disabled={!text.trim()}>
            <Layers className="h-4 w-4" /> Assemble bundle
          </Button>
        </div>
      </Card>

      {error && <div className="mt-4"><ErrorBox message={error} /></div>}

      {bundle ? (
        <div className="mt-6 space-y-6">
          <Card className="p-6">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="flex items-center gap-2">
                  <h2 className="text-xl font-semibold">{bundle.title}</h2>
                  <StatusBadge status={bundle.status} />
                </div>
                <p className="mt-1 text-sm text-slate-500">{bundle.items.length} resources for {bundle.period_days} days. This is a proposal, not a booking.</p>
              </div>
              <div className="text-right">
                <div className="text-xs uppercase tracking-wide text-slate-400">Feasibility</div>
                <div className={`text-3xl font-semibold ${bundle.feasibility_score >= 75 ? "text-emerald-600" : bundle.feasibility_score >= 50 ? "text-amber-600" : "text-rose-600"}`}>
                  {Math.round(bundle.feasibility_score)}
                  <span className="text-base text-slate-400">/100</span>
                </div>
              </div>
            </div>

            <div className="mt-5">
              <div className="mb-1 flex justify-between text-sm">
                <span>Estimated total <b>{inr(bundle.estimated_total)}</b></span>
                {bundle.budget && <span>Budget <b>{inr(bundle.budget)}</b></span>}
              </div>
              {bundle.budget ? (
                <div className="h-3 overflow-hidden rounded-full bg-slate-100">
                  <div className={`h-full ${over ? "bg-rose-500" : "bg-emerald-500"}`} style={{ width: `${pct}%` }} />
                </div>
              ) : (
                <div className="text-xs text-slate-500">No budget stated.</div>
              )}
              {bundle.details.budget_difference !== null && (
                <div className={`mt-1 text-sm ${over ? "text-rose-600" : "text-emerald-700"}`}>
                  {over ? `${inr(-bundle.details.budget_difference)} over budget` : `${inr(bundle.details.budget_difference)} under budget`}
                </div>
              )}
            </div>

            <ul className="mt-4 space-y-1 text-sm text-slate-600">
              {bundle.details.notes.map((n) => <li key={n}>• {n}</li>)}
            </ul>

            {bundle.details.gaps.length > 0 && (
              <div className="mt-4 flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                <div><b>Gaps:</b> no available listing for {bundle.details.gaps.join(", ")}. Consider posting this as a request or adjusting your requirement.</div>
              </div>
            )}

            <div className="mt-5 flex flex-wrap gap-3">
              {!sent ? (
                <Button onClick={enquire} busy={sending} disabled={bundle.items.length === 0}>
                  <Send className="h-4 w-4" /> Send enquiry to all providers
                </Button>
              ) : (
                <Notice tone="info">Enquiries sent. Status updates as each provider responds; the bundle is only confirmed when all of them accept.</Notice>
              )}
            </div>
          </Card>

          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {bundle.items.map((i) => (
              <ListingCard
                key={i.id}
                listing={i.listing}
                reasons={i.match?.reasons}
                footer={
                  <div className="space-y-2 border-t pt-3 text-xs">
                    <div className="flex items-center justify-between">
                      <Badge className="bg-violet-100 text-violet-800">{i.requirement_label}</Badge>
                      <b className="text-sm">{inr(i.estimated_price)}</b>
                    </div>
                    <div className={i.availability_status === "compatible" ? "text-emerald-700" : "text-amber-700"}>{AVAIL_LABEL[i.availability_status] ?? i.availability_status}</div>
                    {i.enquiry_status && (
                      <div className="flex items-center justify-between">
                        <StatusBadge status={i.enquiry_status} />
                        <Link className="text-brand-600 hover:underline" to={`/negotiation?enquiry=${i.enquiry_id}`}>Negotiate</Link>
                      </div>
                    )}
                  </div>
                }
              />
            ))}
          </div>
        </div>
      ) : (
        !busy && <div className="mt-6"><EmptyState title="No bundle yet" hint="Try: “I want to start a cloud kitchen in Bengaluru with a budget of ₹40,000”." /></div>
      )}

      {past.data && past.data.length > 0 && (
        <div className="mt-10">
          <h3 className="mb-2 text-sm font-semibold text-slate-600">Your earlier bundles</h3>
          <div className="flex flex-wrap gap-2">
            {past.data.map((b) => (
              <button key={b.id} onClick={() => setBundle(b)} className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-left text-xs hover:border-brand-500">
                <div className="font-medium">{b.title} · {inr(b.estimated_total)}</div>
                <StatusBadge status={b.status} />
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
