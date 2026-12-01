"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  discoverJobs,
  enrichJob,
  enrichJobs,
  getJobById,
  getMatchedJobById,
  listJobMatches,
  listJobs,
} from "@/lib/api";
import type {
  DiscoverRequest,
  EnrichOneRequest,
  EnrichRequest,
  JobListParams,
  JobMatchListParams,
} from "@/types/api";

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
  return useQuery({
    queryKey: ["job-matches", params],
    queryFn: () => listJobMatches(params),
  });
}

export function useJobMatch(id: number) {
  return useQuery({
    queryKey: ["job-match", id],
    queryFn: () => getMatchedJobById(id),
    enabled: Number.isFinite(id) && id > 0,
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
      void queryClient.invalidateQueries({ queryKey: ["job-matches"] });
      void queryClient.invalidateQueries({ queryKey: ["job-match", jobId] });
    },
  });
}

export function useEnrichJobs() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: EnrichRequest = {}) => enrichJobs(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
      void queryClient.invalidateQueries({ queryKey: ["job-matches"] });
      void queryClient.invalidateQueries({ queryKey: ["job-match"] });
    },
  });
}
