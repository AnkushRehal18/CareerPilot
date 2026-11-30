import { apiClient } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import type {
  CandidateProfile,
  CandidateProfileUpdate,
  ResumeStatus,
  ResumeUploadResponse,
} from "@/types/api";

/**
 * Upload a resume as multipart FormData.
 * Do not set a custom multipart Content-Type — axios/browser must supply the boundary.
 */
export async function uploadResume(
  file: File,
  onUploadProgress?: (percent: number) => void,
): Promise<ResumeUploadResponse> {
  const form = new FormData();
  form.append("file", file);

  const { data } = await apiClient.post<ResumeUploadResponse>(
    "/api/resume/upload",
    form,
    {
      // Drop default application/json. Never set multipart Content-Type
      // yourself — the XHR/fetch layer must attach the boundary.
      transformRequest: [
        (body, headers) => {
          if (body instanceof FormData) {
            if (headers && typeof headers === "object") {
              delete (headers as Record<string, unknown>)["Content-Type"];
            }
          }
          return body;
        },
      ],
      onUploadProgress: (event) => {
        if (!onUploadProgress || !event.total) return;
        onUploadProgress(Math.round((event.loaded / event.total) * 100));
      },
    },
  );
  return data;
}

export async function getResumeStatus(): Promise<ResumeStatus> {
  const { data } = await apiClient.get<ResumeStatus>("/api/resume/status");
  return data;
}

export async function getProfile(): Promise<CandidateProfile | null> {
  try {
    const { data } = await apiClient.get<CandidateProfile>("/api/profile");
    return data;
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      return null;
    }
    throw error;
  }
}

export async function updateProfile(
  payload: CandidateProfileUpdate,
): Promise<CandidateProfile> {
  const { data } = await apiClient.put<CandidateProfile>(
    "/api/profile",
    payload,
  );
  return data;
}
