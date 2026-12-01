"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  discoverJobs,
  enrichJob,
  enrichJobs,
  getJobById,
  listJobMatches,
  listJobs,
} from "@/lib/api";
import {
  findMatchedJobInCache,
  seedMatchedJobCache,
} from "@/lib/match-utils";
import type {
  DiscoverRequest,
  EnrichOneRequest,
  EnrichRequest,
  JobListParams,
  JobMatchListParams,
} from "@/types/api";

/** Avoid window-focus refetch storms that would re-trigger Gemini batches. */
const MATCH_QUERY_OPTIONS = {
  staleTime: 60_000,
  refetchOnWindowFocus: false as const,
  refetchOnReconnect: false as const,
};

export function useJobs(params: JobListParams) {
  return useQuery({
    queryKey: ["jobs", params],
    queryFn: () => listJobs(params),
  });
}

export function useJob(id: number) {
  return useQuery({
    queryKey: ["job", id],
    queryFn: () => getJobById(id),
    enabled: Number.isFinite(id) && id > 0,
  });
}

export function useJobMatches(params: JobMatchListParams) {
  const queryClient = useQueryClient();
  return useQuery({
    queryKey: ["job-matches", params],
    queryFn: async () => {
      const data = await listJobMatches(params);
      seedMatchedJobCache(queryClient, data.items);
      return data;
    },
    ...MATCH_QUERY_OPTIONS,
  });
}

/**
 * Resolve match insights from React Query cache only.
 * Does not call /api/jobs/matches (would trigger Gemini evaluations).
 */
export function useJobMatch(id: number) {
  const queryClient = useQueryClient();
  return useQuery({
    queryKey: ["job-match", id],
    queryFn: () => findMatchedJobInCache(queryClient, id),
    enabled: Number.isFinite(id) && id > 0,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    // Re-read cache when remounting after Recommended Jobs seeded entries.
    refetchOnMount: true,
  });
}

export function useDiscoverJobs() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: DiscoverRequest) => discoverJobs(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
      void queryClient.invalidateQueries({ queryKey: ["job-matches"] });
      void queryClient.invalidateQueries({ queryKey: ["job-match"] });
    },
  });
}

export function useEnrichJob(jobId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: EnrichOneRequest = {}) => enrichJob(jobId, payload),
    onSuccess: (job) => {
      queryClient.setQueryData(["job", jobId], job);
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
      // Do not invalidate job-matches here — enriching a posting should not
      // force a new Gemini evaluation batch from the detail page.
    },
  });
}

export function useEnrichJobs() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: EnrichRequest = {}) => enrichJobs(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
  });
}
