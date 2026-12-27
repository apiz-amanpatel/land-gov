export type UserRole =
  | "PUBLIC"
  | "RESEARCHER"
  | "POLICYMAKER"
  | "GOVT_OFFICIAL"
  | "INSTITUTE"
  | "INDUSTRY_EXPERT";

export interface TokenResponse {
  access_token: string;
  token_type: string;
  role: UserRole;
}

export type ColorMetric =
  | "land_use"
  | "verification"
  | "dhi"
  | "diversion"
  | "circle_rate"
  | "dispute";

export interface NDVIHistoryPoint {
  year: number;
  ndvi_mean: number;
  land_use_snapshot?: string;
}

export interface UserProfile {
  user_id: string;
  email: string;
  full_name: string;
  role: UserRole;
  is_admin: boolean;
  is_active?: boolean;
  organization?: string | null;
  created_at?: string;
}

export interface CourtCaseBrief {
  case_id?: string;
  case_number: string;
  status: string;
  filing_date?: string | null;
  court_name?: string | null;
}

export interface ParcelProperties {
  parcel_id?: string;
  ulpin: string;
  khasra_number?: string | null;
  label?: string | null;
  state_code: string;
  district: string;
  tehsil?: string | null;
  village: string;
  village_code?: string | null;
  survey_number: string;
  land_use: string;
  land_cover_2016_19?: string | null;
  land_cover_label?: string | null;
  area_hectares: number;
  building_share_2023?: number | null;
  pressure?: number | null;
  owner_count: number;
  cadastral_verified: boolean;
  verification_status?: string;
  data_source?: string;
  is_demo?: boolean;
  badge?: "REAL" | "DEMO";
  ndvi_degradation?: number | null;
  dist_infra_km?: number | null;
  circle_rate_var_pct?: number | null;
  canal_irrigation?: number | null;
  dispute_flag?: boolean;
  pending_cases?: number;
  dhi_score?: number | null;
  diversion_prob?: number | null;
  cases?: CourtCaseBrief[];
  cases_masked?: boolean;
  mask_reason?: string;
}

export interface ParcelFeature {
  type: "Feature";
  geometry: {
    type: "Polygon" | "MultiPolygon";
    coordinates: number[][][] | number[][][][];
  };
  properties: ParcelProperties;
}

export interface ParcelFeatureCollection {
  type: "FeatureCollection";
  features: ParcelFeature[];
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
  probability: number | null;
  missing_fields?: string[];
  terms?: {
    intercept: number;
    ndvi: number;
    proximity: number;
    circle_rate: number;
    irrigation: number;
  };
}

export interface DiversionResult {
  parcels: DiversionParcelResult[];
  disclaimer: string;
}

export interface SimulationQueuedResponse {
  run_id: string;
  model: "DIVERSION" | "DHI" | "POLICY";
  status: "QUEUED" | "RUNNING" | "SUCCEEDED" | "FAILED";
}

export interface SimulationRun {
  run_id: string;
  model: "DIVERSION" | "DHI" | "POLICY";
  status: "QUEUED" | "RUNNING" | "SUCCEEDED" | "FAILED";
  parameters: Record<string, unknown>;
  result: DHIResult | DiversionResult | Record<string, unknown> | null;
  error: string | null;
  created_at: string;
  finished_at: string | null;
}

export type SimulationRunOut = SimulationRun;

export interface SearchHit {
  chunk_id?: string;
  doc_id: string;
  title: string;
  doc_type: string;
  section_ref?: string | null;
  snippet?: string;
  content?: string;
  score: number;
  source?: string | null;
}

export interface SearchResponse {
  query: string;
  answer?: string | null;
  results: SearchHit[];
  hits?: SearchHit[];
  total?: number;
  disclaimer?: string;
}

export interface WorkspaceSummary {
  workspace_id: string;
  name: string;
  description: string | null;
  owner_id: string;
  member_role?: "OWNER" | "EDITOR" | "VIEWER";
  member_count?: number;
  resource_count?: number;
  created_at: string;
}

export interface WorkspaceMember {
  user_id: string;
  email: string;
  full_name: string;
  role: UserRole;
  member_role: "OWNER" | "EDITOR" | "VIEWER";
  joined_at: string;
}

export interface WorkspaceResource {
  resource_id: string;
  resource_type: "DOCUMENT" | "DATASET" | "SIMULATION";
  associated_id: string;
  title?: string;
  added_at: string;
}

export interface WorkspaceComment {
  comment_id: string;
  user_id: string;
  author_name?: string;
  body: string;
  lng?: number | null;
  lat?: number | null;
  created_at: string;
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

export type DrawMode = "none" | "polygon" | "rectangle" | "line" | "measure";

export interface DrawnShape {
  id: string;
  mode: Exclude<DrawMode, "none">;
  coordinates: [number, number][];
  lengthKm?: number;
  areaHectares?: number;
}
