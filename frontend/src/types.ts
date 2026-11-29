export interface Media {
  id: number;
  type: "image" | "video";
  url: string;
  thumbnail_url: string | null;
  duration_seconds: number | null;
  is_sample: boolean;
  analysis: {
    description: string | null;
    detected_objects: string[];
    confidence: string | null;
    simulated: boolean | null;
    source: string | null;
  } | null;
}

export interface Listing {
  id: number;
  resource_id: number;
  published: boolean;
  name: string;
  category: string;
  category_label: string;
  description: string;
  city: string;
  location: string | null;
  capacity: string | null;
  price_amount: number | null;
  price_unit: string;
  daily_rate: number | null;
  min_price?: number | null;
  availability: { days?: number[]; start?: string; end?: string };
  availability_text: string;
  visual_summary: string | null;
  equipment: string[];
  facilities: string[];
  access_conditions: string | null;
  contact_preferences: string | null;
  media: Media[];
  owner: { id: number; name: string; location: string | null; phone?: string | null };
  is_owner: boolean;
}

export interface User {
  id: number;
  name: string;
  email: string;
  user_type: string;
  location: string | null;
}

export interface Requirement {
  intent: string | null;
  title: string | null;
  budget: number | null;
  location: string | null;
  categories: string[];
  category_labels: string[];
  source: string;
}

export interface SearchResult {
  score: number;
  reasons: string[];
  estimated_cost: number | null;
  listing: Listing;
}

export interface BundleItem {
  id: number;
  requirement: string;
  requirement_label: string;
  estimated_price: number;
  availability_status: string;
  enquiry_id: number | null;
  enquiry_status: string | null;
  match: { score: number; reasons: string[] } | null;
  listing: Listing;
}

export interface Bundle {
  id: number;
  title: string;
  budget: number | null;
  period_days: number;
  estimated_total: number;
  feasibility_score: number;
  status: string;
  details: {
    gaps: string[];
    overlap_hours: number | null;
    max_distance_km: number | null;
    budget_difference: number | null;
    notes: string[];
  };
  items: BundleItem[];
  requirement?: Requirement;
}

export interface Enquiry {
  id: number;
  listing_id: number;
  listing_name: string;
  buyer: { id: number; name: string; phone?: string | null };
  seller: { id: number; name: string };
  requirement: string;
  proposed_price: number | null;
  bundle_id: number | null;
  status: string;
  role: "buyer" | "seller";
  created_at: string;
}

export interface Negotiation {
  id: number;
  enquiry_id: number;
  listing_id: number;
  listing_name: string;
  role: "buyer" | "seller";
  buyer: { id: number; name: string };
  seller: { id: number; name: string };
  status: string;
  round_count: number;
  max_rounds: number;
  period_days: number;
  asking_price: number;
  proposed_price: number | null;
  buyer_maximum: number | null;
  seller_minimum: number | null;
  bounds_visible_for_demo: boolean;
  approvals: { buyer?: boolean; seller?: boolean };
  binding: boolean;
  notice: string;
  offers: { id: number; by: "buyer" | "seller"; amount: number; message: string; status: string }[];
}

export interface DraftResponse {
  fields: Record<string, unknown>;
  field_sources: Record<string, string>;
  missing_fields: string[];
  follow_up_questions: string[];
  visual_summary: string | null;
  engine: string | null;
  media_analysis_available: boolean;
  media_insights: { media_id: number; type: string; description?: string; detected_objects?: string[]; confidence?: string; simulated?: boolean; source?: string; questions?: string[] }[];
  ai: { enabled: boolean };
}
