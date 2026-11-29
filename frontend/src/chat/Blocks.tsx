import { AlertTriangle, UserCog, X } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import MediaGallery from "../components/MediaGallery";
import { Cover } from "../components/ListingCard";
import { Badge, Button, StatusBadge } from "../components/ui";
import { inr, priceText } from "../lib/format";
import { PriceScale } from "../pages/Negotiation";
import type { Bundle, Enquiry, Listing, Negotiation } from "../types";
import { useUser } from "../user";
import type { ChatBlock, DemandData, DraftInsight, InventoryItem } from "./types";

const box = "rounded-2xl border border-slate-200 bg-white p-4 shadow-sm";

function ListingModal({ listing, onClose }: { listing: Listing; onClose: () => void }) {
  return (
    <div className="fixed inset-0 z-40 flex items-end justify-center bg-black/50 p-0 sm:items-center sm:p-6" onClick={onClose}>
      <div className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-t-3xl bg-white p-5 sm:rounded-3xl" onClick={(e) => e.stopPropagation()}>
        <div className="mb-3 flex items-start justify-between gap-3">
          <div>
            <h3 className="text-lg font-semibold">{listing.name}</h3>
            <div className="text-sm text-slate-500">
              {listing.category_label} · {listing.location} · {listing.availability_text}
            </div>
          </div>
          <button onClick={onClose} aria-label="Close" className="rounded-full p-1 hover:bg-slate-100">
            <X className="h-5 w-5" />
          </button>
        </div>
        <MediaGallery media={listing.media} />
        <div className="mt-4 text-xl font-semibold">{priceText(listing.price_amount, listing.price_unit)}</div>
        {listing.description && <p className="mt-2 text-sm text-slate-700">{listing.description}</p>}
        <dl className="mt-3 grid gap-2 text-sm sm:grid-cols-2">
          {listing.capacity && <Row k="Capacity" v={listing.capacity} />}
          {listing.equipment.length > 0 && <Row k="Equipment" v={listing.equipment.join(", ")} />}
          {listing.facilities.length > 0 && <Row k="Facilities" v={listing.facilities.join(", ")} />}
          <Row k="Provider" v={listing.owner.name} />
        </dl>
        {listing.visual_summary && <p className="mt-3 rounded-xl bg-sky-50 p-3 text-xs text-sky-900">Visual summary: {listing.visual_summary}</p>}
        <Link to={`/listing/${listing.id}`} className="mt-4 inline-block text-sm text-brand-600 hover:underline">
          Open full page
        </Link>
      </div>
    </div>
  );
}

const Row = ({ k, v }: { k: string; v: string }) => (
  <div>
    <dt className="text-[11px] uppercase tracking-wide text-slate-400">{k}</dt>
    <dd className="text-slate-800">{v}</dd>
  </div>
);

function ListingsBlock({ items }: { items: Extract<ChatBlock, { type: "listings" }>["items"] }) {
  const [open, setOpen] = useState<Listing | null>(null);
  return (
    <>
      <div className="-mx-1 flex snap-x gap-3 overflow-x-auto px-1 pb-2">
        {items.map(({ listing, reasons, estimated_cost }, i) => (
          <div key={listing.id} className="w-64 shrink-0 snap-start overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
            <button className="block w-full" onClick={() => setOpen(listing)} aria-label={`Open ${listing.name}`}>
              <Cover listing={listing} className="h-32" />
            </button>
            <div className="p-3">
              <div className="flex items-start justify-between gap-2">
                <div className="line-clamp-2 text-sm font-medium">{listing.name}</div>
                <Badge className="shrink-0 bg-violet-100 text-violet-800">#{i + 1}</Badge>
              </div>
              <div className="mt-0.5 text-xs text-slate-500">
                {listing.location} · {listing.availability_text}
              </div>
              <div className="mt-1 font-semibold">{priceText(listing.price_amount, listing.price_unit)}</div>
              {estimated_cost !== null && <div className="text-xs text-slate-500">≈ {inr(estimated_cost)} for the period</div>}
              {reasons.slice(0, 2).map((r) => (
                <div key={r} className="mt-1 flex gap-1 text-xs text-slate-600">
                  <span className="text-emerald-600">✓</span>
                  {r}
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
      {open && <ListingModal listing={open} onClose={() => setOpen(null)} />}
    </>
  );
}

function DraftBlock({ listing, missing, ready, insights }: { listing: Listing; missing: string[]; ready: boolean; insights: DraftInsight[] }) {
  const real = insights.filter((i) => !i.simulated && i.description);
  return (
    <div className={box}>
      <div className="mb-2 flex items-center justify-between">
        <div className="text-xs font-medium uppercase tracking-wide text-slate-400">Listing draft (not published)</div>
        {ready ? <Badge className="bg-emerald-100 text-emerald-800">Ready</Badge> : <Badge className="bg-amber-100 text-amber-800">Needs: {missing.join(", ").replace("price_amount", "price")}</Badge>}
      </div>
      {listing.media.length > 0 && <div className="mb-3 max-w-sm"><MediaGallery media={listing.media} /></div>}
      <div className="text-base font-semibold">{listing.name === "Untitled resource" ? "Untitled listing" : listing.name}</div>
      <dl className="mt-2 grid gap-2 text-sm sm:grid-cols-2">
        <Row k="Category" v={listing.category === "other" ? "—" : listing.category_label} />
        <Row k="Area" v={listing.location ?? "—"} />
        <Row k="Price" v={priceText(listing.price_amount, listing.price_unit)} />
        <Row k="Available" v={listing.availability_text} />
        {listing.capacity && <Row k="Capacity" v={listing.capacity} />}
        {listing.equipment.length > 0 && <Row k="Equipment" v={listing.equipment.join(", ")} />}
      </dl>
      {real.length > 0 && (
        <div className="mt-3 rounded-xl bg-sky-50 p-3 text-xs text-sky-900">
          <div className="font-medium">What AI saw (please verify)</div>
          {real.slice(-2).map((i, idx) => (
            <div key={idx}>
              {i.description}
              {i.detected_objects && i.detected_objects.length > 0 && <div className="opacity-70">Detected: {i.detected_objects.slice(0, 8).join(", ")}</div>}
            </div>
          ))}
        </div>
      )}
      {insights.some((i) => i.simulated) && real.length === 0 && (
        <div className="mt-3 flex gap-2 rounded-xl bg-amber-50 p-3 text-xs text-amber-900">
          <AlertTriangle className="h-4 w-4 shrink-0" /> Media was saved but not analysed (AI unavailable).
        </div>
      )}
    </div>
  );
}

function BundleBlock({ bundle }: { bundle: Bundle }) {
  const over = bundle.budget ? bundle.estimated_total > bundle.budget : false;
  const pct = bundle.budget ? Math.min(100, (bundle.estimated_total / bundle.budget) * 100) : 0;
  const [open, setOpen] = useState<Listing | null>(null);
  return (
    <div className={box}>
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="font-semibold">{bundle.title}</div>
          <div className="text-xs text-slate-500">Proposal for {bundle.period_days} days · not a booking</div>
        </div>
        <div className="text-right">
          <div className={`text-2xl font-semibold ${bundle.feasibility_score >= 75 ? "text-emerald-600" : "text-amber-600"}`}>{Math.round(bundle.feasibility_score)}</div>
          <div className="text-[10px] uppercase text-slate-400">feasibility</div>
        </div>
      </div>
      <div className="mt-3 flex justify-between text-sm">
        <span>Total <b>{inr(bundle.estimated_total)}</b></span>
        {bundle.budget && <span>Budget <b>{inr(bundle.budget)}</b></span>}
      </div>
      {bundle.budget && (
        <div className="mt-1 h-2 overflow-hidden rounded-full bg-slate-100">
          <div className={`h-full ${over ? "bg-rose-500" : "bg-emerald-500"}`} style={{ width: `${pct}%` }} />
        </div>
      )}
      <ul className="mt-3 divide-y divide-slate-100">
        {bundle.items.map((i) => (
          <li key={i.id} className="flex items-center gap-3 py-2">
            <button onClick={() => setOpen(i.listing)} className="h-12 w-16 shrink-0 overflow-hidden rounded-lg bg-slate-100" aria-label={`Open ${i.listing.name}`}>
              <Cover listing={i.listing} className="h-12 w-16" />
            </button>
            <div className="min-w-0 flex-1">
              <div className="truncate text-sm font-medium">{i.listing.name}</div>
              <div className="text-xs text-slate-500">{i.requirement_label} · {i.listing.location} · {i.listing.owner.name}</div>
            </div>
            <div className="text-right text-sm">
              <div className="font-semibold">{inr(i.estimated_price)}</div>
              {i.enquiry_status && <StatusBadge status={i.enquiry_status} />}
            </div>
          </li>
        ))}
      </ul>
      {bundle.details.gaps.length > 0 && (
        <div className="mt-2 flex gap-2 rounded-xl bg-amber-50 p-3 text-xs text-amber-900">
          <AlertTriangle className="h-4 w-4 shrink-0" /> No listing found for: {bundle.details.gaps.join(", ")}.
        </div>
      )}
      <ul className="mt-2 space-y-0.5 text-xs text-slate-500">
        {bundle.details.notes.slice(0, 3).map((n) => <li key={n}>• {n}</li>)}
      </ul>
      {open && <ListingModal listing={open} onClose={() => setOpen(null)} />}
    </div>
  );
}

function NegotiationBlock({ n }: { n: Negotiation }) {
  return (
    <div className={box}>
      <div className="flex items-center justify-between gap-2">
        <div className="font-semibold">{n.listing_name}</div>
        <div className="flex gap-2">
          <Badge>Round {n.round_count}/{n.max_rounds}</Badge>
          <StatusBadge status={n.status} />
        </div>
      </div>
      <PriceScale n={n} />
      <ul className="mt-1 space-y-1.5">
        {n.offers.map((o) => (
          <li key={o.id} className={`flex ${o.by === "seller" ? "justify-end" : ""}`}>
            <div className={`max-w-[85%] rounded-xl px-3 py-2 text-xs ${o.by === "seller" ? "bg-violet-100 text-violet-950" : "bg-sky-100 text-sky-950"}`}>
              <b className="text-sm">{inr(o.amount)}</b> <span className="opacity-60">{o.by} agent · {o.status}</span>
              <div className="opacity-80">{o.message}</div>
            </div>
          </li>
        ))}
      </ul>
      {n.status !== "confirmed" && <div className="mt-3 text-xs text-slate-500">{n.notice}</div>}
      {n.status === "proposed_agreement" && (
        <div className="mt-2 text-xs">Buyer {n.approvals.buyer ? "✓ approved" : "waiting"} · Seller {n.approvals.seller ? "✓ approved" : "waiting"}</div>
      )}
    </div>
  );
}

function InventoryBlock({ items, hours, revenue }: { items: InventoryItem[]; hours: number; revenue: number }) {
  return (
    <div className={box}>
      <div className="mb-2 flex gap-6 text-sm">
        <div><div className="text-2xl font-semibold text-emerald-600">{hours}</div><div className="text-xs text-slate-500">idle hours / week</div></div>
        <div><div className="text-2xl font-semibold">{inr(revenue)}</div><div className="text-xs text-slate-500">potential / month (estimate)</div></div>
      </div>
      <ul className="divide-y divide-slate-100 text-sm">
        {items.slice(0, 3).map((i) => (
          <li key={i.resource_id} className="flex justify-between gap-3 py-2">
            <span>{i.name} <span className="text-xs text-slate-400">· {i.location}</span></span>
            <span className="text-emerald-700">{i.idle_hours_per_week} h/wk</span>
          </li>
        ))}
      </ul>
      <div className="mt-2 text-[11px] text-slate-400">Synthetic schedules and assumed occupancy; not a forecast.</div>
    </div>
  );
}

function DemandBlock({ d }: { d: DemandData }) {
  return (
    <div className={box}>
      <div className="mb-1 text-sm font-semibold">{d.selected_label}: demand and trend forecast</div>
      <div className="h-40">
        <ResponsiveContainer>
          <LineChart data={d.series.slice(-45)}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
            <XAxis dataKey="date" tick={{ fontSize: 9 }} tickFormatter={(x: string) => x.slice(5)} minTickGap={30} />
            <YAxis tick={{ fontSize: 9 }} width={28} />
            <Tooltip />
            <Line dataKey="moving_avg" name="7-day avg" stroke="#7c5cf0" strokeWidth={2} dot={false} />
            <Line dataKey="forecast" name="Forecast" stroke="#f59e0b" strokeWidth={2} strokeDasharray="4 3" dot={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <ul className="mt-2 space-y-1 text-xs">
        {d.opportunities.slice(0, 3).map((o) => (
          <li key={o.label + o.location} className="flex justify-between">
            <span>{o.label} · {o.location}</span>
            <span className="text-amber-700">{o.demand_30d} requests vs {o.live_listings} listings</span>
          </li>
        ))}
      </ul>
      <div className="mt-2 text-[11px] text-violet-700">{d.disclaimer}</div>
    </div>
  );
}

function EnquiriesBlock({ items }: { items: Enquiry[] }) {
  return (
    <div className={box}>
      <ul className="divide-y divide-slate-100 text-sm">
        {items.map((e) => (
          <li key={e.id} className="flex items-center justify-between gap-3 py-2">
            <div className="min-w-0">
              <div className="truncate font-medium">{e.listing_name}</div>
              <div className="text-xs text-slate-500">{e.role === "seller" ? `From ${e.buyer.name}` : `To ${e.seller.name}`}</div>
            </div>
            <StatusBadge status={e.status} />
          </li>
        ))}
      </ul>
    </div>
  );
}

function ItemsBlock({ items, uncertain }: { items: { name: string; quantity: string | null; notes: string | null }[]; uncertain: boolean }) {
  return (
    <div className={box}>
      <div className="mb-2 flex items-center justify-between">
        <div className="text-xs font-medium uppercase tracking-wide text-slate-400">Items I can see ({items.length})</div>
        {uncertain && <Badge className="bg-amber-100 text-amber-800">Some unclear, please verify</Badge>}
      </div>
      <ul className="divide-y divide-slate-100 text-sm">
        {items.map((i, idx) => (
          <li key={idx} className="flex items-start justify-between gap-3 py-1.5">
            <div className="min-w-0">
              <div className="font-medium">{i.name}</div>
              {i.notes && <div className="text-xs text-slate-500">{i.notes}</div>}
            </div>
            {i.quantity && <span className="shrink-0 rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-700">{i.quantity}</span>}
          </li>
        ))}
      </ul>
      <div className="mt-2 text-[11px] text-slate-400">Read from your photo or video by AI. Quantities are estimates.</div>
    </div>
  );
}

export function Blocks({ blocks }: { blocks: ChatBlock[] }) {
  const { switchUser } = useUser();
  return (
    <div className="mt-3 space-y-3">
      {blocks.map((b, i) => {
        switch (b.type) {
          case "listings": return <ListingsBlock key={i} items={b.items} />;
          case "draft": return <DraftBlock key={i} listing={b.listing} missing={b.missing} ready={b.ready} insights={b.insights} />;
          case "bundle": return <BundleBlock key={i} bundle={b.bundle} />;
          case "negotiation": return <NegotiationBlock key={i} n={b.negotiation} />;
          case "inventory": return <InventoryBlock key={i} items={b.overview.items} hours={b.overview.total_idle_hours_per_week} revenue={b.overview.potential_monthly_revenue} />;
          case "demand": return <DemandBlock key={i} d={b.demand} />;
          case "enquiries": return <EnquiriesBlock key={i} items={b.items} />;
          case "items": return <ItemsBlock key={i} items={b.items} uncertain={b.uncertain} />;
          case "switch_user":
            return (
              <Button key={i} variant="secondary" onClick={() => switchUser(b.user_id)}>
                <UserCog className="h-4 w-4" /> {b.label}
              </Button>
            );
        }
      })}
    </div>
  );
}
