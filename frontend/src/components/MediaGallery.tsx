import { ChevronLeft, ChevronRight, Play, X } from "lucide-react";
import { useEffect, useState } from "react";
import type { Media } from "../types";

/** Thumbnail strip plus a full-screen viewer for images and native video playback. */
export default function MediaGallery({ media, onDelete }: { media: Media[]; onDelete?: (m: Media) => void }) {
  const [open, setOpen] = useState<number | null>(null);

  useEffect(() => {
    if (open === null) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(null);
      if (e.key === "ArrowRight") setOpen((i) => (i === null ? i : (i + 1) % media.length));
      if (e.key === "ArrowLeft") setOpen((i) => (i === null ? i : (i - 1 + media.length) % media.length));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, media.length]);

  if (!media.length) {
    return <div className="flex h-48 items-center justify-center rounded-xl bg-slate-100 text-sm text-slate-400">No photos or video yet</div>;
  }
  const current = open !== null ? media[open] : null;

  return (
    <>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
        {media.map((m, i) => (
          <div key={m.id} className="group relative overflow-hidden rounded-xl bg-slate-100">
            <button type="button" onClick={() => setOpen(i)} className="block aspect-[4/3] w-full">
              {m.thumbnail_url || m.type === "image" ? (
                <img src={m.thumbnail_url ?? m.url} alt="" className="h-full w-full object-cover transition group-hover:scale-105" loading="lazy" />
              ) : (
                <div className="flex h-full items-center justify-center bg-navy-800 text-white">Video</div>
              )}
              {m.type === "video" && (
                <span className="absolute inset-0 flex items-center justify-center bg-black/30">
                  <Play className="h-10 w-10 text-white" fill="white" />
                </span>
              )}
            </button>
            {m.is_sample && <span className="absolute left-2 top-2 rounded bg-black/60 px-1.5 py-0.5 text-[10px] text-white">Sample</span>}
            {onDelete && (
              <button
                type="button"
                onClick={() => onDelete(m)}
                aria-label="Delete media"
                className="absolute right-2 top-2 rounded-full bg-black/60 p-1 text-white hover:bg-rose-600"
              >
                <X className="h-4 w-4" />
              </button>
            )}
          </div>
        ))}
      </div>

      {current && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/90 p-4" onClick={() => setOpen(null)}>
          <button className="absolute right-4 top-4 text-white" aria-label="Close" onClick={() => setOpen(null)}>
            <X className="h-7 w-7" />
          </button>
          {media.length > 1 && (
            <>
              <button
                className="absolute left-4 text-white"
                aria-label="Previous"
                onClick={(e) => {
                  e.stopPropagation();
                  setOpen((open! - 1 + media.length) % media.length);
                }}
              >
                <ChevronLeft className="h-9 w-9" />
              </button>
              <button
                className="absolute right-4 text-white"
                aria-label="Next"
                onClick={(e) => {
                  e.stopPropagation();
                  setOpen((open! + 1) % media.length);
                }}
              >
                <ChevronRight className="h-9 w-9" />
              </button>
            </>
          )}
          <div onClick={(e) => e.stopPropagation()} className="max-h-full max-w-5xl">
            {current.type === "image" ? (
              <img src={current.url} alt="" className="max-h-[88vh] rounded-lg object-contain" />
            ) : (
              <video src={current.url} controls autoPlay className="max-h-[88vh] rounded-lg" />
            )}
          </div>
        </div>
      )}
    </>
  );
}
