import { Boxes, Clock, IndianRupee, Lightbulb } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { Button, Card, EmptyState, ErrorBox, Notice, PageHeader, Spinner, Stat, useAsync } from "../components/ui";
import { DAYS, inr } from "../lib/format";
import type { Listing } from "../types";

interface Item {
  resource_id: number;
  name: string;
  category_label: string;
  location: string;
  idle_hours_per_week: number;
  windows: Record<string, [string, string][]>;
  potential_monthly_revenue: number | null;
  suggestion: { headline: string; availability: { start: string; end: string } };
}
interface Overview {
  total_idle_hours_per_week: number;
  resources_with_idle_capacity: number;
  potential_monthly_revenue: number;
  items: Item[];
  assumptions: { note: string; bookable_hours: string; assumed_occupancy: number };
}

const HOURS = Array.from({ length: 16 }, (_, i) => i + 6);
const toH = (s: string) => Number(s.slice(0, 2)) + Number(s.slice(3)) / 60;

export default function Inventory() {
  const { data, error, loading, reload } = useAsync(() => api.get<Overview>("/inventory"), []);
  const navigate = useNavigate();
  const [busyId, setBusyId] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function createDraft(id: number) {
    setBusyId(id);
    setErr(null);
    try {
      const l = await api.post<Listing>(`/inventory/${id}/draft`);
      navigate(`/create?listing=${l.id}`);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusyId(null);
    }
  }

  if (loading) return <Spinner />;
  if (error || !data) return <ErrorBox message={error ?? "No data"} onRetry={reload} />;

  return (
    <div>
      <PageHeader title="Invisible Inventory" subtitle="AI finds unused capacity in your resources and proposes listings. Nothing is published without your approval." />
      <div className="grid gap-4 sm:grid-cols-3">
        <Stat label="Idle hours / week" value={data.total_idle_hours_per_week} icon={<Clock className="h-4 w-4" />} />
        <Stat label="Resources with idle capacity" value={data.resources_with_idle_capacity} icon={<Boxes className="h-4 w-4" />} />
        <Stat label="Potential revenue / month" value={inr(data.potential_monthly_revenue)} hint={`Assumes ${Math.round(data.assumptions.assumed_occupancy * 100)}% of idle hours get booked`} icon={<IndianRupee className="h-4 w-4" />} />
      </div>
      <div className="mt-4"><Notice tone="demo">{data.assumptions.note}</Notice></div>
      {err && <div className="mt-4"><ErrorBox message={err} /></div>}

      {data.items.length === 0 ? (
        <div className="mt-6"><EmptyState title="No idle capacity detected for this user" hint="Switch to the provider “Priya Nair” in the sidebar to see the demo schedule with an unused commercial kitchen." /></div>
      ) : (
        <div className="mt-6 space-y-6">
          {data.items.map((it) => (
            <Card key={it.resource_id} className="p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="text-lg font-semibold">{it.name}</h2>
                  <div className="text-sm text-slate-500">{it.category_label} · {it.location}</div>
                </div>
                <div className="text-right text-sm">
                  <div className="text-2xl font-semibold text-emerald-600">{it.idle_hours_per_week} h/week idle</div>
                  <div className="text-slate-500">≈ {inr(it.potential_monthly_revenue)} / month potential</div>
                </div>
              </div>

              <div className="mt-4 overflow-x-auto">
                <div className="min-w-[560px]">
                  <div className="ml-10 grid grid-cols-16 text-[10px] text-slate-400" style={{ display: "grid", gridTemplateColumns: "repeat(16, minmax(0, 1fr))" }}>
                    {HOURS.map((h) => <div key={h} className="text-center">{h}</div>)}
                  </div>
                  {DAYS.map((d) => {
                    const idle = it.windows[d] ?? [];
                    return (
                      <div key={d} className="mt-1 flex items-center">
                        <div className="w-10 text-xs text-slate-500">{d}</div>
                        <div className="grid flex-1 gap-0.5" style={{ gridTemplateColumns: "repeat(16, minmax(0, 1fr))" }}>
                          {HOURS.map((h) => {
                            const isIdle = idle.some(([s, e]) => h >= toH(s) && h + 1 <= toH(e) + 0.01);
                            return <div key={h} className={`h-5 rounded ${isIdle ? "bg-emerald-400" : "bg-slate-200"}`} title={`${d} ${h}:00 ${isIdle ? "idle" : "in use or listed"}`} />;
                          })}
                        </div>
                      </div>
                    );
                  })}
                  <div className="ml-10 mt-2 flex gap-4 text-xs text-slate-500">
                    <span className="flex items-center gap-1"><span className="h-3 w-3 rounded bg-emerald-400" /> Idle</span>
                    <span className="flex items-center gap-1"><span className="h-3 w-3 rounded bg-slate-200" /> In use or already listed</span>
                  </div>
                </div>
              </div>

              <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl bg-violet-50 p-4">
                <div className="flex max-w-xl items-start gap-2 text-sm text-violet-950">
                  <Lightbulb className="mt-0.5 h-4 w-4 shrink-0 text-violet-600" />
                  {it.suggestion.headline}
                </div>
                <Button busy={busyId === it.resource_id} onClick={() => createDraft(it.resource_id)}>Review listing draft</Button>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
