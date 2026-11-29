import { Link } from "react-router-dom";
import { api } from "../api";
import { Cover } from "../components/ListingCard";
import { Badge, Button, Card, EmptyState, ErrorBox, PageHeader, Spinner, useAsync } from "../components/ui";
import { priceText } from "../lib/format";
import type { Listing } from "../types";

export default function MyResources() {
  const { data, error, loading, reload } = useAsync(() => api.get<Listing[]>("/listings?mine=true"), []);
  if (loading) return <Spinner />;
  if (error || !data) return <ErrorBox message={error ?? "No data"} onRetry={reload} />;

  return (
    <div>
      <PageHeader
        title="My Resources"
        subtitle="Your listings, published and draft."
        action={<Link to="/create" className="rounded-xl bg-brand-500 px-4 py-2 text-sm font-medium text-white hover:bg-brand-600">New listing</Link>}
      />
      {data.length === 0 ? (
        <EmptyState title="You have no listings" hint="Create one by voice or text, or switch to a provider such as Fatima Foods or Priya Nair." />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {data.map((l) => (
            <Card key={l.id} className="flex overflow-hidden">
              <Cover listing={l} className="h-auto w-40 shrink-0" />
              <div className="flex flex-1 flex-col p-4">
                <div className="flex items-start justify-between gap-2">
                  <Link to={`/listing/${l.id}`} className="font-medium hover:text-brand-600">{l.name}</Link>
                  {l.published ? <Badge className="bg-emerald-100 text-emerald-800">Published</Badge> : <Badge className="bg-amber-100 text-amber-800">Draft</Badge>}
                </div>
                <div className="mt-1 text-xs text-slate-500">{l.category_label} · {l.location ?? "No area"} · {l.availability_text}</div>
                <div className="mt-2 font-semibold">{priceText(l.price_amount, l.price_unit)}</div>
                <div className="mt-auto flex gap-2 pt-3">
                  <Link to={`/create?listing=${l.id}`} className="rounded-lg border border-slate-300 px-3 py-1 text-xs hover:bg-slate-50">Edit</Link>
                  {l.published && <Button variant="secondary" className="px-3 py-1 text-xs" onClick={async () => { await api.post(`/listings/${l.id}/unpublish`); reload(); }}>Unpublish</Button>}
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
