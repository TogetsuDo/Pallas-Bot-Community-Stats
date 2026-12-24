export function SiteFooter() {
  return (
    <footer className="border-t border-[var(--border)] py-6">
      <div className="mx-auto max-w-[var(--content-max)] px-[var(--page-gutter)] text-sm text-[var(--text-muted)]">
        <p className="mb-3 max-w-2xl leading-relaxed">
          社区统计心跳不包含群号与消息正文；名册仅展示部署方主动公开的信息。共享语料与统计心跳是独立服务。
        </p>
        <p className="flex flex-wrap gap-x-3 gap-y-1">
          <a
            className="underline-offset-2 hover:text-[var(--text)] hover:underline"
            href="https://github.com/PallasBot/Pallas-Bot"
            target="_blank"
            rel="noreferrer"
          >
            Pallas-Bot
          </a>
          <span aria-hidden="true">·</span>
          <a
            className="underline-offset-2 hover:text-[var(--text)] hover:underline"
            href="https://PallasBot.github.io/Pallas-Bot-Docs/"
            target="_blank"
            rel="noreferrer"
          >
            文档
          </a>
          <span aria-hidden="true">·</span>
          <a className="underline-offset-2 hover:text-[var(--text)] hover:underline" href="https://github.com/PallasBot/community-plugin-index" target="_blank" rel="noreferrer">插件商店索引</a>
          <span aria-hidden="true">·</span>
          <a
            className="underline-offset-2 hover:text-[var(--text)] hover:underline"
            href="https://github.com/TogetsuDo/Pallas-Bot-Community-Stats"
            target="_blank"
            rel="noreferrer"
          >
            Community-Stats
          </a>
        </p>
      </div>
    </footer>
  );
}
