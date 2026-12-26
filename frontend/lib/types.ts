export type UserRole =
  | "PUBLIC"
  | "RESEARCHER"
  | "POLICYMAKER"
  | "GOVT_OFFICIAL"
  | "INSTITUTE"
  | "INDUSTRY_EXPERT";

export interface UserProfile {
  user_id: string;
  email: string;
  full_name: string;
  role: UserRole;
  is_admin: boolean;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  role: UserRole;
}

export interface CourtCaseBrief {
  case_number: string;
  status: string;
}

export interface ParcelProperties {
  ulpin: string;
  label?: string | null;
  state_code: string;
  district: string;
  village: string;
  survey_number: string;
  land_use: string;
  area_hectares: number;
  owner_count: number;
  cadastral_verified: boolean;
  dispute_flag?: boolean;
  pending_cases?: number;
  cases?: CourtCaseBrief[];
}

export interface ParcelFeature {
  type: "Feature";
  geometry: {
    type: "Polygon";
    coordinates: number[][][];
  };
  properties: ParcelProperties;
}

export interface ParcelFeatureCollection {
  type: "FeatureCollection";
  features: ParcelFeature[];
}

export interface SimulationQueuedResponse {
  run_id: string;
  status: string;
}

export interface DHIParcelResult {
  ulpin: string;
  score: number;
  factors: {
    litigation: number;
    unverified: number;
    fragmentation: number;
  };
}

export interface DHIResult {
  total: number;
  mean_per_parcel: number;
  parcels: DHIParcelResult[];
  disclaimer: string;
}

export interface DiversionParcelResult {
  ulpin: string;
  status?: string;
  missing_fields?: string[];
  probability: number | null;
  terms: {
    intercept: number;
    ndvi: number;
    proximity: number;
    circle_rate: number;
    irrigation: number;
  } | null;
}

export interface DiversionResult {
  parcels: DiversionParcelResult[];
  disclaimer: string;
}

export interface SimulationRunOut {
  run_id: string;
  model: "DHI" | "DIVERSION";
  status: "QUEUED" | "RUNNING" | "SUCCEEDED" | "FAILED";
  parameters: Record<string, unknown>;
  result: DHIResult | DiversionResult | null;
  error: string | null;
  created_at: string;
  finished_at: string | null;
}

export interface SearchResultItem {
  doc_id: string;
  chunk_id: string;
  title: string;
  section_ref: string | null;
  content: string;
  vector_rank: number | null;
  bm25_rank: number | null;
  score: number;
}

export interface SearchResponse {
  query: string;
  answer: string | null;
  results: SearchResultItem[];
}

export interface LandUseStat {
  land_use: string;
  count: number;
  area_hectares: number;
}

export interface CategoryCount {
  name: string;
  count: number;
}

export interface DashboardSummary {
  parcels: number;
  pending_cases: number | null;
  documents: number;
  runs_by_me: number;
  total_area_hectares: number;
  land_use_breakdown: LandUseStat[];
  dispute_breakdown: CategoryCount[];
  verification_breakdown: CategoryCount[];
}
