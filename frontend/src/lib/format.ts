export const inr = (n: number | null | undefined) =>
  n === null || n === undefined ? "—" : `₹${Math.round(n).toLocaleString("en-IN")}`;

export const UNIT_LABEL: Record<string, string> = { hour: "hr", day: "day", week: "week", month: "month", trip: "trip" };

export const priceText = (amount: number | null, unit: string) => (amount === null ? "Price not set" : `${inr(amount)} / ${UNIT_LABEL[unit] ?? unit}`);

export const CATEGORIES: Record<string, string> = {
  commercial_kitchen: "Commercial Kitchen",
  cold_storage: "Cold Storage",
  kitchen_equipment: "Kitchen Equipment",
  delivery: "Delivery & Vehicles",
  warehouse: "Warehouse",
  event_equipment: "Event Equipment",
  workspace: "Workspace & Studio",
  machinery: "Machinery & Production",
  other: "Other",
};

export const AREAS = [
  "Koramangala", "Indiranagar", "HSR Layout", "BTM Layout", "Jayanagar", "JP Nagar", "Whitefield", "Marathahalli",
  "Electronic City", "Yelahanka", "Hebbal", "Peenya", "Rajajinagar", "Malleshwaram", "Bommanahalli",
];

export const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export const STATUS_STYLE: Record<string, string> = {
  pending: "bg-amber-100 text-amber-800",
  accepted: "bg-emerald-100 text-emerald-800",
  declined: "bg-rose-100 text-rose-800",
  withdrawn: "bg-slate-200 text-slate-700",
  open: "bg-sky-100 text-sky-800",
  proposed_agreement: "bg-violet-100 text-violet-800",
  confirmed: "bg-emerald-100 text-emerald-800",
  no_deal: "bg-rose-100 text-rose-800",
  rejected: "bg-rose-100 text-rose-800",
  proposed: "bg-violet-100 text-violet-800",
  partial: "bg-amber-100 text-amber-800",
  enquiries_sent: "bg-sky-100 text-sky-800",
  all_providers_confirmed: "bg-emerald-100 text-emerald-800",
  needs_attention: "bg-rose-100 text-rose-800",
};

export const statusLabel = (s: string) => s.replace(/_/g, " ");
