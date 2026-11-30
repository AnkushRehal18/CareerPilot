"use client";

import Link from "next/link";

import { Header } from "@/components/layout/header";
import { ResumeUploader } from "@/components/resume/resume-uploader";
import { ErrorState } from "@/components/shared/error-state";
import { LoadingBlock } from "@/components/shared/loading-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { useResumeStatus } from "@/hooks/use-profile";
import { formatBytes } from "@/lib/profile-utils";

export default function ResumePage() {
  const status = useResumeStatus();

  return (
    <>
      <Header
        title="Resume"
        description="Upload a PDF or DOCX to extract a candidate profile"
      />
      <main className="flex-1 space-y-6 px-4 py-6 sm:px-6 lg:px-8">
        <ResumeUploader />

        <Card>
          <CardHeader>
            <CardTitle>Latest processing status</CardTitle>
            <CardDescription>
              From <code className="text-xs">GET /api/resume/status</code>
            </CardDescription>
          </CardHeader>
          <CardContent>
            {status.isLoading ? <LoadingBlock rows={3} /> : null}
            {status.isError ? (
              <ErrorState
                error={status.error}
                title="Could not load resume status"
              />
            ) : null}
            {status.isSuccess && !status.data.resume_id ? (
              <p className="text-sm text-muted-foreground">
                {status.data.message ?? "No resume uploaded yet."}
              </p>
            ) : null}
            {status.isSuccess && status.data.resume_id ? (
              <dl className="grid gap-3 text-sm sm:grid-cols-2">
                <div>
                  <dt className="text-muted-foreground">Filename</dt>
                  <dd className="font-medium">
                    {status.data.original_filename}
                  </dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Type / size</dt>
                  <dd className="font-medium">
                    {status.data.file_type?.toUpperCase()}
                    {status.data.size_bytes != null
                      ? ` · ${formatBytes(status.data.size_bytes)}`
                      : ""}
                  </dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Extraction</dt>
                  <dd>
                    <Badge variant="secondary">
                      {status.data.extraction_status}
                    </Badge>
                  </dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Extracted text</dt>
                  <dd className="font-medium">
                    {status.data.has_extracted_text ? "Stored" : "Not available"}
                  </dd>
                </div>
                {status.data.extraction_error ? (
                  <div className="sm:col-span-2">
                    <dt className="text-muted-foreground">Error</dt>
                    <dd className="text-destructive">
                      {status.data.extraction_error}
                    </dd>
                  </div>
                ) : null}
              </dl>
            ) : null}
            <div className="mt-4">
              <Button variant="outline" asChild>
                <Link href="/profile">Open profile</Link>
              </Button>
            </div>
          </CardContent>
        </Card>
      </main>
    </>
  );
}
