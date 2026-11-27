import { Badge } from "@/components/ui/badge";
import { titleCase } from "@/lib/format";

const enrichmentVariant: Record<
  string,
  "default" | "secondary" | "destructive" | "outline"
> = {
  pending: "outline",
  success: "secondary",
  partial: "secondary",
  failed: "destructive",
  skipped: "outline",
};

export function EnrichmentBadge({ status }: { status: string }) {
  const key = status?.toLowerCase() || "pending";
  return (
    <Badge variant={enrichmentVariant[key] ?? "outline"} className="capitalize">
      {titleCase(status || "pending")}
    </Badge>
  );
}

export function SourceBadge({ source }: { source: string }) {
  return (
    <Badge variant="outline" className="capitalize">
      {source}
    </Badge>
  );
}

export function RemoteBadge({ isRemote }: { isRemote: boolean }) {
  if (!isRemote) return null;
  return <Badge variant="secondary">Remote</Badge>;
}
