"use client";

import { Menu } from "lucide-react";
import { Suspense, useState } from "react";

import { HealthBadge } from "@/components/shared/health-badge";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTrigger } from "@/components/ui/sheet";
import { Sidebar } from "@/components/layout/sidebar";
import { Skeleton } from "@/components/ui/skeleton";

export function Header({
  title,
  description,
}: {
  title: string;
  description?: string;
}) {
  const [open, setOpen] = useState(false);

  return (
    <header className="sticky top-0 z-20 border-b border-border bg-background/95 backdrop-blur supports-backdrop-filter:bg-background/80">
      <div className="flex items-center justify-between gap-4 px-4 py-4 sm:px-6 lg:px-8">
        <div className="flex min-w-0 items-center gap-3">
          <Sheet open={open} onOpenChange={setOpen}>
            <SheetTrigger asChild>
              <Button variant="outline" size="icon-sm" className="lg:hidden">
                <Menu className="size-4" />
                <span className="sr-only">Open menu</span>
              </Button>
            </SheetTrigger>
            <SheetContent side="left" className="w-72 p-0">
              <Suspense fallback={null}>
                <Sidebar onNavigate={() => setOpen(false)} />
              </Suspense>
            </SheetContent>
          </Sheet>
          <div className="min-w-0">
            <h1 className="truncate text-xl font-semibold tracking-tight">
              {title}
            </h1>
            {description ? (
              <p className="mt-0.5 truncate text-sm text-muted-foreground">
                {description}
              </p>
            ) : null}
          </div>
        </div>
        <Suspense fallback={<Skeleton className="h-6 w-24 rounded-full" />}>
          <HealthBadge />
        </Suspense>
      </div>
    </header>
  );
}
