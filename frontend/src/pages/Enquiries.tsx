import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { Button, Card, EmptyState, ErrorBox, PageHeader, Spinner, StatusBadge, useAsync } from "../components/ui";
import { inr } from "../lib/format";
import type { Enquiry } from "../types";

export default function Enquiries() {
  const { data, error, loading, reload } = useAsync(() => api.get<Enquiry[]>("/enquiries"), []);
  const [err, setErr] = useState<string | null>(null);

  async function setStatus(id: number, status: string) {
    setErr(null);
    try {
      await api.patch(`/enquiries/${id}/status`, { status });
      reload();
    } catch (e) {
      setErr((e as Error).message);
    }
  }

  if (loading) return <Spinner />;
  if (error || !data) return <ErrorBox message={error ?? "No data"} onRetry={reload} />;

  const Section = ({ title, role }: { title: string; role: "buyer" | "seller" }) => {
    const rows = data.filter((e) => e.role === role);
    return (
      <div className="mb-8">
        <h2 className="mb-3 font-semibold">{title}</h2>
        {rows.length === 0 ? (
          <Card className="p-5 text-sm text-slate-500">Nothing here yet.</Card>
        ) : (
          <div className="space-y-3">
            {rows.map((e) => (
              <Card key={e.id} className="flex flex-wrap items-center justify-between gap-4 p-4">
                <div className="min-w-0">
                  <Link to={`/listing/${e.listing_id}`} className="font-medium hover:text-brand-600">{e.listing_name}</Link>
                  <div className="text-sm text-slate-500">
                    {role === "seller" ? `From ${e.buyer.name}${e.buyer.phone ? ` · ${e.buyer.phone}` : ""}` : `To ${e.seller.name}`}
                    {e.bundle_id ? " · part of a bundle" : ""}
                  </div>
                  {e.requirement && <div className="mt-1 text-sm text-slate-600">{e.requirement}</div>}
                </div>
                <div className="flex items-center gap-3">
                  {e.proposed_price !== null && <span className="text-sm font-medium">{inr(e.proposed_price)}</span>}
                  <StatusBadge status={e.status} />
                  {e.status === "pending" && role === "seller" && (
                    <>
                      <Button className="px-3 py-1 text-xs" onClick={() => setStatus(e.id, "accepted")}>Accept</Button>
                      <Button variant="secondary" className="px-3 py-1 text-xs" onClick={() => setStatus(e.id, "declined")}>Decline</Button>
                    </>
                  )}
                  {e.status === "pending" && role === "buyer" && (
                    <>
                      <Link to={`/negotiation?enquiry=${e.id}`} className="rounded-lg border border-slate-300 px-3 py-1 text-xs hover:bg-slate-50">Negotiate</Link>
                      <Button variant="ghost" className="px-3 py-1 text-xs" onClick={() => setStatus(e.id, "withdrawn")}>Withdraw</Button>
                    </>
                  )}
                </div>
              </Card>
            ))}
          </div>
        )}
      </div>
    );
  };

  return (
    <div>
      <PageHeader title="Enquiries" subtitle="Enquiries are non-binding. Accepting one does not create a booking by itself." />
      {err && <div className="mb-4"><ErrorBox message={err} /></div>}
      {data.length === 0 && <EmptyState title="No enquiries yet" hint="Send an enquiry from any listing or a Resource Fusion bundle." />}
      <Section title="Received (as provider)" role="seller" />
      <Section title="Sent (as buyer)" role="buyer" />
    </div>
  );
}
