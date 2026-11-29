import { CheckCircle2, Handshake, RefreshCw, UserCog, XCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api";
import { Badge, Button, Card, EmptyState, ErrorBox, inputCls, Notice, PageHeader, Spinner, StatusBadge, useAsync } from "../components/ui";
import { inr } from "../lib/format";
import type { Enquiry, Negotiation } from "../types";
import { useUser } from "../user";

export function PriceScale({ n }: { n: Negotiation }) {
  const marks = [
    { label: "Seller minimum", v: n.seller_minimum, cls: "bg-rose-500" },
    { label: "Buyer maximum", v: n.buyer_maximum, cls: "bg-sky-500" },
    { label: "Asking price", v: n.asking_price, cls: "bg-slate-700" },
    { label: "Proposed", v: n.proposed_price, cls: "bg-emerald-500" },
  ].filter((m): m is { label: string; v: number; cls: string } => m.v !== null);
  const max = Math.max(...marks.map((m) => m.v)) * 1.08;
  return (
    <div>
      <div className="relative mx-3 mb-10 mt-6 h-2 rounded-full bg-slate-200">
        {n.seller_minimum !== null && n.buyer_maximum !== null && n.buyer_maximum >= n.seller_minimum && (
          <div
            className="absolute h-2 rounded-full bg-emerald-200"
            style={{ left: `${(n.seller_minimum / max) * 100}%`, width: `${((n.buyer_maximum - n.seller_minimum) / max) * 100}%` }}
            title="Zone of possible agreement"
          />
        )}
        {marks.map((m, idx) => (
          <div key={m.label} className="absolute -top-1" style={{ left: `${(m.v / max) * 100}%` }}>
            <div className={`h-4 w-1 rounded ${m.cls}`} />
            <div className="absolute left-1/2 -translate-x-1/2 whitespace-nowrap text-center text-[10px] text-slate-500" style={{ top: idx % 2 ? 22 : 22 + (idx > 2 ? 12 : 0) }}>
              {m.label}
              <div className="font-semibold text-slate-800">{inr(m.v)}</div>
            </div>
          </div>
        ))}
      </div>
      {n.seller_minimum !== null && n.buyer_maximum !== null && n.buyer_maximum < n.seller_minimum && (
        <Notice tone="warn">The buyer's maximum is below the seller's minimum, so no agreement is possible within these limits.</Notice>
      )}
    </div>
  );
}

export default function NegotiationPage() {
  const [params, setParams] = useSearchParams();
  const { switchUser } = useUser();
  const negs = useAsync(() => api.get<Negotiation[]>("/negotiations"), []);
  const enqs = useAsync(() => api.get<Enquiry[]>("/enquiries"), []);
  const selected = params.get("neg") ? Number(params.get("neg")) : null;
  const setSelected = (id: number | null) => {
    const next = new URLSearchParams(params);
    if (id === null) next.delete("neg");
    else next.set("neg", String(id));
    setParams(next, { replace: true });
  };
  const [enquiryId, setEnquiryId] = useState<number | null>(params.get("enquiry") ? Number(params.get("enquiry")) : null);
  const [max, setMax] = useState("15000");
  const [days, setDays] = useState("10");
  const [offer, setOffer] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const current = negs.data?.find((n) => n.id === selected) ?? null;

  useEffect(() => {
    if (selected === null && negs.data && enquiryId) {
      const existing = negs.data.find((n) => n.enquiry_id === enquiryId);
      if (existing) setSelected(existing.id);
    }
  }, [negs.data, enquiryId, selected]);

  async function act<T extends Negotiation | undefined>(fn: () => Promise<T>) {
    setBusy(true);
    setError(null);
    try {
      const result = await fn();
      await negs.reload();
      if (result) setSelected(result.id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const start = (auto: boolean) =>
    act(() => api.post<Negotiation>("/negotiations", { enquiry_id: enquiryId, buyer_maximum: Number(max), period_days: Number(days) || 1, auto_run: auto }));

  if (negs.loading || enqs.loading) return <Spinner />;
  if (negs.error) return <ErrorBox message={negs.error} onRetry={negs.reload} />;

  const readyEnquiries = (enqs.data ?? []).filter((e) => e.role === "buyer" && e.status === "pending" && !negs.data?.some((n) => n.enquiry_id === e.id && ["open", "proposed_agreement"].includes(n.status)));
  const chosenEnquiry = readyEnquiries.find((e) => e.id === enquiryId);
  const lastOffer = current?.offers[current.offers.length - 1];
  const other = current ? (current.role === "buyer" ? current.seller : current.buyer) : null;

  return (
    <div>
      <PageHeader title="AI Negotiation" subtitle="A buyer agent and a seller agent negotiate within hard price limits enforced by the server. The result is only a proposal until both humans approve." />
      {error && <div className="mb-4"><ErrorBox message={error} /></div>}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6">
          <Card className="p-4">
            <h2 className="mb-3 text-sm font-semibold">Start a negotiation</h2>
            {readyEnquiries.length === 0 ? (
              <p className="text-sm text-slate-500">No pending enquiries as a buyer. Send an enquiry from a listing, or switch to a buyer such as Arjun Mehta.</p>
            ) : (
              <div className="space-y-3">
                <select className={inputCls} value={enquiryId ?? ""} onChange={(e) => { setEnquiryId(Number(e.target.value)); setSelected(null); }}>
                  <option value="">Choose an enquiry…</option>
                  {readyEnquiries.map((e) => <option key={e.id} value={e.id}>{e.listing_name}</option>)}
                </select>
                {chosenEnquiry && (
                  <>
                    <div className="grid grid-cols-2 gap-2">
                      <div>
                        <label className="text-xs text-slate-500">Your maximum (₹)</label>
                        <input className={inputCls} type="number" min={1} value={max} onChange={(e) => setMax(e.target.value)} />
                      </div>
                      <div>
                        <label className="text-xs text-slate-500">Days</label>
                        <input className={inputCls} type="number" min={1} value={days} onChange={(e) => setDays(e.target.value)} />
                      </div>
                    </div>
                    <Button className="w-full" busy={busy} onClick={() => start(true)}><Handshake className="h-4 w-4" /> Let the agents negotiate</Button>
                    <Button variant="secondary" className="w-full" busy={busy} onClick={() => start(false)}>Negotiate manually</Button>
                  </>
                )}
              </div>
            )}
          </Card>

          <Card className="p-4">
            <h2 className="mb-3 text-sm font-semibold">Your negotiations</h2>
            {(negs.data ?? []).length === 0 ? <p className="text-sm text-slate-500">None yet.</p> : (
              <ul className="space-y-2">
                {negs.data!.map((n) => (
                  <li key={n.id}>
                    <button onClick={() => setSelected(n.id)} className={`w-full rounded-xl border p-3 text-left text-sm ${selected === n.id ? "border-brand-500 bg-violet-50" : "border-slate-200 hover:bg-slate-50"}`}>
                      <div className="font-medium">{n.listing_name}</div>
                      <div className="mt-1 flex items-center justify-between">
                        <StatusBadge status={n.status} />
                        <span className="text-xs text-slate-500">{n.role}</span>
                      </div>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>

        <div className="lg:col-span-2">
          {!current ? (
            <EmptyState title="Select or start a negotiation" hint="The negotiation room shows every offer, counteroffer and the price limits of both sides." />
          ) : (
            <Card className="p-6">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-lg font-semibold">{current.listing_name}</h2>
                  <div className="text-sm text-slate-500">{current.buyer.name} (buyer) ↔ {current.seller.name} (seller) · {current.period_days} day(s)</div>
                </div>
                <div className="flex items-center gap-2">
                  <Badge>Round {current.round_count}/{current.max_rounds}</Badge>
                  <StatusBadge status={current.status} />
                </div>
              </div>

              {current.bounds_visible_for_demo && (
                <div className="mt-3"><Notice tone="demo">Demo mode: both sides' private limits are shown. In production each party sees only their own.</Notice></div>
              )}
              <PriceScale n={current} />

              <div className="mt-2 space-y-3">
                {current.offers.map((o) => (
                  <div key={o.id} className={`flex ${o.by === "seller" ? "justify-end" : ""}`}>
                    <div className={`max-w-[80%] rounded-2xl px-4 py-3 text-sm ${o.by === "seller" ? "bg-violet-100 text-violet-950" : "bg-sky-100 text-sky-950"}`}>
                      <div className="mb-1 flex items-center gap-2 text-xs font-medium uppercase tracking-wide opacity-70">
                        {o.by === "seller" ? "Seller agent" : "Buyer agent"} · {o.status}
                      </div>
                      <div className="text-xl font-semibold">{inr(o.amount)}</div>
                      <div className="mt-1 opacity-80">{o.message}</div>
                    </div>
                  </div>
                ))}
                {current.offers.length === 0 && <p className="text-sm text-slate-500">No offers yet. Make the first offer or let the agents negotiate.</p>}
              </div>

              {current.status === "open" && current.role === "buyer" && (
                <div className="mt-6 flex flex-wrap items-end gap-3 border-t pt-4">
                  <div>
                    <label className="text-xs text-slate-500">Your offer (₹, max {inr(current.buyer_maximum)})</label>
                    <input className={`${inputCls} w-44`} type="number" min={1} value={offer} onChange={(e) => setOffer(e.target.value)} />
                  </div>
                  <Button busy={busy} disabled={!offer} onClick={() => act(() => api.post<Negotiation>(`/negotiations/${current.id}/offer`, { amount: Number(offer) }))}>Send offer</Button>
                  {lastOffer?.by === "seller" && lastOffer.status === "countered" && (
                    <Button variant="secondary" busy={busy} onClick={() => act(() => api.post<Negotiation>(`/negotiations/${current.id}/accept-counter`))}>Accept {inr(lastOffer.amount)}</Button>
                  )}
                  <Button variant="secondary" busy={busy} onClick={() => act(() => api.post<Negotiation>(`/negotiations/${current.id}/auto-run`))}><RefreshCw className="h-4 w-4" /> Auto-negotiate</Button>
                </div>
              )}

              {current.status === "proposed_agreement" && (
                <div className="mt-6 rounded-xl border border-violet-200 bg-violet-50 p-4">
                  <div className="text-sm font-medium text-violet-900">Proposed agreement</div>
                  <div className="text-3xl font-semibold text-violet-950">{inr(current.proposed_price)}</div>
                  <p className="mt-1 text-xs text-violet-800">{current.notice}</p>
                  <div className="mt-3 flex flex-wrap items-center gap-3 text-sm">
                    <span>Buyer: {current.approvals.buyer ? "✓ approved" : "waiting"}</span>
                    <span>Seller: {current.approvals.seller ? "✓ approved" : "waiting"}</span>
                  </div>
                  <div className="mt-3 flex flex-wrap gap-3">
                    {!current.approvals[current.role] ? (
                      <Button busy={busy} onClick={() => act(() => api.post<Negotiation>(`/negotiations/${current.id}/approve`))}><CheckCircle2 className="h-4 w-4" /> Approve as {current.role}</Button>
                    ) : (
                      other && <Button variant="secondary" onClick={() => switchUser(other.id)}><UserCog className="h-4 w-4" /> Continue as {other.name} to approve</Button>
                    )}
                    <Button variant="danger" busy={busy} onClick={() => act(() => api.post<Negotiation>(`/negotiations/${current.id}/reject`))}><XCircle className="h-4 w-4" /> Reject</Button>
                  </div>
                </div>
              )}

              {current.status === "confirmed" && <div className="mt-6"><Notice tone="info">{current.notice} Agreed price: <b>{inr(current.proposed_price)}</b>.</Notice></div>}
              {current.status === "no_deal" && <div className="mt-6"><Notice tone="warn">No agreement within the price limits after {current.max_rounds} rounds.</Notice></div>}
              {current.status === "rejected" && <div className="mt-6"><Notice tone="warn">This proposal was rejected.</Notice></div>}
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
