import { ArrowRight, Boxes, Handshake, IndianRupee, Mail, Package } from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "../api";
import ListingCard from "../components/ListingCard";
import { Card, ErrorBox, Notice, Spinner, Stat, useAsync } from "../components/ui";
import { inr } from "../lib/format";
import type { Listing } from "../types";

interface DashboardData {
  active_listings: number;
  categories: { category: string; label: string; count: number }[];
  idle_hours_per_week: number;
  potential_monthly_revenue: number;
  pending_enquiries: number;
  open_negotiations: number;
  recent_listings: Listing[];
  top_opportunities: { label: string; location: string; demand_30d: number; live_listings: number; demand_supply_ratio: number }[];
  recommended_actions: { title: string; target: string }[];
  synthetic_note: string;
}

export default function Dashboard() {
  const { data, error, loading, reload } = useAsync(() => api.get<DashboardData>("/dashboard"), []);
  if (loading) return <Spinner />;
  if (error || !data) return <ErrorBox message={error ?? "No data"} onRetry={reload} />;

  return (
    <div>
      <div className="mb-8 overflow-hidden rounded-3xl bg-gradient-to-br from-navy-950 via-navy-900 to-brand-600 p-8 text-white">
        <div className="text-xs font-medium uppercase tracking-widest text-brand-400">Multimodal AI marketplace</div>
        <h1 className="mt-2 max-w-2xl text-3xl font-semibold leading-tight md:text-4xl">The marketplace where you don't search. You simply speak.</h1>
        <p className="mt-3 max-w-xl text-sm text-slate-300">
          Speak what you have, show it with photos and video, speak what you need. AI turns idle capacity into opportunity.
        </p>
        <div className="mt-6 flex flex-wrap gap-3">
          <Link to="/create" className="rounded-xl bg-white px-4 py-2 text-sm font-medium text-navy-900 hover:bg-slate-100">
            List a resource
          </Link>
          <Link to="/discover" className="rounded-xl border border-white/30 px-4 py-2 text-sm font-medium hover:bg-white/10">
            Find a resource
          </Link>
          <Link to="/fusion" className="rounded-xl border border-white/30 px-4 py-2 text-sm font-medium hover:bg-white/10">
            Build a bundle
          </Link>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Active resources" value={data.active_listings} hint={`${data.categories.length} categories`} icon={<Package className="h-4 w-4" />} />
        <Stat label="Idle capacity" value={`${data.idle_hours_per_week.toLocaleString()} h/wk`} hint="Synthetic utilisation schedules" icon={<Boxes className="h-4 w-4" />} />
        <Stat label="Potential value unlocked" value={inr(data.potential_monthly_revenue)} hint="Estimated per month, demo assumptions" icon={<IndianRupee className="h-4 w-4" />} />
        <Stat
          label="Active enquiries"
          value={data.pending_enquiries}
          hint={`${data.open_negotiations} negotiations in progress`}
          icon={<Mail className="h-4 w-4" />}
        />
      </div>

      <div className="mt-8 grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-lg font-semibold">Recent matches and listings</h2>
            <Link to="/discover" className="flex items-center gap-1 text-sm text-brand-600">
              Browse all <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            {data.recent_listings.map((l) => (
              <ListingCard key={l.id} listing={l} />
            ))}
          </div>
        </div>

        <div className="space-y-6">
          <Card className="p-5">
            <h2 className="mb-3 flex items-center gap-2 font-semibold">
              <Handshake className="h-4 w-4 text-brand-500" /> Recommended actions
            </h2>
            <ul className="space-y-3 text-sm">
              {data.recommended_actions.map((a, i) => (
                <li key={i}>
                  <Link to={`/${a.target}`} className="block rounded-xl bg-slate-50 p-3 text-slate-700 hover:bg-violet-50">
                    {a.title}
                  </Link>
                </li>
              ))}
            </ul>
          </Card>
          <Card className="p-5">
            <h2 className="mb-3 font-semibold">Demand opportunities</h2>
            <ul className="space-y-2 text-sm">
              {data.top_opportunities.map((o) => (
                <li key={o.label + o.location} className="flex items-center justify-between">
                  <span>
                    {o.label} · {o.location}
                  </span>
                  <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs text-amber-800">{o.demand_supply_ratio}× demand/supply</span>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      </div>
      <div className="mt-6">
        <Notice tone="demo">{data.synthetic_note}</Notice>
      </div>
    </div>
  );
}
