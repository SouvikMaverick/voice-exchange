import { Clock, MapPin, Send, ShieldCheck, User as UserIcon } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import MediaGallery from "../components/MediaGallery";
import { Badge, Button, Card, ErrorBox, inputCls, Notice, Spinner, useAsync } from "../components/ui";
import { DAYS, priceText } from "../lib/format";
import type { Enquiry, Listing } from "../types";
import { useUser } from "../user";

export default function ListingDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { user } = useUser();
  const { data: l, error, loading, reload } = useAsync(() => api.get<Listing>(`/listings/${id}`), [id]);
  const [text, setText] = useState("");
  const [sent, setSent] = useState<Enquiry | null>(null);
  const [sendError, setSendError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (loading) return <Spinner />;
  if (error || !l) return <ErrorBox message={error ?? "Listing not found"} onRetry={reload} />;

  const days = l.availability.days;

  async function enquire() {
    setBusy(true);
    setSendError(null);
    try {
      setSent(await api.post<Enquiry>("/enquiries", { listing_id: l!.id, requirement: text }));
    } catch (e) {
      setSendError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <div className="space-y-6 lg:col-span-2">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge>{l.category_label}</Badge>
            {!l.published && <Badge className="bg-amber-100 text-amber-800">Draft (only you can see this)</Badge>}
          </div>
          <h1 className="mt-2 text-2xl font-semibold">{l.name}</h1>
          <div className="mt-1 flex flex-wrap gap-4 text-sm text-slate-500">
            <span className="flex items-center gap-1"><MapPin className="h-4 w-4" />{l.location ?? l.city}, {l.city}</span>
            <span className="flex items-center gap-1"><Clock className="h-4 w-4" />{l.availability_text}</span>
          </div>
        </div>

        <MediaGallery media={l.media} />

        {l.visual_summary && (
          <Notice tone="info">
            <div className="font-medium">Visual summary (AI-generated, confirmed by provider)</div>
            {l.visual_summary}
          </Notice>
        )}

        <Card className="p-5">
          <h2 className="mb-2 font-semibold">About this resource</h2>
          <p className="whitespace-pre-line text-sm text-slate-700">{l.description || "No description provided."}</p>
          <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
            <Info label="Capacity" value={l.capacity} />
            <Info label="Access conditions" value={l.access_conditions} />
            <Info label="Equipment" value={l.equipment.join(", ")} />
            <Info label="Facilities" value={l.facilities.join(", ")} />
          </dl>
        </Card>

        <Card className="p-5">
          <h2 className="mb-3 font-semibold">Weekly availability</h2>
          <div className="flex flex-wrap gap-2">
            {DAYS.map((d, i) => {
              const on = !days || days.includes(i);
              return (
                <div key={d} className={`w-20 rounded-xl border p-2 text-center text-xs ${on ? "border-emerald-200 bg-emerald-50 text-emerald-800" : "border-slate-200 bg-slate-50 text-slate-400"}`}>
                  <div className="font-medium">{d}</div>
                  <div>{on && l.availability.start ? `${l.availability.start}–${l.availability.end ?? "?"}` : "Closed"}</div>
                </div>
              );
            })}
          </div>
        </Card>
      </div>

      <div className="space-y-4">
        <Card className="p-5">
          <div className="text-2xl font-semibold">{priceText(l.price_amount, l.price_unit)}</div>
          {l.is_owner && l.min_price ? <div className="mt-1 text-xs text-slate-500">Your private minimum: ₹{l.min_price.toLocaleString("en-IN")}</div> : null}
          <div className="mt-4 flex items-center gap-3 border-t pt-4 text-sm">
            <span className="flex h-9 w-9 items-center justify-center rounded-full bg-violet-100 text-violet-700"><UserIcon className="h-4 w-4" /></span>
            <div>
              <div className="font-medium">{l.owner.name}</div>
              <div className="text-xs text-slate-500">Provider · {l.owner.location}</div>
            </div>
          </div>

          {l.is_owner ? (
            <div className="mt-4 space-y-2">
              <Link to={`/create?listing=${l.id}`} className="block rounded-xl border border-slate-300 py-2 text-center text-sm font-medium hover:bg-slate-50">
                Edit listing
              </Link>
              {l.published && (
                <Button variant="secondary" className="w-full" onClick={async () => { await api.post(`/listings/${l.id}/unpublish`); reload(); }}>
                  Unpublish
                </Button>
              )}
            </div>
          ) : !l.published ? null : sent ? (
            <div className="mt-4 space-y-3">
              <Notice tone="info">Enquiry sent. The provider will review it; nothing is booked yet.</Notice>
              <Button className="w-full" onClick={() => navigate("/negotiation")}>Negotiate price with AI</Button>
            </div>
          ) : (
            <div className="mt-4 space-y-3">
              <textarea className={inputCls} rows={3} placeholder="What do you need this for? (optional)" value={text} onChange={(e) => setText(e.target.value)} />
              {sendError && <ErrorBox message={sendError} />}
              <Button className="w-full" onClick={enquire} busy={busy} disabled={!user}>
                <Send className="h-4 w-4" /> Send enquiry
              </Button>
            </div>
          )}
        </Card>
        <Card className="flex gap-3 p-4 text-xs text-slate-500">
          <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-600" />
          Enquiries are non-binding. A booking only exists after both you and the provider approve it.
        </Card>
      </div>
    </div>
  );
}

function Info({ label, value }: { label: string; value: string | null }) {
  return (
    <div>
      <dt className="text-xs uppercase tracking-wide text-slate-400">{label}</dt>
      <dd className="text-slate-800">{value || "Not specified"}</dd>
    </div>
  );
}
