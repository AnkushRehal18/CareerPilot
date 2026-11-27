"use client";

import { Header } from "@/components/layout/header";
import { ErrorState } from "@/components/shared/error-state";
import { LoadingBlock } from "@/components/shared/loading-state";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { useHealth } from "@/hooks/use-health";
import { getApiBaseUrl } from "@/lib/api";

export default function SettingsPage() {
  const health = useHealth();

  return (
    <>
      <Header
        title="Settings"
        description="Frontend configuration and backend connectivity"
      />
      <main className="flex-1 space-y-6 px-4 py-6 sm:px-6 lg:px-8">
        <Card>
          <CardHeader>
            <CardTitle>API connection</CardTitle>
            <CardDescription>
              Configured through NEXT_PUBLIC_API_BASE_URL
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <div className="flex flex-col gap-1 sm:flex-row sm:justify-between">
              <span className="text-muted-foreground">Base URL</span>
              <code className="rounded bg-muted px-2 py-0.5 font-mono text-xs">
                {getApiBaseUrl()}
              </code>
            </div>
            {health.isLoading ? <LoadingBlock rows={2} /> : null}
            {health.isError ? (
              <ErrorState error={health.error} title="Health check failed" />
            ) : null}
            {health.data ? (
              <dl className="grid gap-3 sm:grid-cols-2">
                <div>
                  <dt className="text-muted-foreground">Status</dt>
                  <dd className="font-medium">{health.data.status}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">App</dt>
                  <dd className="font-medium">{health.data.app}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Version</dt>
                  <dd className="font-medium">{health.data.version}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Environment</dt>
                  <dd className="font-medium">{health.data.environment}</dd>
                </div>
              </dl>
            ) : null}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Notes</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm text-muted-foreground">
            <p>
              Discovery keywords and default locations live in the backend{" "}
              <code className="rounded bg-muted px-1.5 py-0.5 text-xs">
                searches.yaml
              </code>
              .
            </p>
            <p>
              Location and enrichment filters on the Jobs page are applied in
              the browser. Source filtering uses the backend{" "}
              <code className="rounded bg-muted px-1.5 py-0.5 text-xs">
                source
              </code>{" "}
              query parameter.
            </p>
            <p>
              There is no single-job GET endpoint yet; the detail page resolves
              a job from the paginated list API.
            </p>
          </CardContent>
        </Card>
      </main>
    </>
  );
}
