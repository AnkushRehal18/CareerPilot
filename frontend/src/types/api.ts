/**
 * TypeScript interfaces matching CareerPilot FastAPI schemas.
 * Source of truth: backend/app/schemas/job.py and health.py
 */

export interface Job {
  id: number;
  title: string;
  company: string;
  location: string | null;
  job_url: string;
  apply_url: string | null;
  description: string | null;
  salary: string | null;
  salary_min: number | null;
  salary_max: number | null;
  salary_currency: string | null;
  job_type: string | null;
  employment_type: string | null;
  workplace_type: string | null;
  skills: string | null;
  qualifications: string | null;
  education: string | null;
  experience_min: number | null;
  experience_max: number | null;
  source: string;
  is_remote: boolean;
  search_keyword: string | null;
  enrichment_status: string;
  enrichment_attempted: boolean;
  enriched_at: string | null;
  enrichment_error: string | null;
  created_at: string;
}

export interface SourceStat {
  source: string;
  status: string;
  fetched: number;
  saved: number;
  duplicates: number;
  filtered: number;
  empty: number;
  errors: number;
  message: string | null;
}

export interface DiscoverRequest {
  keywords?: string[] | null;
  location?: string | null;
  locations?: string[] | null;
  country?: string | null;
  sources?: string[] | null;
  results_per_keyword?: number | null;
}

export interface DiscoverResponse {
  jobs: Job[];
  stats: SourceStat[];
  total_fetched: number;
  total_saved: number;
  total_duplicates: number;
  total_filtered: number;
  supported_sources: string[];
}

export interface JobListResponse {
  items: Job[];
  total: number;
  page: number;
  page_size: number;
}

export interface JobListParams {
  page?: number;
  page_size?: number;
  source?: string | null;
}

export interface EnrichRequest {
  limit?: number;
  force?: boolean;
}

export interface EnrichOneRequest {
  force?: boolean;
}

export interface EnrichResponse {
  jobs: Job[];
  total: number;
  succeeded: number;
  failed: number;
  skipped: number;
}

export interface HealthResponse {
  status: string;
  app: string;
  version: string;
  environment: string;
}

export type JobSource =
  | "indeed"
  | "linkedin"
  | "glassdoor"
  | "google"
  | "naukri";
