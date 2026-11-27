import { Header } from "@/components/layout/header";
import { DiscoverForm } from "@/components/jobs/discover-form";

export default function DiscoverPage() {
  return (
    <>
      <Header
        title="Discover jobs"
        description="Search configured boards through the CareerPilot API"
      />
      <main className="flex-1 px-4 py-6 sm:px-6 lg:px-8">
        <DiscoverForm />
      </main>
    </>
  );
}
