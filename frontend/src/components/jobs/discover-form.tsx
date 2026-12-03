"use client";

import { useState } from "react";
import Link from "next/link";
import { Loader2 } from "lucide-react";

import { ErrorState } from "@/components/shared/error-state";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useDiscoverJobs } from "@/hooks/use-jobs";
import type { DiscoverResponse, JobSource } from "@/types/api";

const SOURCE_OPTIONS: JobSource[] = [
  "indeed",
  "linkedin",
  "glassdoor",
  "google",
  "naukri",
];

export function DiscoverForm() {
  const discover = useDiscoverJobs();
  const [keywordsText, setKeywordsText] = useState(
    "fullstack developer\nAI engineer\npython developer",
  );
  const [location, setLocation] = useState("Mohali, India");
  const [sources, setSources] = useState<JobSource[]>([
    "indeed",
    "glassdoor",
  ]);
  const [resultsPerKeyword, setResultsPerKeyword] = useState(5);
  const [result, setResult] = useState<DiscoverResponse | null>(null);

  function toggleSource(source: JobSource, checked: boolean) {
    setSources((current) =>
      checked
        ? [...current, source]
        : current.filter((item) => item !== source),
    );
  }

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    const keywords = keywordsText
      .split(/[\n,]+/)
      .map((item) => item.trim())
      .filter(Boolean);

    const response = await discover.mutateAsync({
      keywords: keywords.length ? keywords : null,
      location: location.trim() || null,
      sources: sources.length ? sources : null,
      results_per_keyword: resultsPerKeyword,
    });
    setResult(response);
  }

  const requested =
    result?.requested_locations?.join(", ") || location.trim() || "—";
  const rejectedWrong = result?.rejected_wrong_location ?? 0;
  const rejectedMissing = result?.rejected_missing_location ?? 0;
  const rejectedRemote = result?.rejected_remote ?? 0;
  const previouslySaved = result?.previously_saved_count ?? 0;

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>Run discovery</CardTitle>
          <CardDescription>
            Searches each keyword against the selected boards. Cities are never
            combined — enter one location at a time. Results are filtered to the
            requested city before saving.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={onSubmit} className="space-y-5">
            <div className="space-y-2">
              <Label htmlFor="keywords">Keywords</Label>
              <Textarea
                id="keywords"
                rows={5}
                value={keywordsText}
                onChange={(e) => setKeywordsText(e.target.value)}
                placeholder={"One keyword per line"}
              />
              <p className="text-xs text-muted-foreground">
                Separate with new lines or commas.
              </p>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="location">Location</Label>
                <Input
                  id="location"
                  value={location}
                  onChange={(e) => setLocation(e.target.value)}
                  placeholder="Mohali, India"
                />
                <p className="text-xs text-muted-foreground">
                  Use &quot;Remote&quot; only when you want remote roles. City
                  searches reject remote and other cities.
                </p>
              </div>
              <div className="space-y-2">
                <Label htmlFor="results">Results per keyword</Label>
                <Input
                  id="results"
                  type="number"
                  min={1}
                  max={50}
                  value={resultsPerKeyword}
                  onChange={(e) =>
                    setResultsPerKeyword(Number(e.target.value) || 1)
                  }
                />
              </div>
            </div>

            <div className="space-y-2">
              <Label>Sources</Label>
              <div className="flex flex-wrap gap-4">
                {SOURCE_OPTIONS.map((source) => (
                  <label
                    key={source}
                    className="flex items-center gap-2 text-sm capitalize"
                  >
                    <Checkbox
                      checked={sources.includes(source)}
                      onCheckedChange={(checked) =>
                        toggleSource(source, Boolean(checked))
                      }
                    />
                    {source}
                    {source === "google" ? (
                      <span className="normal-case text-xs text-muted-foreground">
                        (unavailable)
                      </span>
                    ) : null}
                  </label>
                ))}
              </div>
              <p className="text-xs text-muted-foreground">
                Google Jobs is currently unavailable: Google serves a
                JavaScript-only results page that JobSpy cannot scrape over
                plain HTTP.
              </p>
            </div>

            <Button type="submit" disabled={discover.isPending || sources.length === 0}>
              {discover.isPending ? (
                <>
                  <Loader2 className="size-4 animate-spin" />
                  Discovering…
                </>
              ) : (
                "Start discovery"
              )}
            </Button>
          </form>

          {discover.isError ? (
            <div className="mt-4">
              <ErrorState error={discover.error} title="Discovery failed" />
            </div>
          ) : null}
        </CardContent>
      </Card>

      {result ? (
        <Card>
          <CardHeader>
            <CardTitle>Discovery run results</CardTitle>
            <CardDescription>
              Run #{result.discovery_run_id ?? "—"} for{" "}
              <span className="font-medium text-foreground">{requested}</span>.
              These rows are from this run only — not the full saved catalog.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <StatChip label="Fetched" value={result.total_fetched} />
              <StatChip label="Newly saved" value={result.total_saved} />
              <StatChip
                label="Previously saved"
                value={previouslySaved}
              />
              <StatChip label="Filtered total" value={result.total_filtered} />
              <StatChip
                label="Rejected wrong city"
                value={rejectedWrong}
              />
              <StatChip
                label="Rejected missing location"
                value={rejectedMissing}
              />
              <StatChip
                label="Rejected remote"
                value={rejectedRemote}
              />
              <StatChip
                label="In this run"
                value={result.jobs.length}
              />
            </div>

            <div className="overflow-hidden rounded-xl border border-border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Source</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead>Fetched</TableHead>
                    <TableHead>Accepted</TableHead>
                    <TableHead>Saved</TableHead>
                    <TableHead>Duplicates</TableHead>
                    <TableHead>Wrong city</TableHead>
                    <TableHead>Missing</TableHead>
                    <TableHead>Remote</TableHead>
                    <TableHead>Errors</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {result.stats.map((stat) => (
                    <TableRow key={stat.source}>
                      <TableCell className="capitalize">{stat.source}</TableCell>
                      <TableCell>{stat.status}</TableCell>
                      <TableCell>{stat.fetched}</TableCell>
                      <TableCell>{stat.accepted ?? "—"}</TableCell>
                      <TableCell>{stat.saved}</TableCell>
                      <TableCell>{stat.duplicates}</TableCell>
                      <TableCell>
                        {stat.rejected_wrong_location ?? 0}
                      </TableCell>
                      <TableCell>
                        {stat.rejected_missing_location ?? 0}
                      </TableCell>
                      <TableCell>{stat.rejected_remote ?? 0}</TableCell>
                      <TableCell>{stat.errors}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>

            {result.stats.some((stat) => stat.message) ? (
              <div className="space-y-2">
                {result.stats
                  .filter((stat) => stat.message)
                  .map((stat) => (
                    <p
                      key={`${stat.source}-msg`}
                      className="text-sm text-muted-foreground"
                    >
                      <span className="font-medium capitalize text-foreground">
                        {stat.source}:
                      </span>{" "}
                      {stat.message}
                    </p>
                  ))}
              </div>
            ) : null}

            {result.jobs.length > 0 ? (
              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-medium text-foreground">
                    Jobs in this discovery run
                  </h3>
                  <p className="text-xs text-muted-foreground">
                    New vs previously saved is labeled per row. The{" "}
                    <Link
                      href="/jobs"
                      className="underline underline-offset-2"
                    >
                      Jobs catalog
                    </Link>{" "}
                    still lists every saved posting across all searches.
                  </p>
                </div>
                <div className="overflow-hidden rounded-xl border border-border">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Status</TableHead>
                        <TableHead>Title</TableHead>
                        <TableHead>Company</TableHead>
                        <TableHead>Actual location</TableHead>
                        <TableHead>Matched search</TableHead>
                        <TableHead>Source</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {result.jobs.map((job) => (
                        <TableRow key={`${job.id}-${job.source}`}>
                          <TableCell>
                            {job.is_new_in_run === false ? (
                              <Badge variant="outline">Previously saved</Badge>
                            ) : (
                              <Badge>New</Badge>
                            )}
                          </TableCell>
                          <TableCell>
                            <Link
                              href={`/jobs/${job.id}`}
                              className="font-medium underline-offset-2 hover:underline"
                            >
                              {job.title}
                            </Link>
                          </TableCell>
                          <TableCell>{job.company}</TableCell>
                          <TableCell>{job.location ?? "—"}</TableCell>
                          <TableCell>
                            {job.matched_search_location ?? requested}
                          </TableCell>
                          <TableCell className="capitalize">
                            {job.source}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">
                No jobs were accepted for this run. Wrong-city, missing-location,
                remote, duplicate, or source errors may explain the totals above.
              </p>
            )}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}

function StatChip({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-lg border border-border px-3 py-2">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="text-lg font-semibold tabular-nums text-foreground">
        {value}
      </p>
    </div>
  );
}
