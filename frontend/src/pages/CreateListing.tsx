import { CheckCircle2, ImagePlus, Sparkles, Trash2, Video } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, upload } from "../api";
import MediaGallery from "../components/MediaGallery";
import { Badge, Button, Card, ErrorBox, inputCls, Notice, PageHeader, Spinner } from "../components/ui";
import VoiceInput from "../components/VoiceInput";
import { AREAS, CATEGORIES, DAYS } from "../lib/format";
import { extractFrames } from "../lib/video";
import type { DraftResponse, Listing, Media } from "../types";

interface Form {
  name: string;
  category: string;
  location: string;
  capacity: string;
  price_amount: string;
  price_unit: string;
  min_price: string;
  description: string;
  equipment: string;
  facilities: string;
  access_conditions: string;
  start: string;
  end: string;
  days: number[];
}

const EMPTY: Form = {
  name: "", category: "", location: "", capacity: "", price_amount: "", price_unit: "day", min_price: "",
  description: "", equipment: "", facilities: "", access_conditions: "", start: "", end: "", days: [0, 1, 2, 3, 4, 5, 6],
};

const list = (s: string) => s.split(",").map((x) => x.trim()).filter(Boolean);

function fromListing(l: Listing): Form {
  return {
    name: l.name === "Untitled resource" ? "" : l.name,
    category: l.category === "other" ? "" : l.category,
    location: l.location ?? "",
    capacity: l.capacity ?? "",
    price_amount: l.price_amount === null ? "" : String(l.price_amount),
    price_unit: l.price_unit,
    min_price: l.min_price ? String(l.min_price) : "",
    description: l.description ?? "",
    equipment: l.equipment.join(", "),
    facilities: l.facilities.join(", "),
    access_conditions: l.access_conditions ?? "",
    start: l.availability.start ?? "",
    end: l.availability.end ?? "",
    days: l.availability.days ?? [0, 1, 2, 3, 4, 5, 6],
  };
}

function applyDraft(prev: Form, f: Record<string, unknown>): Form {
  const next = { ...prev };
  const s = (k: string) => (typeof f[k] === "string" ? (f[k] as string) : null);
  for (const k of ["name", "category", "location", "capacity", "description", "access_conditions"] as const) {
    const v = s(k);
    if (v) next[k] = v;
  }
  if (typeof f.price_amount === "number") next.price_amount = String(f.price_amount);
  if (typeof f.price_unit === "string") next.price_unit = f.price_unit;
  if (Array.isArray(f.equipment)) next.equipment = (f.equipment as string[]).join(", ");
  if (Array.isArray(f.facilities)) next.facilities = (f.facilities as string[]).join(", ");
  const av = f.availability as { start?: string; end?: string; days?: number[] } | undefined;
  if (av?.start) next.start = av.start;
  if (av?.end) next.end = av.end;
  if (av?.days) next.days = av.days;
  return next;
}

export default function CreateListing() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const [listingId, setListingId] = useState<number | null>(params.get("listing") ? Number(params.get("listing")) : null);
  const [listing, setListing] = useState<Listing | null>(null);
  const [loading, setLoading] = useState(!!params.get("listing"));
  const [voice, setVoice] = useState("");
  const [extra, setExtra] = useState("");
  const [form, setForm] = useState<Form>(EMPTY);
  const [draft, setDraft] = useState<DraftResponse | null>(null);
  const [imgProgress, setImgProgress] = useState<number | null>(null);
  const [vidProgress, setVidProgress] = useState<number | null>(null);
  const [analysing, setAnalysing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [approved, setApproved] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notes, setNotes] = useState<string[]>([]);
  const imgInput = useRef<HTMLInputElement>(null);
  const vidInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!listingId || listing) return;
    api
      .get<Listing>(`/listings/${listingId}`)
      .then((l) => {
        setListing(l);
        setForm(fromListing(l));
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [listingId, listing]);

  const refresh = async (id: number) => setListing(await api.get<Listing>(`/listings/${id}`));

  async function ensureDraft(): Promise<number> {
    if (listingId) return listingId;
    const l = await api.post<Listing>("/listings");
    setListingId(l.id);
    setListing(l);
    setParams({ listing: String(l.id) }, { replace: true });
    return l.id;
  }

  async function onImages(files: FileList | null) {
    if (!files?.length) return;
    setError(null);
    try {
      const id = await ensureDraft();
      const fd = new FormData();
      Array.from(files).forEach((f) => fd.append("files", f));
      setImgProgress(0);
      const res = await upload<{ errors: { filename: string; message: string }[] }>(`/listings/${id}/media/images`, fd, setImgProgress);
      setNotes(res.errors.map((e) => `${e.filename}: ${e.message}`));
      await refresh(id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setImgProgress(null);
      if (imgInput.current) imgInput.current.value = "";
    }
  }

  async function onVideo(file: File | undefined) {
    if (!file) return;
    setError(null);
    try {
      const { frames, duration } = await extractFrames(file);
      if (duration > 60) throw new Error(`Video is ${Math.round(duration)}s. Please upload a clip of 60 seconds or less.`);
      const id = await ensureDraft();
      const fd = new FormData();
      fd.append("file", file);
      frames.forEach((b, i) => fd.append("frames", b, `frame${i}.jpg`));
      if (duration) fd.append("duration_seconds", String(duration));
      setVidProgress(0);
      await upload(`/listings/${id}/media/video`, fd, setVidProgress);
      await refresh(id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setVidProgress(null);
      if (vidInput.current) vidInput.current.value = "";
    }
  }

  async function removeMedia(m: Media) {
    try {
      await api.del(`/media/${m.id}`);
      if (listingId) await refresh(listingId);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function analyse() {
    setError(null);
    setAnalysing(true);
    try {
      const id = await ensureDraft();
      const d = await api.post<DraftResponse>("/ai/listing-draft", { listing_id: id, transcript: voice, text: extra });
      setDraft(d);
      setForm((prev) => applyDraft(prev, d.fields));
      await refresh(id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setAnalysing(false);
    }
  }

  const missing: string[] = [];
  if (!form.name.trim()) missing.push("name");
  if (!form.category) missing.push("category");
  if (!form.location) missing.push("location");
  if (!form.price_amount) missing.push("price");
  if (!form.start || !form.end) missing.push("availability window");

  function body() {
    return {
      name: form.name || undefined,
      category: form.category || undefined,
      location: form.location || undefined,
      capacity: form.capacity || undefined,
      description: form.description || undefined,
      price_amount: form.price_amount ? Number(form.price_amount) : undefined,
      price_unit: form.price_unit,
      min_price: form.min_price ? Number(form.min_price) : undefined,
      equipment: list(form.equipment),
      facilities: list(form.facilities),
      access_conditions: form.access_conditions || undefined,
      visual_summary: draft?.visual_summary || undefined,
      availability: form.start && form.end ? { start: form.start, end: form.end, days: form.days } : undefined,
    };
  }

  async function save(publish: boolean) {
    setError(null);
    setBusy(true);
    try {
      const id = await ensureDraft();
      await api.put(`/listings/${id}`, body());
      if (publish) {
        await api.post(`/listings/${id}/publish`, { confirm: true });
        navigate(`/listing/${id}`);
      } else {
        await refresh(id);
        setNotes(["Draft saved. It is not visible to buyers until you publish."]);
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const set = <K extends keyof Form>(k: K, v: Form[K]) => setForm((f) => ({ ...f, [k]: v }));
  const src = (k: string) => draft?.field_sources[k];
  const SrcBadge = ({ k }: { k: string }) =>
    src(k)?.includes("verify") ? <Badge className="bg-amber-100 text-amber-800">AI-suggested, verify</Badge> : null;

  if (loading) return <Spinner />;

  return (
    <div>
      <PageHeader
        title="Create a listing"
        subtitle="Speak or type what you have, add photos and a short video, then review the AI-generated draft. Nothing is published until you approve it."
      />
      {error && (
        <div className="mb-4">
          <ErrorBox message={error} />
        </div>
      )}
      {notes.length > 0 && (
        <div className="mb-4 space-y-1">
          {notes.map((n) => (
            <Notice key={n} tone="warn">
              {n}
            </Notice>
          ))}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-6">
          <Card className="p-5">
            <h2 className="mb-1 font-semibold">1. Describe it</h2>
            <p className="mb-3 text-xs text-slate-500">
              Example: "I have a commercial kitchen in Koramangala. It is free from 3 PM to 10 PM. I want ₹1,500 per day."
            </p>
            <VoiceInput value={voice} onChange={setVoice} placeholder="Tap the mic and speak, or type here…" />
            <label className="mb-1 mt-4 block text-xs font-medium text-slate-600">Additional details (optional)</label>
            <textarea className={inputCls} rows={2} value={extra} onChange={(e) => setExtra(e.target.value)} placeholder="Equipment, access rules, anything else" />
          </Card>

          <Card className="p-5">
            <h2 className="mb-3 font-semibold">2. Show it</h2>
            <div className="flex flex-wrap gap-3">
              <input ref={imgInput} type="file" accept="image/jpeg,image/png,image/webp" multiple hidden onChange={(e) => onImages(e.target.files)} />
              <input ref={vidInput} type="file" accept="video/mp4,video/webm,video/quicktime" hidden onChange={(e) => onVideo(e.target.files?.[0])} />
              <Button variant="secondary" onClick={() => imgInput.current?.click()} busy={imgProgress !== null}>
                <ImagePlus className="h-4 w-4" /> Add photos
              </Button>
              <Button variant="secondary" onClick={() => vidInput.current?.click()} busy={vidProgress !== null} disabled={!!listing?.media.some((m) => m.type === "video")}>
                <Video className="h-4 w-4" /> Add video (max 60 s)
              </Button>
            </div>
            {(imgProgress !== null || vidProgress !== null) && (
              <div className="mt-3 h-2 overflow-hidden rounded-full bg-slate-100">
                <div className="h-full bg-brand-500 transition-all" style={{ width: `${imgProgress ?? vidProgress}%` }} />
              </div>
            )}
            <div className="mt-4">
              <MediaGallery media={listing?.media ?? []} onDelete={removeMedia} />
            </div>
          </Card>

          <Button onClick={analyse} busy={analysing} className="w-full py-3">
            <Sparkles className="h-4 w-4" /> 3. Generate listing draft with AI
          </Button>
        </div>

        <div className="space-y-6">
          {draft && !draft.ai.enabled && (
            <Notice tone="warn">
              AI is not configured, so this draft came from rule-based parsing of your words only. Photos and video were stored but not analysed — please describe what they show.
            </Notice>
          )}
          {draft && draft.follow_up_questions.length > 0 && (
            <Card className="border-amber-200 bg-amber-50 p-5">
              <h3 className="mb-2 text-sm font-semibold text-amber-900">Please confirm</h3>
              <ul className="list-disc space-y-1 pl-5 text-sm text-amber-900">
                {draft.follow_up_questions.map((q) => (
                  <li key={q}>{q}</li>
                ))}
              </ul>
            </Card>
          )}
          {draft && draft.media_insights.length > 0 && (
            <Card className="p-5">
              <h3 className="mb-2 text-sm font-semibold">What AI saw in your media</h3>
              <ul className="space-y-2 text-sm text-slate-700">
                {draft.media_insights.map((m) => (
                  <li key={m.media_id} className="rounded-lg bg-slate-50 p-3">
                    <div className="mb-1 flex items-center gap-2">
                      <Badge>{m.type}</Badge>
                      {m.simulated ? <Badge className="bg-amber-100 text-amber-800">Not analysed</Badge> : <Badge className="bg-emerald-100 text-emerald-800">confidence: {m.confidence}</Badge>}
                    </div>
                    {m.description}
                    {m.detected_objects && m.detected_objects.length > 0 && <div className="mt-1 text-xs text-slate-500">Detected: {m.detected_objects.join(", ")}</div>}
                  </li>
                ))}
              </ul>
            </Card>
          )}

          <Card className="p-5">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="font-semibold">4. Review and approve</h2>
              {missing.length > 0 && <Badge className="bg-amber-100 text-amber-800">Missing: {missing.join(", ")}</Badge>}
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Title" extra={<SrcBadge k="name" />} full>
                <input className={inputCls} value={form.name} onChange={(e) => set("name", e.target.value)} />
              </Field>
              <Field label="Category" extra={<SrcBadge k="category" />}>
                <select className={inputCls} value={form.category} onChange={(e) => set("category", e.target.value)}>
                  <option value="">Select…</option>
                  {Object.entries(CATEGORIES).filter(([k]) => k !== "other").map(([k, v]) => (
                    <option key={k} value={k}>{v}</option>
                  ))}
                </select>
              </Field>
              <Field label="Area (Bengaluru)">
                <select className={inputCls} value={form.location} onChange={(e) => set("location", e.target.value)}>
                  <option value="">Select…</option>
                  {AREAS.map((a) => <option key={a}>{a}</option>)}
                </select>
              </Field>
              <Field label="Price (₹)">
                <input className={inputCls} type="number" min={0} value={form.price_amount} onChange={(e) => set("price_amount", e.target.value)} />
              </Field>
              <Field label="Per">
                <select className={inputCls} value={form.price_unit} onChange={(e) => set("price_unit", e.target.value)}>
                  {["hour", "day", "week", "month", "trip"].map((u) => <option key={u}>{u}</option>)}
                </select>
              </Field>
              <Field label="Available from">
                <input className={inputCls} type="time" value={form.start} onChange={(e) => set("start", e.target.value)} />
              </Field>
              <Field label="Available until">
                <input className={inputCls} type="time" value={form.end} onChange={(e) => set("end", e.target.value)} />
              </Field>
              <Field label="Days" full>
                <div className="flex flex-wrap gap-1.5">
                  {DAYS.map((d, i) => (
                    <button
                      key={d}
                      type="button"
                      onClick={() => set("days", form.days.includes(i) ? form.days.filter((x) => x !== i) : [...form.days, i].sort())}
                      className={`rounded-full px-3 py-1 text-xs ${form.days.includes(i) ? "bg-brand-500 text-white" : "bg-slate-100 text-slate-600"}`}
                    >
                      {d}
                    </button>
                  ))}
                </div>
              </Field>
              <Field label="Capacity">
                <input className={inputCls} value={form.capacity} onChange={(e) => set("capacity", e.target.value)} placeholder="e.g. 600 sq ft" />
              </Field>
              <Field label="Lowest price you'd accept (private)">
                <input className={inputCls} type="number" min={0} value={form.min_price} onChange={(e) => set("min_price", e.target.value)} placeholder="Used only by AI negotiation" />
              </Field>
              <Field label="Equipment (comma separated)" extra={<SrcBadge k="equipment" />} full>
                <input className={inputCls} value={form.equipment} onChange={(e) => set("equipment", e.target.value)} />
              </Field>
              <Field label="Facilities (comma separated)" extra={<SrcBadge k="facilities" />} full>
                <input className={inputCls} value={form.facilities} onChange={(e) => set("facilities", e.target.value)} />
              </Field>
              <Field label="Access conditions" full>
                <input className={inputCls} value={form.access_conditions} onChange={(e) => set("access_conditions", e.target.value)} />
              </Field>
              <Field label="Description" extra={<SrcBadge k="description" />} full>
                <textarea className={inputCls} rows={3} value={form.description} onChange={(e) => set("description", e.target.value)} />
              </Field>
            </div>

            <label className="mt-4 flex items-start gap-2 text-sm text-slate-700">
              <input type="checkbox" className="mt-1" checked={approved} onChange={(e) => setApproved(e.target.checked)} />
              I have reviewed this listing and approve publishing it to the marketplace.
            </label>
            <div className="mt-4 flex gap-3">
              <Button onClick={() => save(true)} disabled={!approved || missing.length > 0} busy={busy}>
                <CheckCircle2 className="h-4 w-4" /> Approve and publish
              </Button>
              <Button variant="secondary" onClick={() => save(false)} disabled={busy}>
                Save draft
              </Button>
              {listingId && !listing?.published && (
                <Button
                  variant="ghost"
                  onClick={async () => {
                    await api.del(`/listings/${listingId}`);
                    navigate("/resources");
                  }}
                >
                  <Trash2 className="h-4 w-4" /> Discard
                </Button>
              )}
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}

function Field({ label, children, extra, full }: { label: string; children: React.ReactNode; extra?: React.ReactNode; full?: boolean }) {
  return (
    <div className={full ? "sm:col-span-2" : ""}>
      <div className="mb-1 flex items-center gap-2 text-xs font-medium text-slate-600">
        {label} {extra}
      </div>
      {children}
    </div>
  );
}
