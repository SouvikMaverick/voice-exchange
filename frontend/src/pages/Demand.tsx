import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api";
import { Badge, Card, ErrorBox, Notice, PageHeader, Spinner, useAsync } from "../components/ui";
import { CATEGORIES } from "../lib/format";

interface DemandData {
  disclaimer: string;
  as_of: string;
  categories: { category: string; label: string; demand_30d: number; growth_pct: number | null; live_listings: number; demand_per_listing: number }[];
  opportunities: { label: string; location: string; demand_30d: number; live_listings: number; demand_supply_ratio: number }[];
  selected_category: string;
  selected_label: string;
  series: { date: string; demand: number | null; moving_avg: number | null; forecast: number | null }[];
  trend_slope_per_day: number;
  forecast_cards: { category: string; label: string; next_14d_estimate: number; last_14d_actual: number; change_pct: number | null }[];
  recommendations: string[];
}

export default function Demand() {
  const [category, setCategory] = useState("commercial_kitchen");
  const { data, error, loading, reload } = useAsync(() => api.get<DemandData>(`/demand?category=${category}`), [category]);

  if (loading && !data) return <Spinner />;
  if (error || !data) return <ErrorBox message={error ?? "No data"} onRetry={reload} />;

  return (
    <div>
      <PageHeader
        title="Future Demand Radar"
        subtitle="Where demand is emerging and where supply is thin. Built from seeded synthetic data with moving averages and a simple linear trend."
        action={
          <select className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm" value={category} onChange={(e) => setCategory(e.target.value)} aria-label="Category">
            {Object.entries(CATEGORIES).filter(([k]) => k !== "other").map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        }
      />
      <Notice tone="demo">{data.disclaimer} Data as of {data.as_of}.</Notice>

      <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {data.forecast_cards.map((f) => (
          <Card key={f.category} className="p-4">
            <div className="text-xs uppercase tracking-wide text-slate-500">{f.label}</div>
            <div className="mt-1 text-2xl font-semibold">{f.next_14d_estimate}</div>
            <div className="text-xs text-slate-500">requests expected in next 14 days (trend estimate)</div>
            {f.change_pct !== null && (
              <Badge className={f.change_pct >= 0 ? "mt-2 bg-emerald-100 text-emerald-800" : "mt-2 bg-rose-100 text-rose-800"}>{f.change_pct >= 0 ? "+" : ""}{f.change_pct}% vs last 14 days</Badge>
            )}
          </Card>
        ))}
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card className="p-5">
          <h2 className="mb-1 font-semibold">{data.selected_label}: daily demand and forecast</h2>
          <p className="mb-3 text-xs text-slate-500">Trend: {data.trend_slope_per_day >= 0 ? "+" : ""}{data.trend_slope_per_day} requests/day per day (7-day moving average)</p>
          <div className="h-72">
            <ResponsiveContainer>
              <LineChart data={data.series}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="date" tick={{ fontSize: 10 }} tickFormatter={(d: string) => d.slice(5)} minTickGap={24} />
                <YAxis tick={{ fontSize: 10 }} />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="demand" name="Daily requests" stroke="#cbd5e1" dot={false} />
                <Line type="monotone" dataKey="moving_avg" name="7-day average" stroke="#7c5cf0" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="forecast" name="Forecast" stroke="#f59e0b" strokeWidth={2} strokeDasharray="5 4" dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="p-5">
          <h2 className="mb-3 font-semibold">Most requested categories (30 days)</h2>
          <div className="h-72">
            <ResponsiveContainer>
              <BarChart data={data.categories} layout="vertical" margin={{ left: 40 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis type="number" tick={{ fontSize: 10 }} />
                <YAxis type="category" dataKey="label" tick={{ fontSize: 11 }} width={120} />
                <Tooltip />
                <Bar dataKey="demand_30d" name="Requests" fill="#7c5cf0" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card className="overflow-hidden">
          <h2 className="p-5 pb-2 font-semibold">Supply-demand gaps by location</h2>
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500">
              <tr><th className="px-5 py-2">Category</th><th>Area</th><th>Requests</th><th>Live listings</th><th>Ratio</th></tr>
            </thead>
            <tbody>
              {data.opportunities.map((o) => (
                <tr key={o.label + o.location} className="border-t border-slate-100">
                  <td className="px-5 py-2">{o.label}</td>
                  <td>{o.location}</td>
                  <td>{o.demand_30d}</td>
                  <td>{o.live_listings}</td>
                  <td><Badge className={o.demand_supply_ratio > 15 ? "bg-rose-100 text-rose-800" : "bg-amber-100 text-amber-800"}>{o.demand_supply_ratio}×</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>

        <Card className="p-5">
          <h2 className="mb-3 font-semibold">Recommended provider actions</h2>
          <ul className="space-y-3 text-sm text-slate-700">
            {data.recommendations.map((r) => <li key={r} className="rounded-xl bg-violet-50 p-3">{r}</li>)}
          </ul>
          <h3 className="mb-2 mt-6 text-sm font-semibold">Growth vs previous 30 days</h3>
          <ul className="space-y-1 text-sm">
            {data.categories.slice(0, 6).map((c) => (
              <li key={c.category} className="flex justify-between">
                <span>{c.label}</span>
                <span className={(c.growth_pct ?? 0) >= 0 ? "text-emerald-700" : "text-rose-700"}>{c.growth_pct === null ? "n/a" : `${c.growth_pct >= 0 ? "+" : ""}${c.growth_pct}%`}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </div>
  );
}
