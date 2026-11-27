"use client";

import Link from "next/link";

import {
  EnrichmentBadge,
  RemoteBadge,
  SourceBadge,
} from "@/components/jobs/status-badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { formatDate } from "@/lib/format";
import type { Job } from "@/types/api";

export function JobsTable({ jobs }: { jobs: Job[] }) {
  return (
    <div className="overflow-hidden rounded-xl border border-border">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Title</TableHead>
            <TableHead>Company</TableHead>
            <TableHead>Location</TableHead>
            <TableHead>Source</TableHead>
            <TableHead>Salary</TableHead>
            <TableHead>Enrichment</TableHead>
            <TableHead>Created</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {jobs.map((job) => (
            <TableRow key={job.id}>
              <TableCell className="max-w-[240px]">
                <Link
                  href={`/jobs/${job.id}`}
                  className="font-medium text-foreground hover:underline"
                >
                  {job.title}
                </Link>
                <div className="mt-1 flex flex-wrap gap-1">
                  <RemoteBadge isRemote={job.is_remote} />
                </div>
              </TableCell>
              <TableCell className="max-w-[160px] truncate">
                {job.company}
              </TableCell>
              <TableCell className="max-w-[140px] truncate text-muted-foreground">
                {job.location || "—"}
              </TableCell>
              <TableCell>
                <SourceBadge source={job.source} />
              </TableCell>
              <TableCell className="max-w-[140px] truncate text-muted-foreground">
                {job.salary || "—"}
              </TableCell>
              <TableCell>
                <EnrichmentBadge status={job.enrichment_status} />
              </TableCell>
              <TableCell className="whitespace-nowrap text-muted-foreground">
                {formatDate(job.created_at)}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
