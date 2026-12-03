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
  salary_period?: string | null;
  job_type: string | null;
  employment_type: string | null;
  workplace_type: string | null;
  skills: string | null;
  required_skills?: string | null;
  preferred_skills?: string | null;
  qualifications: string | null;
  education: string | null;
  experience_min: number | null;
  experience_max: number | null;
  responsibilities?: string | null;
  description_normalized?: string | null;
  source: string;
  is_remote: boolean;
  search_keyword: string | null;
  enrichment_status: string;
  enrichment_attempted: boolean;
  enriched_at: string | null;
  enrichment_error: string | null;
  enrichment_provenance?: string | null;
  enrichment_tiers_used?: string | null;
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
  accepted?: number;
  rejected_wrong_location?: number;
  rejected_missing_location?: number;
  rejected_remote?: number;
}

export interface DiscoverRequest {
  keywords?: string[] | null;
  location?: string | null;
  locations?: string[] | null;
  country?: string | null;
  sources?: string[] | null;
  results_per_keyword?: number | null;
}

export interface DiscoverJob extends Job {
  is_new_in_run?: boolean;
  matched_search_location?: string | null;
}

export interface DiscoverResponse {
  jobs: DiscoverJob[];
  stats: SourceStat[];
  total_fetched: number;
  total_saved: number;
  total_duplicates: number;
  total_filtered: number;
  supported_sources: string[];
  discovery_run_id?: number | null;
  requested_locations?: string[];
  previously_saved_count?: number;
  rejected_wrong_location?: number;
  rejected_missing_location?: number;
  rejected_remote?: number;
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

/** Source of truth: backend/app/schemas/profile.py */

export interface EmploymentEntry {
  job_title: string | null;
  company: string | null;
  start_date: string | null;
  end_date: string | null;
  responsibilities: string[];
  evidence?: string | null;
}

export interface EducationEntry {
  degree: string | null;
  institution: string | null;
  field_of_study: string | null;
  graduation_year: string | null;
  marks: string | null;
  evidence?: string | null;
}

export interface ProjectEntry {
  name: string | null;
  description: string | null;
  technologies: string[];
  evidence?: string | null;
}

export interface CertificationEntry {
  name: string | null;
  issuing_organization: string | null;
  date: string | null;
  evidence?: string | null;
}

export interface SkillsBucket {
  technical_skills: string[];
  programming_languages: string[];
  frameworks: string[];
  databases: string[];
  tools_and_platforms: string[];
  soft_skills: string[];
}

export interface CandidateProfile {
  id: number;
  resume_id: number | null;
  created_at: string;
  updated_at: string;
  full_name: string | null;
  email: string | null;
  phone: string | null;
  location: string | null;
  linkedin_url: string | null;
  github_url: string | null;
  portfolio_url: string | null;
  professional_summary: string | null;
  total_experience_years: number | null;
  current_job_title: string | null;
  previous_job_titles: string[];
  companies: string[];
  employment_history: EmploymentEntry[];
  skills: SkillsBucket;
  education: EducationEntry[];
  projects: ProjectEntry[];
  certifications: CertificationEntry[];
  evidence: Record<string, string>;
}

export type CandidateProfileUpdate = Partial<
  Omit<CandidateProfile, "id" | "resume_id" | "created_at" | "updated_at">
>;

export interface ResumeUploadResponse {
  resume_id: number;
  original_filename: string;
  file_type: string;
  size_bytes: number;
  extraction_status: string;
  extraction_error: string | null;
  profile: CandidateProfile | null;
  message: string;
}

export interface ResumeStatus {
  resume_id: number | null;
  original_filename: string | null;
  file_type: string | null;
  size_bytes: number | null;
  extraction_status: string | null;
  extraction_error: string | null;
  extraction_provider?: string | null;
  extraction_model?: string | null;
  has_extracted_text: boolean;
  created_at: string | null;
  updated_at: string | null;
  message: string | null;
}

/** Source of truth: backend/app/schemas/job.py + job_evaluation.py */

export type MatchLevel = "Excellent" | "Good" | "Moderate" | "Low";

export type MatchRecommendation =
  | "Strong Match"
  | "Potential Match"
  | "Weak Match";

export type EvaluationStatus =
  | "success"
  | "pending"
  | "failed"
  | "insufficient_information"
  | "in_progress";

export type CompatibilityLabel =
  | "Strong"
  | "Good"
  | "Partial"
  | "Weak"
  | "Unknown";

export interface FactorBreakdown {
  factor: string;
  score: number | null;
  configured_weight: number;
  effective_weight: number | null;
  included: boolean;
  unavailable_reason: string | null;
  details: Record<string, unknown> | null;
}

export interface MatchedJob extends Job {
  match_score: number | null;
  match_level: MatchLevel | string | null;
  recommendation: MatchRecommendation | string | null;
  matched_skills: string[];
  missing_skills: string[];
  missing_required_skills: string[];
  missing_preferred_skills: string[];
  transferable_skills: string[];
  relevant_experience: string[];
  strengths: string[];
  concerns: string[];
  score_breakdown: FactorBreakdown[];
  match_reasons: string[];
  improvement_suggestions: string[];
  match_explanation: string | null;
  skill_compatibility: CompatibilityLabel | string | null;
  experience_compatibility: CompatibilityLabel | string | null;
  role_relevance: CompatibilityLabel | string | null;
  application_advice?: string | null;
  experience_flexibility_assessment?: string | null;
  evaluation_status: EvaluationStatus | string | null;
  evaluation_cached: boolean;
  sufficient_information: boolean | null;
  evaluation_error: string | null;
}

export interface JobMatchListParams {
  page?: number;
  page_size?: number;
  min_score?: number | null;
}

export interface JobMatchListResponse {
  items: MatchedJob[];
  total: number;
  page: number;
  page_size: number;
  profile_id: number | null;
  message: string | null;
  evaluation_engine: string;
}
