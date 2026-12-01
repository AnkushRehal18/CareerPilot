import { apiClient } from "@/lib/api/client";
import type {
  DiscoverRequest,
  DiscoverResponse,
  EnrichOneRequest,
  EnrichRequest,
  EnrichResponse,
  Job,
  JobListParams,
  JobListResponse,
  JobMatchListParams,
  JobMatchListResponse,
  MatchedJob,
} from "@/types/api";

export async function listJobs(
  params: JobListParams = {},
): Promise<JobListResponse> {
  const { data } = await apiClient.get<JobListResponse>("/api/jobs", {
    params: {
      page: params.page ?? 1,
      page_size: params.page_size ?? 20,
      ...(params.source ? { source: params.source } : {}),
    },
  });
  return data;
}

export async function getJobById(id: number): Promise<Job | null> {
  // Backend has no GET /api/jobs/{id}; resolve from paginated list.
  let page = 1;
  const pageSize = 100;
  while (true) {
    const result = await listJobs({ page, page_size: pageSize });
    const match = result.items.find((job) => job.id === id);
    if (match) return match;
    if (page * pageSize >= result.total || result.items.length === 0) {
      return null;
    }
    page += 1;
  }
}

export async function listJobMatches(
  params: JobMatchListParams = {},
): Promise<JobMatchListResponse> {
  const { data } = await apiClient.get<JobMatchListResponse>(
    "/api/jobs/matches",
    {
      params: {
        page: params.page ?? 1,
        page_size: params.page_size ?? 20,
        ...(params.min_score != null ? { min_score: params.min_score } : {}),
      },
    },
  );
  return data;
}

export async function getMatchedJobById(
  id: number,
): Promise<MatchedJob | null> {
  // Backend has no per-job match endpoint; resolve from ranked match pages.
  let page = 1;
  const pageSize = 100;
  while (true) {
    const result = await listJobMatches({ page, page_size: pageSize });
    if (result.profile_id == null && result.total === 0) {
      return null;
    }
    const match = result.items.find((job) => job.id === id);
    if (match) return match;
    if (page * pageSize >= result.total || result.items.length === 0) {
      return null;
    }
    page += 1;
  }
}

export async function discoverJobs(
  payload: DiscoverRequest,
): Promise<DiscoverResponse> {
  const { data } = await apiClient.post<DiscoverResponse>(
    "/api/jobs/discover",
    payload,
  );
  return data;
}

export async function enrichJob(
  jobId: number,
  payload: EnrichOneRequest = {},
): Promise<Job> {
  const { data } = await apiClient.post<Job>(
    `/api/jobs/${jobId}/enrich`,
    payload,
  );
  return data;
}

export async function enrichJobs(
  payload: EnrichRequest = {},
): Promise<EnrichResponse> {
  const { data } = await apiClient.post<EnrichResponse>(
    "/api/jobs/enrich",
    payload,
  );
  return data;
}
