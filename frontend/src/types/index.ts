// VitaLens shared TypeScript interfaces.
// NO `any` types allowed anywhere in this project.

export type SubscriptionTier = 'free' | 'paid';
export type ScanStatus = 'processing' | 'complete' | 'failed';
export type PortionMultiplier = 0.5 | 1 | 1.5 | 2;

export interface User {
  id: number;
  email: string;
  full_name: string | null;
  is_active: boolean;
  is_verified: boolean;
  oauth_provider: string | null;
  created_at: string;
}

export interface Consent {
  id: number;
  user_id: number;
  data_processing_opt_in: boolean;
  model_training_opt_in: boolean;
  consent_version: string;
  granted_at: string | null;
  revoked_at: string | null;
}

export interface Subscription {
  id: number;
  user_id: number;
  tier: SubscriptionTier;
  stripe_customer_id: string | null;
  stripe_subscription_id: string | null;
  status: string;
  current_period_end: string | null;
  created_at: string;
}

export interface FoodItem {
  id: number;
  scan_id: number;
  name: string;
  fdc_id: number | null;
  base_calories: number;
  base_protein: number;
  base_carbs: number;
  base_fat: number;
  estimated_portion: number;
  portion_multiplier: PortionMultiplier;
  was_corrected: boolean;
}

// Raw vision-LLM JSON is preserved for the moat/audit trail.
// Shape is provider-defined, so we model it as an unknown-valued record
// (never `any`) and narrow at the call site.
export type RawLlmResponse = Record<string, unknown>;

export interface Scan {
  id: number;
  user_id: number;
  image_url: string;
  vision_model: string;
  raw_llm_response: RawLlmResponse;
  status: ScanStatus;
  total_calories: number;
  total_protein: number;
  total_carbs: number;
  total_fat: number;
  created_at: string;
  food_items: FoodItem[];
}

export interface DailyLog {
  id: number;
  user_id: number;
  log_date: string;
  total_calories: number;
  total_protein: number;
  total_carbs: number;
  total_fat: number;
  scan_count: number;
}

// Lightweight scan summary surfaced inside a diary day (no food-item detail).
export interface ScanSummary {
  id: number;
  image_url: string | null;
  status: ScanStatus;
  total_calories: number;
  total_protein: number;
  total_carbs: number;
  total_fat: number;
  created_at: string;
}

// A single diary day: the aggregated DailyLog plus that day's scans.
// `GET /api/diary` (today) and `GET /api/diary/{date}` return this shape.
export interface DiaryDay {
  log_date: string;
  total_calories: number;
  total_protein: number;
  total_carbs: number;
  total_fat: number;
  scan_count: number;
  scans: ScanSummary[];
}

// Per-day aggregate without scans, used by the range/trend endpoint.
export interface DiaryDaySummary {
  log_date: string;
  total_calories: number;
  total_protein: number;
  total_carbs: number;
  total_fat: number;
  scan_count: number;
}

export interface AuthTokens {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export interface ScanQuota {
  tier: SubscriptionTier;
  used_today: number;
  daily_cap: number | null; // null = unlimited (paid)
  remaining: number | null; // null = unlimited (paid)
  unlimited: boolean;
}

// `GET /api/scans`
export interface ScanPage {
  items: Scan[];
  total: number;
  skip: number;
  limit: number;
}

// `GET /api/diary/range`
export interface DiaryRange {
  start: string;
  end: string;
  days: DiaryDay[];
}
