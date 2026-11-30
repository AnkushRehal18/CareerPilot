"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { FileUp } from "lucide-react";

import { Header } from "@/components/layout/header";
import { ProfileForm } from "@/components/profile/profile-form";
import { EmptyState } from "@/components/shared/empty-state";
import { ErrorState } from "@/components/shared/error-state";
import { LoadingBlock } from "@/components/shared/loading-state";
import { Button } from "@/components/ui/button";
import { useProfile } from "@/hooks/use-profile";

function ProfilePageContent() {
  const searchParams = useSearchParams();
  const uploaded = searchParams.get("uploaded") === "1";
  const profileQuery = useProfile();

  return (
    <>
      <Header
        title="Candidate profile"
        description="Review and correct extracted resume fields"
      />
      <main className="flex-1 space-y-6 px-4 py-6 sm:px-6 lg:px-8">
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" asChild>
            <Link href="/resume">
              <FileUp className="size-4" />
              Upload another resume
            </Link>
          </Button>
        </div>

        {profileQuery.isLoading ? <LoadingBlock rows={8} /> : null}
        {profileQuery.isError ? (
          <ErrorState
            error={profileQuery.error}
            title="Could not load profile"
          />
        ) : null}
        {profileQuery.isSuccess && profileQuery.data == null ? (
          <EmptyState
            title="No candidate profile yet"
            description="Upload a PDF or DOCX resume to extract a structured profile you can edit."
          />
        ) : null}
        {profileQuery.isSuccess && profileQuery.data == null ? (
          <Button asChild>
            <Link href="/resume">Upload resume</Link>
          </Button>
        ) : null}
        {profileQuery.data ? (
          <ProfileForm
            key={`${profileQuery.data.id}-${profileQuery.data.updated_at}`}
            profile={profileQuery.data}
            showUploadNotice={uploaded}
          />
        ) : null}
      </main>
    </>
  );
}

export default function ProfilePage() {
  return (
    <Suspense fallback={<LoadingBlock rows={8} />}>
      <ProfilePageContent />
    </Suspense>
  );
}
