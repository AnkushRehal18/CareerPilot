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
  const [location, setLocation] = useState("Bangalore, India");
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

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>Run discovery</CardTitle>
          <CardDescription>
            Searches each keyword against the selected boards. Cities are never
            combined — enter one location at a time.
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
                  placeholder="Bangalore, India"
                />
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
            <CardTitle>Discovery results</CardTitle>
            <CardDescription>
              Fetched {result.total_fetched} · Saved {result.total_saved} ·
              Duplicates {result.total_duplicates} · Filtered{" "}
              {result.total_filtered}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="overflow-hidden rounded-xl border border-border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Source</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead>Fetched</TableHead>
                    <TableHead>Saved</TableHead>
                    <TableHead>Duplicates</TableHead>
                    <TableHead>Filtered</TableHead>
                    <TableHead>Empty</TableHead>
                    <TableHead>Errors</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {result.stats.map((stat) => (
                    <TableRow key={stat.source}>
                      <TableCell className="capitalize">{stat.source}</TableCell>
                      <TableCell>{stat.status}</TableCell>
                      <TableCell>{stat.fetched}</TableCell>
                      <TableCell>{stat.saved}</TableCell>
                      <TableCell>{stat.duplicates}</TableCell>
                      <TableCell>{stat.filtered}</TableCell>
                      <TableCell>{stat.empty}</TableCell>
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
              <p className="text-sm text-muted-foreground">
                {result.jobs.length} newly saved job
                {result.jobs.length === 1 ? "" : "s"} from this run. Open{" "}
                <Link href="/jobs" className="underline underline-offset-2">
                  Jobs
                </Link>{" "}
                to review the full list.
              </p>
            ) : (
              <p className="text-sm text-muted-foreground">
                No new jobs were saved. Duplicates or filters may explain the
                totals above.
              </p>
            )}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
