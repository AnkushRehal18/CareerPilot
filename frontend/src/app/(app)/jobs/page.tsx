"use client";

import { useMemo, useState } from "react";

import { Header } from "@/components/layout/header";
import { JobsTable } from "@/components/jobs/jobs-table";
import { EmptyState } from "@/components/shared/empty-state";
import { ErrorState } from "@/components/shared/error-state";
import { LoadingBlock } from "@/components/shared/loading-state";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useJobs } from "@/hooks/use-jobs";

const SOURCES = [
  "all",
  "indeed",
  "linkedin",
  "glassdoor",
  "google",
  "naukri",
] as const;
const ENRICHMENT = [
  "all",
  "pending",
  "success",
  "partial",
  "failed",
] as const;

export default function JobsPage() {
  const [page, setPage] = useState(1);
  const [source, setSource] = useState<(typeof SOURCES)[number]>("all");
  const [keyword, setKeyword] = useState("");
  const [locationFilter, setLocationFilter] = useState("");
  const [enrichment, setEnrichment] =
    useState<(typeof ENRICHMENT)[number]>("all");

  const query = useJobs({
    page,
    page_size: 20,
    source: source === "all" ? null : source,
  });

  const filtered = useMemo(() => {
    const items = query.data?.items ?? [];
    const q = keyword.trim().toLowerCase();
    const loc = locationFilter.trim().toLowerCase();
    return items.filter((job) => {
      if (q) {
        const haystack = `${job.title} ${job.company} ${job.search_keyword ?? ""}`.toLowerCase();
        if (!haystack.includes(q)) return false;
      }
      if (loc) {
        if (!(job.location ?? "").toLowerCase().includes(loc)) return false;
      }
      if (enrichment !== "all") {
        if ((job.enrichment_status || "pending") !== enrichment) return false;
      }
      return true;
    });
  }, [query.data?.items, keyword, locationFilter, enrichment]);

  const total = query.data?.total ?? 0;
  const pageSize = query.data?.page_size ?? 20;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <>
      <Header
        title="Jobs"
        description="Full saved catalog across all discovery runs. Use Discover for a city-scoped search; this page is not limited to the latest search."
      />
      <main className="flex-1 space-y-6 px-4 py-6 sm:px-6 lg:px-8">
        <div className="grid gap-3 rounded-xl border border-border bg-card p-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="space-y-1.5">
            <Label htmlFor="keyword">Search</Label>
            <Input
              id="keyword"
              placeholder="Title, company, keyword"
              value={keyword}
              onChange={(e) => setKeyword(e.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label>Source</Label>
            <Select
              value={source}
              onValueChange={(value) => {
                setSource(value as (typeof SOURCES)[number]);
                setPage(1);
              }}
            >
              <SelectTrigger className="w-full">
                <SelectValue placeholder="Source" />
              </SelectTrigger>
              <SelectContent>
                {SOURCES.map((item) => (
                  <SelectItem key={item} value={item} className="capitalize">
                    {item}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="location">Location</Label>
            <Input
              id="location"
              placeholder="Filter location"
              value={locationFilter}
              onChange={(e) => setLocationFilter(e.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label>Enrichment</Label>
            <Select
              value={enrichment}
              onValueChange={(value) =>
                setEnrichment(value as (typeof ENRICHMENT)[number])
              }
            >
              <SelectTrigger className="w-full">
                <SelectValue placeholder="Enrichment" />
              </SelectTrigger>
              <SelectContent>
                {ENRICHMENT.map((item) => (
                  <SelectItem key={item} value={item} className="capitalize">
                    {item}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </div>

        <div className="flex items-center justify-between gap-3">
          <p className="text-sm text-muted-foreground">
            Showing {filtered.length} on this page · {total} total saved
          </p>
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={page <= 1 || query.isFetching}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              Previous
            </Button>
            <span className="text-sm tabular-nums text-muted-foreground">
              {page} / {totalPages}
            </span>
            <Button
              variant="outline"
              size="sm"
              disabled={page >= totalPages || query.isFetching}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </Button>
          </div>
        </div>

        {query.isLoading ? <LoadingBlock rows={6} /> : null}
        {query.isError ? (
          <ErrorState error={query.error} title="Could not load jobs" />
        ) : null}
        {query.isSuccess && filtered.length === 0 ? (
          <EmptyState
            title="No jobs match these filters"
            description="Try clearing search/location filters or run a new discovery."
          />
        ) : null}
        {query.isSuccess && filtered.length > 0 ? (
          <JobsTable jobs={filtered} />
        ) : null}
      </main>
    </>
  );
}
