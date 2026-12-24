import type { BubbleBot } from "./api";
import { copyQQNumber, openQQProfile } from "./qqProfile";

type BotListFilter = "all" | "online" | "offline";

function escapeHtml(text: string): string {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

export class BotListPanel {
  private readonly section: HTMLElement;
  private readonly toggleBtn: HTMLButtonElement;
  private readonly panel: HTMLElement;
  private readonly listHost: HTMLElement;
  private readonly countEl: HTMLElement;
  private filter: BotListFilter = "all";
  private open = false;
  private bots: BubbleBot[] = [];
  private loaded = false;
  private query = "";
  private unavailable = false;

  constructor(section: HTMLElement) {
    this.section = section;
    this.toggleBtn = section.querySelector<HTMLButtonElement>("[data-bot-list-toggle]")!;
    this.panel = section.querySelector<HTMLElement>("[data-bot-list-panel]")!;
    this.listHost = section.querySelector<HTMLElement>("[data-bot-list-host]")!;
    this.countEl = section.querySelector<HTMLElement>("[data-bot-list-count]")!;
    this.bind();
  }

  private bind(): void {
    this.panel.querySelector<HTMLInputElement>("[data-bot-list-search]")?.addEventListener("input", (event) => {
      this.query = (event.target as HTMLInputElement).value.trim().toLowerCase();
      this.renderList();
    });
    this.toggleBtn.addEventListener("click", () => {
      this.open = !this.open;
      this.panel.hidden = !this.open;
      this.toggleBtn.setAttribute("aria-expanded", this.open ? "true" : "false");
      this.toggleBtn.textContent = this.open ? "收起牛牛列表" : "查看全部牛牛";
      if (this.open) this.renderList();
    });

    this.panel.querySelectorAll<HTMLButtonElement>("[data-bot-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const next = btn.dataset.botFilter as BotListFilter | undefined;
        if (!next || next === this.filter) return;
        this.filter = next;
        this.syncFilterTabs();
        this.renderList();
      });
    });
  }

  markUnavailable(): void {
    this.unavailable = true;
    this.countEl.textContent = this.loaded ? "名册同步失败 · 上次快照" : "名册暂不可用";
    if (this.open) this.renderList();
  }

  update(bots: BubbleBot[]): void {
    this.loaded = true;
    this.unavailable = false;
    this.bots = bots;
    const online = bots.filter((bot) => bot.online).length;
    this.countEl.textContent = `上报公开 ${bots.length} 只 · 在线 ${online} 只`;
    if (this.open) this.renderList();
  }

  private syncFilterTabs(): void {
    this.panel.querySelectorAll<HTMLButtonElement>("[data-bot-filter]").forEach((btn) => {
      const active = btn.dataset.botFilter === this.filter;
      btn.classList.toggle("bot-list__filter--active", active);
      if (btn.getAttribute("role") === "tab") btn.setAttribute("aria-selected", active ? "true" : "false");
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });
  }

  private filteredBots(): BubbleBot[] {
    return this.bots.filter((bot) => {
      const matchesStatus = this.filter === "all" || (this.filter === "online" ? bot.online : !bot.online);
      return matchesStatus && (!this.query || bot.nickname.toLowerCase().includes(this.query) || (bot.qq != null && String(bot.qq).includes(this.query)));
    });
  }

  private renderList(): void {
    if (!this.loaded) {
      this.listHost.textContent = this.unavailable ? "名册暂不可用。" : "正在同步名册…";
      return;
    }
    const rows = this.filteredBots();
    if (!rows.length) {
      this.listHost.innerHTML = `<p class="bot-list__empty">当前筛选下暂无牛牛。</p>`;
      return;
    }

    this.listHost.innerHTML = rows
      .map((bot) => {
        const status = bot.online ? "在线" : "离线";
        const statusClass = bot.online ? "bot-list__status--online" : "bot-list__status--offline";
        const avatar = bot.avatar_url
          ? `<img class="bot-list__avatar" src="${escapeHtml(bot.avatar_url)}" alt="" width="40" height="40" loading="lazy" />`
          : `<span class="bot-list__avatar bot-list__avatar--fallback" aria-hidden="true">${escapeHtml((bot.nickname || "?").trim().slice(0, 1) || "?")}</span>`;
        const meta = bot.qq
          ? `QQ ${bot.qq}`
          : "未公开 QQ";
        const action =
          bot.qq
            ? `<div class="bot-list__actions">
                <button type="button" class="bot-list__action" data-bot-qq="${bot.qq}">添加好友</button>
                <button type="button" class="bot-list__action bot-list__action--ghost" data-bot-copy-qq="${bot.qq}">复制</button>
              </div>`
            : "";

        return `
          <article class="bot-list__row">
            ${avatar}
            <div class="bot-list__main">
              <div class="bot-list__name">${escapeHtml(bot.nickname.trim() || (bot.qq ? `牛 ${bot.qq}` : "牛牛"))}</div>
              <div class="bot-list__meta">${escapeHtml(meta)}</div>
            </div>
            <span class="bot-list__status ${statusClass}">${status}</span>
            ${action}
          </article>
        `;
      })
      .join("");

    this.listHost.querySelectorAll<HTMLButtonElement>("[data-bot-qq]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const qq = Number(btn.dataset.botQq);
        if (!qq) return;
        void openQQProfile(qq);
      });
    });
    this.listHost.querySelectorAll<HTMLButtonElement>("[data-bot-copy-qq]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const qq = Number(btn.dataset.botCopyQq);
        if (!qq) return;
        void copyQQNumber(qq);
      });
    });
  }
}
