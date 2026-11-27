import { Suspense } from "react";

import { Sidebar } from "@/components/layout/sidebar";

function SidebarFallback() {
  return (
    <div className="border-b border-sidebar-border px-5 py-5">
      <div className="text-lg font-semibold tracking-tight">CareerPilot</div>
      <p className="mt-0.5 text-xs text-muted-foreground">
        Job discovery assistant
      </p>
    </div>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen bg-background">
      <aside className="hidden w-64 shrink-0 border-r border-sidebar-border bg-sidebar lg:block">
        <div className="sticky top-0 h-screen overflow-y-auto">
          <Suspense fallback={<SidebarFallback />}>
            <Sidebar />
          </Suspense>
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">{children}</div>
    </div>
  );
}
