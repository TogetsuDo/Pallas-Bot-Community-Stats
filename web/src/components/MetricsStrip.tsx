import type { MonitorOverview } from "@/api";
import { formatNum, onlineWindowText } from "@/api";
import { Button } from "@/components/ui/button";

type MetricsStripProps = {
  data?: MonitorOverview;
  error?: boolean;
  loading?: boolean;
  refreshing?: boolean;
  onRefresh: () => void;
};

function formatUpdated(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "未确认更新时间" : date.toLocaleString("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
}

export function MetricsStrip({ data, error, loading, refreshing, onRefresh }: MetricsStripProps) {
  const dep = data?.deployments;
  const fed = data?.federation;
  const versions = (dep?.online_versions ?? [])
    .filter((entry) => entry.version.trim() && Number.isFinite(entry.count) && entry.count > 0)
    .sort((a, b) => b.count - a.count || a.version.localeCompare(b.version));
  const topVersions = versions.slice(0, 3);
  const otherVersions = versions.slice(3).reduce((sum, entry) => sum + entry.count, 0);
  const metrics = [
    { label: "在线部署", value: dep?.deployments_online, hint: onlineWindowText(data?.online_ttl_sec) },
    { label: "在线牛牛", value: dep?.bots_online_sum, hint: "各部署上报合计" },
    { label: "累计部署", value: dep?.deployments_total, hint: "历史接入" },
    { label: "24h 活跃部署", value: dep?.active_recent_24h, hint: "近 24 小时有心跳" },
  ];
  return (
    <section id="metrics" className="hub-section pb-6 pt-2 sm:pb-8" aria-label="社区概览">
      <div className="mx-auto max-w-[var(--content-max)] px-[var(--page-gutter)]">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-semibold">全网概览</h2>
          <div className="flex items-center gap-2">
            <span className="text-xs text-[var(--text-muted)]" role="status">
              {data ? (error ? "更新失败 · 保留上次数据" : `更新于 ${formatUpdated(data.as_of)}`) : loading ? "同步中…" : "数据未确认"}
            </span>
            <Button variant="outline" onClick={onRefresh} disabled={refreshing} aria-label="刷新社区统计">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M20 11a8 8 0 1 0-2.4 6M20 4v7h-7"/></svg>
              {refreshing ? "刷新中" : "刷新"}
            </Button>
          </div>
        </div>
        {!data && error ? <div role="alert" className="rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] p-4 text-sm text-[var(--text-muted)]">统计暂不可用，请刷新重试。</div> : (
          <div className="grid grid-cols-2 overflow-hidden rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] sm:grid-cols-4" aria-busy={loading}>
            {metrics.map(({label, value, hint}) => (
              <article key={label} className="hub-metric min-w-0 px-4 py-4">
                <div className="text-xs font-medium text-[var(--text-muted)]">{label}</div>
                <div className="mt-1 overflow-wrap-anywhere break-words text-2xl font-bold tabular-nums tracking-tight sm:text-3xl">
                  {loading ? <span className="block h-8 w-2/3 animate-pulse rounded bg-[var(--surface-muted)]" aria-label="加载中" /> : formatNum(value)}
                </div>
                <div className="mt-1 text-xs leading-relaxed text-[var(--text-muted)]">{hint}</div>
              </article>
            ))}
          </div>
        )}
        {topVersions.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-[var(--radius-control)] border border-[var(--border)] bg-[var(--surface)] px-4 py-2.5">
            <span className="text-xs font-semibold text-[var(--text-muted)]">在线版本</span>
            <ul className="m-0 flex min-w-0 flex-wrap gap-2 p-0" aria-label="在线部署版本分布">
              {topVersions.map(({ version, count }) => (
                <li key={version} className="flex max-w-full items-center gap-2 rounded-md bg-[var(--surface-muted)] px-2.5 py-1 text-xs">
                  <span className="min-w-0 break-all font-medium">{version}</span>
                  <span className="shrink-0 tabular-nums text-[var(--text-muted)]">{formatNum(count)} 套</span>
                </li>
              ))}
              {otherVersions > 0 && <li className="rounded-md bg-[var(--surface-muted)] px-2.5 py-1 text-xs text-[var(--text-muted)]">其他 {formatNum(otherVersions)} 套</li>}
            </ul>
          </div>
        )}
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <article className="rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] p-4">
            <h3 className="mb-3 font-semibold">联邦协作</h3>
            <dl className="grid grid-cols-2 gap-3">
              <div className="min-w-0"><dt className="text-xs text-[var(--text-muted)]">成员统计在线</dt><dd className="mt-1 break-words text-xl font-bold tabular-nums">{fed == null ? "未确认" : formatNum(fed.members_online)}</dd></div>
              <div className="min-w-0"><dt className="text-xs text-[var(--text-muted)]">协调在线部署</dt><dd className="mt-1 break-words text-xl font-bold tabular-nums">{fed?.coord_roster_deployments == null ? "未确认" : formatNum(fed.coord_roster_deployments)}</dd></div>
            </dl>
            <p className="mt-2 text-xs leading-relaxed text-[var(--text-muted)]">分别来自社区统计心跳与协调名册；不代表同一口径。{fed ? `累计联邦成员 ${formatNum(fed.members_total)}。` : ""}</p>
          </article>
          <article className="rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] p-4">
            <h3 className="mb-3 font-semibold">共享语料</h3>
            <dl className="grid grid-cols-2 gap-3">
              <div className="min-w-0"><dt className="text-xs text-[var(--text-muted)]">语料上下文</dt><dd className="mt-1 break-words text-xl font-bold tabular-nums">{formatNum(data?.corpus?.contexts_total)}</dd></div>
              <div className="min-w-0"><dt className="text-xs text-[var(--text-muted)]">共享回复</dt><dd className="mt-1 break-words text-xl font-bold tabular-nums">{formatNum(data?.corpus?.answers_total)}</dd></div>
            </dl>
            <p className="mt-2 text-xs leading-relaxed text-[var(--text-muted)]">{data?.corpus_enabled === false ? "共享语料服务未开启。" : "仅展示共享语料的公开聚合统计。"}</p>
          </article>
        </div>
      </div>
    </section>
  );
}
