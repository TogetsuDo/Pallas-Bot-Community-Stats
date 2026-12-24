import brandMarkUrl from "@/assets/brand-avatar.png?url";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { HubThemeMode } from "@/theme";

const NAV = [
  { href: "#metrics", label: "概览" },
  { href: "#bubble", label: "公开名册" },
  { href: "#wordcloud", label: "共享语料" },
] as const;

const THEMES: { mode: HubThemeMode; label: string; title: string }[] = [
  { mode: "system", label: "系统", title: "跟随系统" },
  { mode: "light", label: "浅色", title: "浅色主题" },
  { mode: "dark", label: "深色", title: "深色主题" },
];

export function SiteHeader({ themeMode, onThemeChange }: {
  themeMode: HubThemeMode;
  onThemeChange: (mode: HubThemeMode) => void;
}) {
  return (
    <header className="hub-header sticky top-0 z-40 border-b border-[var(--border)] bg-[var(--bg)]">
      <div className="mx-auto grid max-w-[var(--content-max)] grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-2 px-[var(--page-gutter)] py-2 sm:flex sm:gap-5 sm:py-3">
        <a href="#metrics" className="flex min-w-0 items-center gap-2.5 sm:mr-auto" aria-label="Pallas-Bot 社区中心">
          <img src={brandMarkUrl} alt="" width={36} height={36} className="shrink-0 rounded-[10px]" />
          <div className="min-w-0">
            <div className="truncate text-sm font-bold sm:text-base">Pallas-Bot</div>
            <div className="text-xs text-[var(--text-muted)]">社区中心</div>
          </div>
        </a>
        <nav className="col-span-2 row-start-2 flex items-center gap-1 sm:col-auto" aria-label="页面区块">
          {NAV.map(({ href, label }) => (
            <a key={href} href={href} className="flex min-h-10 flex-1 items-center justify-center whitespace-nowrap rounded-[var(--radius-control)] px-3 text-sm font-medium text-[var(--text-muted)] transition-colors hover:bg-[var(--surface-muted)] hover:text-[var(--text)] sm:flex-none">
              {label}
            </a>
          ))}
        </nav>
        <div className="flex shrink-0 rounded-[var(--radius-control)] border border-[var(--border-strong)] bg-[var(--surface)] p-0.5" role="group" aria-label="主题">
          {THEMES.map(({ mode, label, title }) => (
            <Button key={mode} type="button" size="sm" variant="ghost"
              className={cn("h-9 px-2 text-xs", themeMode === mode && "bg-[var(--accent)] text-[var(--accent-contrast)] hover:bg-[var(--accent)] hover:text-[var(--accent-contrast)]")}
              aria-label={title} aria-pressed={themeMode === mode} onClick={() => onThemeChange(mode)}>
              {label}
            </Button>
          ))}
        </div>
      </div>
    </header>
  );
}
