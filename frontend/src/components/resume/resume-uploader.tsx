"use client";

import { useCallback, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  CheckCircle2,
  FileText,
  Loader2,
  Upload,
  XCircle,
} from "lucide-react";

import { ErrorState } from "@/components/shared/error-state";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { useUploadResume } from "@/hooks/use-profile";
import { formatBytes } from "@/lib/profile-utils";
import { cn } from "@/lib/utils";
import type { CandidateProfile, ResumeUploadResponse } from "@/types/api";

const MAX_BYTES = 5 * 1024 * 1024;
const ACCEPTED_EXT = [".pdf", ".docx"];
const ACCEPT_ATTR =
  ".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document";

function isAcceptedFile(file: File): string | null {
  const name = file.name.toLowerCase();
  const okExt = ACCEPTED_EXT.some((ext) => name.endsWith(ext));
  if (!okExt) {
    return "Only PDF and DOCX resumes are accepted.";
  }
  if (file.size <= 0) {
    return "Selected file is empty.";
  }
  if (file.size > MAX_BYTES) {
    return "File exceeds the 5 MB maximum.";
  }
  return null;
}

function fieldPresent(value: unknown): boolean {
  if (value == null) return false;
  if (typeof value === "string") return value.trim().length > 0;
  if (typeof value === "number") return true;
  if (Array.isArray(value)) return value.length > 0;
  return false;
}

function extractionSummary(profile: CandidateProfile) {
  return [
    { label: "Name", ok: fieldPresent(profile.full_name), value: profile.full_name },
    { label: "Email", ok: fieldPresent(profile.email), value: profile.email },
    { label: "Phone", ok: fieldPresent(profile.phone), value: profile.phone },
    {
      label: "Location",
      ok: fieldPresent(profile.location),
      value: profile.location,
    },
    {
      label: "Experience years",
      ok: fieldPresent(profile.total_experience_years),
      value:
        profile.total_experience_years != null
          ? String(profile.total_experience_years)
          : null,
    },
    {
      label: "Current title",
      ok: fieldPresent(profile.current_job_title),
      value: profile.current_job_title,
    },
    {
      label: "Skills",
      ok: Object.values(profile.skills ?? {}).some(
        (list) => Array.isArray(list) && list.length > 0,
      ),
      value: null,
    },
    {
      label: "Employment",
      ok: (profile.employment_history ?? []).length > 0,
      value:
        (profile.employment_history ?? []).length > 0
          ? `${profile.employment_history.length} role(s)`
          : null,
    },
    {
      label: "Education",
      ok: (profile.education ?? []).length > 0,
      value:
        (profile.education ?? []).length > 0
          ? `${profile.education.length} entry(ies)`
          : null,
    },
    {
      label: "Projects",
      ok: (profile.projects ?? []).length > 0,
      value:
        (profile.projects ?? []).length > 0
          ? `${profile.projects.length} project(s)`
          : null,
    },
  ];
}

export function ResumeUploader() {
  const router = useRouter();
  const upload = useUploadResume();
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragOver, setDragOver] = useState(false);
  const [selected, setSelected] = useState<File | null>(null);
  const [localError, setLocalError] = useState<string | null>(null);
  const [progress, setProgress] = useState(0);
  const [result, setResult] = useState<ResumeUploadResponse | null>(null);

  const pickFile = useCallback((file: File | null) => {
    setResult(null);
    setLocalError(null);
    setProgress(0);
    if (!file) {
      setSelected(null);
      return;
    }
    const error = isAcceptedFile(file);
    if (error) {
      setSelected(null);
      setLocalError(error);
      return;
    }
    setSelected(file);
  }, []);

  const onDrop = useCallback(
    (event: React.DragEvent<HTMLDivElement>) => {
      event.preventDefault();
      setDragOver(false);
      const file = event.dataTransfer.files?.[0] ?? null;
      pickFile(file);
    },
    [pickFile],
  );

  async function onUpload() {
    if (!selected || upload.isPending) return;
    setLocalError(null);
    setResult(null);
    setProgress(0);
    try {
      const response = await upload.mutateAsync({
        file: selected,
        onUploadProgress: setProgress,
      });
      setResult(response);
      if (
        response.profile &&
        (response.extraction_status === "success" ||
          response.extraction_status === "partial")
      ) {
        window.setTimeout(() => {
          router.push("/profile?uploaded=1");
        }, 1200);
      }
    } catch {
      // Error surfaced via upload.error / ErrorState
    }
  }

  const busy = upload.isPending;

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>Upload resume</CardTitle>
          <CardDescription>
            PDF or DOCX, up to 5 MB. Files stay private on the local backend —
            they are not published as public URLs.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div
            role="button"
            tabIndex={0}
            aria-label="Resume drop zone"
            onKeyDown={(event) => {
              if (event.key === "Enter" || event.key === " ") {
                event.preventDefault();
                inputRef.current?.click();
              }
            }}
            onDragEnter={(event) => {
              event.preventDefault();
              setDragOver(true);
            }}
            onDragOver={(event) => {
              event.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={(event) => {
              event.preventDefault();
              setDragOver(false);
            }}
            onDrop={onDrop}
            className={cn(
              "flex flex-col items-center justify-center gap-3 rounded-xl border border-dashed px-6 py-12 text-center transition-colors",
              dragOver
                ? "border-primary bg-primary/5"
                : "border-border bg-muted/20",
              busy && "pointer-events-none opacity-60",
            )}
          >
            <Upload className="size-8 text-muted-foreground" />
            <div>
              <p className="text-sm font-medium">
                Drag and drop your resume here
              </p>
              <p className="mt-1 text-xs text-muted-foreground">
                or browse to choose a PDF / DOCX file
              </p>
            </div>
            <Button
              type="button"
              variant="outline"
              disabled={busy}
              onClick={() => inputRef.current?.click()}
            >
              Browse files
            </Button>
            <input
              ref={inputRef}
              type="file"
              accept={ACCEPT_ATTR}
              className="sr-only"
              disabled={busy}
              onChange={(event) => {
                pickFile(event.target.files?.[0] ?? null);
                event.target.value = "";
              }}
            />
          </div>

          {selected ? (
            <div className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-card px-3 py-2.5">
              <FileText className="size-4 text-muted-foreground" />
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium">{selected.name}</p>
                <p className="text-xs text-muted-foreground">
                  {formatBytes(selected.size)}
                </p>
              </div>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                disabled={busy}
                onClick={() => pickFile(null)}
              >
                Clear
              </Button>
              <Button type="button" disabled={busy} onClick={() => void onUpload()}>
                {busy ? (
                  <>
                    <Loader2 className="size-4 animate-spin" />
                    Uploading…
                  </>
                ) : (
                  "Upload & extract"
                )}
              </Button>
            </div>
          ) : null}

          {busy ? (
            <div className="space-y-1.5" aria-live="polite">
              <div className="flex justify-between text-xs text-muted-foreground">
                <span>Uploading and extracting…</span>
                <span>{progress}%</span>
              </div>
              <div className="h-2 overflow-hidden rounded-full bg-muted">
                <div
                  className="h-full bg-primary transition-all"
                  style={{ width: `${Math.max(progress, 8)}%` }}
                />
              </div>
            </div>
          ) : null}

          {localError ? (
            <Alert variant="destructive">
              <XCircle className="size-4" />
              <AlertTitle>Invalid file</AlertTitle>
              <AlertDescription>{localError}</AlertDescription>
            </Alert>
          ) : null}

          {upload.isError ? (
            <ErrorState error={upload.error} title="Upload failed" />
          ) : null}
        </CardContent>
      </Card>

      {result ? (
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center gap-2">
              <CardTitle>Extraction result</CardTitle>
              <Badge
                variant={
                  result.extraction_status === "failed"
                    ? "destructive"
                    : result.extraction_status === "partial"
                      ? "outline"
                      : "secondary"
                }
              >
                {result.extraction_status}
              </Badge>
            </div>
            <CardDescription>{result.message}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {result.extraction_error ? (
              <Alert variant="destructive">
                <XCircle className="size-4" />
                <AlertTitle>Extraction issue</AlertTitle>
                <AlertDescription>{result.extraction_error}</AlertDescription>
              </Alert>
            ) : null}

            {result.profile ? (
              <>
                <Alert>
                  <CheckCircle2 className="size-4" />
                  <AlertTitle>Profile ready</AlertTitle>
                  <AlertDescription>
                    Review extracted fields below. Missing values are labeled
                    explicitly — nothing was invented for empty fields. Redirecting
                    to the profile editor…
                  </AlertDescription>
                </Alert>
                <ul className="grid gap-2 sm:grid-cols-2">
                  {extractionSummary(result.profile).map((item) => (
                    <li
                      key={item.label}
                      className="rounded-lg border border-border px-3 py-2 text-sm"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-muted-foreground">{item.label}</span>
                        <Badge variant={item.ok ? "secondary" : "outline"}>
                          {item.ok ? "Extracted" : "Missing"}
                        </Badge>
                      </div>
                      {item.ok && item.value ? (
                        <p className="mt-1 truncate font-medium">{item.value}</p>
                      ) : null}
                    </li>
                  ))}
                </ul>
                <Button onClick={() => router.push("/profile?uploaded=1")}>
                  Review profile now
                </Button>
              </>
            ) : (
              <p className="text-sm text-muted-foreground">
                No profile was created from this upload. Fix the document and try
                again, or upload a different resume.
              </p>
            )}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
