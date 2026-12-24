import { useEffect, useRef, useState } from "react";
import CorpusWordCloud from "@/components/CorpusWordCloud";

export function WordCloudSection({ available }: { available?: boolean }) {
  const sectionRef = useRef<HTMLElement>(null);
  const [enabled, setEnabled] = useState(false);

  useEffect(() => {
    const section = sectionRef.current;
    if (!section) return;

    const observer = new IntersectionObserver(
      (entries) => {
        if (!entries.some((e) => e.isIntersecting)) return;
        observer.disconnect();
        setEnabled(true);
      },
      { rootMargin: "120px 0px" },
    );
    observer.observe(section);
    return () => observer.disconnect();
  }, []);

  return (
    <section
      id="wordcloud"
      ref={sectionRef}
      className="hub-section border-t border-[var(--border)] py-6 sm:py-8"
    >
      <div className="mx-auto max-w-[var(--content-max)] px-[var(--page-gutter)]">
        <div className="mb-5">
          <h2 className="text-xl font-semibold text-[var(--text)]">共享语料热词</h2>
          <p className="mt-1 text-sm text-[var(--text-muted)]">
            按热度查看社区共享语料，点选词条查看代表回复。
          </p>
        </div>

        <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface)] p-4 sm:p-5">
          {available === false ? (
            <p className="m-0 text-sm text-[var(--text-muted)]">共享语料服务未开启。</p>
          ) : enabled ? (
            <CorpusWordCloud enabled />
          ) : (
            <p className="m-0 text-sm text-[var(--text-muted)]">进入视口后加载热词云…</p>
          )}
        </div>
      </div>
    </section>
  );
}
