import type { Bundle, Enquiry, Listing, Negotiation } from "../types";

export interface DraftInsight {
  media_id?: number;
  type?: string;
  description?: string;
  detected_objects?: string[];
  confidence?: string;
  simulated?: boolean;
}

export interface InventoryItem {
  resource_id: number;
  name: string;
  category_label: string;
  location: string;
  idle_hours_per_week: number;
  potential_monthly_revenue: number | null;
  suggestion: { headline: string };
}

export interface DemandData {
  disclaimer: string;
  selected_label: string;
  series: { date: string; demand: number | null; moving_avg: number | null; forecast: number | null }[];
  opportunities: { label: string; location: string; demand_30d: number; live_listings: number; demand_supply_ratio: number }[];
}

export type ChatBlock =
  | { type: "listings"; items: { listing: Listing; reasons: string[]; score: number | null; estimated_cost: number | null }[] }
  | { type: "draft"; listing: Listing; missing: string[]; ready: boolean; insights: DraftInsight[] }
  | { type: "bundle"; bundle: Bundle }
  | { type: "negotiation"; negotiation: Negotiation }
  | { type: "inventory"; overview: { items: InventoryItem[]; total_idle_hours_per_week: number; potential_monthly_revenue: number } }
  | { type: "demand"; demand: DemandData }
  | { type: "enquiries"; items: Enquiry[] }
  | { type: "items"; items: { name: string; quantity: string | null; notes: string | null }[]; uncertain: boolean }
  | { type: "switch_user"; user_id: number; name: string; label: string };

export interface PendingAction {
  id: string;
  type: string;
  summary: string;
  confirm_label: string;
}

export interface ChatResponse {
  session_id: string;
  reply: string;
  blocks: ChatBlock[];
  suggestions: string[];
  pending: PendingAction | null;
  lang?: string;
}

export interface Attachment {
  name: string;
  kind: "image" | "video";
  url?: string; // blob URL, not persisted
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  attachments?: Attachment[];
  blocks?: ChatBlock[];
  suggestions?: string[];
  pending?: PendingAction | null;
  resolved?: boolean;
  error?: boolean;
  /** Set only on the newest assistant reply so it types out; never persisted. */
  fresh?: boolean;
}
