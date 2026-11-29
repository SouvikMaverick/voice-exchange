import { Clock, MapPin, Video } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { priceText } from "../lib/format";
import type { Listing } from "../types";
import { Badge, Card } from "./ui";

export function Cover({ listing, className = "h-44" }: { listing: Listing; className?: string }) {
  const first = listing.media.find((m) => m.thumbnail_url || m.type === "image");
  const hasVideo = listing.media.some((m) => m.type === "video");
  return (
    <div className={`relative overflow-hidden bg-slate-100 ${className}`}>
      {first ? (
        <img src={first.thumbnail_url ?? first.url} alt={listing.name} className="h-full w-full object-cover" loading="lazy" />
      ) : (
        <div className="flex h-full items-center justify-center text-sm text-slate-400">No media</div>
      )}
      {hasVideo && (
        <span className="absolute bottom-2 left-2 flex items-center gap-1 rounded-full bg-black/70 px-2 py-0.5 text-xs text-white">
          <Video className="h-3 w-3" /> Video
        </span>
      )}
      {listing.media.length > 0 && (
        <span className="absolute bottom-2 right-2 rounded-full bg-black/70 px-2 py-0.5 text-xs text-white">{listing.media.length} media</span>
      )}
    </div>
  );
}

export default function ListingCard({
  listing,
  reasons,
  score,
  footer,
}: {
  listing: Listing;
  reasons?: string[];
  score?: number;
  footer?: ReactNode;
}) {
  return (
    <Card className="flex flex-col overflow-hidden transition hover:shadow-md">
      <Link to={`/listing/${listing.id}`}>
        <Cover listing={listing} />
      </Link>
      <div className="flex flex-1 flex-col p-4">
        <div className="flex items-start justify-between gap-2">
          <Link to={`/listing/${listing.id}`} className="font-medium text-slate-900 hover:text-brand-600">
            {listing.name}
          </Link>
          {score !== undefined && <Badge className="bg-violet-100 text-violet-800">{Math.min(100, Math.round(score))}% match</Badge>}
        </div>
        <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
          <Badge>{listing.category_label}</Badge>
          <span className="flex items-center gap-1">
            <MapPin className="h-3 w-3" />
            {listing.location ?? listing.city}
          </span>
          <span className="flex items-center gap-1">
            <Clock className="h-3 w-3" />
            {listing.availability_text}
          </span>
        </div>
        <div className="mt-3 text-lg font-semibold text-slate-900">{priceText(listing.price_amount, listing.price_unit)}</div>
        {reasons && reasons.length > 0 && (
          <ul className="mt-2 space-y-1 text-xs text-slate-600">
            {reasons.slice(0, 4).map((r) => (
              <li key={r} className="flex gap-1.5">
                <span className="text-emerald-600">✓</span>
                {r}
              </li>
            ))}
          </ul>
        )}
        {footer && <div className="mt-auto pt-3">{footer}</div>}
      </div>
    </Card>
  );
}
