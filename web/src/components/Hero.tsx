import { Button } from "@/components/ui/button";

export function Hero() {
  return (
    <section className="mx-auto max-w-[var(--content-max)] px-[var(--page-gutter)] pb-4 pt-7 sm:flex sm:items-end sm:justify-between sm:gap-6 sm:pt-9" aria-label="品牌介绍">
      <div>
        <h1 className="mb-2 text-[28px] font-bold tracking-tight sm:text-[34px]">社区中心</h1>
        <p className="max-w-xl text-sm leading-relaxed text-[var(--text-muted)]">
          Pallas-Bot 公共生态状态：在线部署、公开牛牛名册与共享语料。仅展示自愿接入的统计与公开数据。
        </p>
      </div>
      <div className="mt-4 flex shrink-0 flex-wrap gap-2 sm:mt-0">
        <Button asChild variant="outline" size="lg">
          <a href="https://PallasBot.github.io/Pallas-Bot-Docs/" target="_blank" rel="noreferrer">使用文档 ↗</a>
        </Button>
        <Button asChild variant="outline" size="lg">
          <a href="https://github.com/PallasBot/Pallas-Bot/releases" target="_blank" rel="noreferrer">正式版本 ↗</a>
        </Button>
      </div>
    </section>
  );
}
