import axios from "axios";

import { ApiError } from "@/lib/api/errors";

const baseURL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ||
  "http://127.0.0.1:8010";

export const apiClient = axios.create({
  baseURL,
  headers: {
    "Content-Type": "application/json",
    Accept: "application/json",
  },
  timeout: 120_000,
});

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (axios.isAxiosError(error)) {
      if (error.code === "ECONNABORTED") {
        return Promise.reject(
          new ApiError("Request timed out. The backend may still be working."),
        );
      }
      if (!error.response) {
        return Promise.reject(
          new ApiError(
            `Cannot reach API at ${baseURL}. Is the backend running?`,
          ),
        );
      }
      const detail = error.response.data?.detail;
      const message =
        typeof detail === "string"
          ? detail
          : `Request failed with status ${error.response.status}`;
      return Promise.reject(
        new ApiError(message, error.response.status, error.response.data),
      );
    }
    return Promise.reject(error);
  },
);

export function getApiBaseUrl(): string {
  return baseURL;
}
