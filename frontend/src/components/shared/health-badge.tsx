"use client";

import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { useHealth } from "@/hooks/use-health";

export function HealthBadge() {
  const { data, isLoading, isError } = useHealth();

  if (isLoading) {
    return <Skeleton className="h-6 w-24 rounded-full" />;
  }

  if (isError || !data) {
    return (
      <Badge variant="destructive" className="font-normal">
        API offline
      </Badge>
    );
  }

  const healthy = data.status === "ok";
  return (
    <Badge
      variant={healthy ? "secondary" : "destructive"}
      className="font-normal"
    >
      <span
        className={`mr-1.5 inline-block size-1.5 rounded-full ${
          healthy ? "bg-emerald-500" : "bg-red-500"
        }`}
      />
      {data.app} {data.status}
    </Badge>
  );
}
