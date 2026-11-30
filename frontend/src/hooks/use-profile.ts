"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  getProfile,
  getResumeStatus,
  updateProfile,
  uploadResume,
} from "@/lib/api";
import type { CandidateProfileUpdate } from "@/types/api";

export const profileQueryKey = ["profile"] as const;
export const resumeStatusQueryKey = ["resume-status"] as const;

export function useProfile() {
  return useQuery({
    queryKey: profileQueryKey,
    queryFn: getProfile,
  });
}

export function useResumeStatus() {
  return useQuery({
    queryKey: resumeStatusQueryKey,
    queryFn: getResumeStatus,
  });
}

export function useUploadResume() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      file,
      onUploadProgress,
    }: {
      file: File;
      onUploadProgress?: (percent: number) => void;
    }) => uploadResume(file, onUploadProgress),
    onSuccess: (result) => {
      void queryClient.invalidateQueries({ queryKey: resumeStatusQueryKey });
      if (result.profile) {
        queryClient.setQueryData(profileQueryKey, result.profile);
      }
      void queryClient.invalidateQueries({ queryKey: profileQueryKey });
    },
  });
}

export function useUpdateProfile() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: CandidateProfileUpdate) => updateProfile(payload),
    onSuccess: (profile) => {
      queryClient.setQueryData(profileQueryKey, profile);
      void queryClient.invalidateQueries({ queryKey: profileQueryKey });
      void queryClient.invalidateQueries({ queryKey: resumeStatusQueryKey });
    },
  });
}
