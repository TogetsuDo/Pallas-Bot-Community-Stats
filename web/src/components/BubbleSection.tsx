import { useEffect, useRef, useState } from "react";
import { fetchBubbleRoster, type BubbleBot } from "@/api";

export function BubbleSection() {
  const sectionRef = useRef<HTMLElement>(null);
  const refreshRef = useRef<() => void>(() => {});
  const [error, setError] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const section = sectionRef.current;
    if (!section) return;

    let cancelled = false;
    let wall: { destroy: () => void } | null = null;

    void (async () => {
      const [{ BotListPanel }, { BubbleWall }] = await Promise.all([
        import("@/botList"),
        import("@/bubble"),
      ]);
      if (cancelled || !sectionRef.current) return;

      const botList = new BotListPanel(section);
      const bubbleWall = new BubbleWall(section, {
        onBotsChange: (bots: BubbleBot[]) => botList.update(bots),
      });
      wall = bubbleWall;

      const load = async () => {
        setLoading(true);
        try {
          const data = await fetchBubbleRoster();
          setError(false);
          return data.bots;
        } catch (err) {
          setError(true);
          botList.markUnavailable();
          throw err;
        } finally {
          setLoading(false);
        }
      };
      bubbleWall.observe(load);
      refreshRef.current = () => bubbleWall.refreshNow();
    })().catch(() => {
      setError(true);
      setLoading(false);
      // If the visualization chunk could not load, retry the page itself.
      refreshRef.current = () => window.location.reload();
    });

    return () => {
      cancelled = true;
      wall?.destroy();
    };
  }, []);

  return (
    <section
      id="bubble"
      ref={sectionRef}
      className="hub-section section section--bubble border-t border-[var(--border)] py-6 sm:py-8"
    >
      <div className="mx-auto max-w-[var(--content-max)] px-[var(--page-gutter)]">
        <div className="section__intro mb-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-xl font-semibold text-[var(--text)]">公开牛牛名册</h2>
            <div
              className="bubble-view-toggle"
              data-bubble-view-toggle
              role="group"
              aria-label="气泡墙视图"
            >
              <button
                type="button"
                className="bubble-view-toggle__btn bubble-view-toggle__btn--active"
                data-bubble-view="flat"
                aria-pressed="true"
              >
                平铺
              </button>
              <button
                type="button"
                className="bubble-view-toggle__btn"
                data-bubble-view="sphere"
                aria-pressed="false"
              >
                立体
              </button>
            </div>
          </div>
          <p className="bubble-section__legend mt-2 text-sm text-[var(--text-muted)]" data-bubble-legend role="status">
            加载名册气泡…
          </p>
        </div>

        {error && <p role="alert" className="mb-3 flex flex-wrap items-center gap-2 text-sm text-[var(--text-muted)]">名册暂不可用，可能是网络或服务问题。 <button type="button" className="hub-inline-control" onClick={() => refreshRef.current()} disabled={loading}>重试</button></p>}
        <div className="bubble-shell tech-shell">
          <div data-bubble-empty className="bubble-empty" hidden />
          <div data-bubble-canvas className="bubble-canvas bubble-canvas--loading">
            <div className="bubble-loading-shimmer" aria-hidden="true" />
          </div>
        </div>

        <div className="bot-list">
          <div className="bot-list__hd">
            <button type="button" className="bot-list__toggle" data-bot-list-toggle aria-expanded="false">
              查看全部牛牛
            </button>
            <span className="bot-list__count" data-bot-list-count>
              同步名册…
            </span>
          </div>
          <div data-bot-list-panel className="bot-list__panel" hidden>
            <div className="bot-list__filters" role="group" aria-label="牛牛筛选">
              <button
                type="button"
                className="bot-list__filter bot-list__filter--active"
                data-bot-filter="all"
                aria-pressed="true"
              >
                全部
              </button>
              <button
                type="button"
                className="bot-list__filter"
                data-bot-filter="online"
                aria-pressed="false"
              >
                在线
              </button>
              <button
                type="button"
                className="bot-list__filter"
                data-bot-filter="offline"
                aria-pressed="false"
              >
                离线
              </button>
            </div>
            <input type="search" data-bot-list-search className="hub-list-search" aria-label="搜索公开牛牛" placeholder="搜索昵称或公开 QQ" />
            <div data-bot-list-host className="bot-list__host" />
          </div>
        </div>
      </div>
    </section>
  );
}
