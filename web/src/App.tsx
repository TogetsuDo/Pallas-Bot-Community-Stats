import { useQuery } from "@tanstack/react-query";
import { fetchOverview } from "@/api";
import { BubbleSection } from "@/components/BubbleSection";
import { Hero } from "@/components/Hero";
import { MetricsStrip } from "@/components/MetricsStrip";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { WordCloudSection } from "@/components/WordCloudSection";
import { useHubTheme } from "@/hooks/useHubTheme";

export function App() {
  const { mode, setTheme } = useHubTheme();
  const overview = useQuery({
    queryKey: ["overview"],
    queryFn: fetchOverview,
    staleTime: 60_000,
    refetchInterval: 60_000,
    refetchOnWindowFocus: true,
    retry: 1,
  });

  return (
    <div className="min-h-screen bg-[var(--bg)] text-[var(--text)]">
      <SiteHeader themeMode={mode} onThemeChange={setTheme} />
      <main>
        <Hero />
        <MetricsStrip data={overview.data} loading={overview.isLoading} error={overview.isError}
          refreshing={overview.isFetching} onRefresh={() => void overview.refetch()} />
        <BubbleSection />
        <WordCloudSection available={overview.data?.corpus_enabled} />
      </main>
      <SiteFooter />
    </div>
  );
}
