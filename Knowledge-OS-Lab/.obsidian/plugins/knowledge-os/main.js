/*
 * Knowledge OS — Obsidian 前端 (protocol v2)
 *
 * 这一层只做界面。分类、召回、隐私门禁、审批、回执全部由 tools/bridge.py
 * 背后的引擎完成；插件不复制任何安全逻辑，所以 UI 无法绕过人工批准。
 *
 * 安全要点:
 *  - 捕获正文走 stdin，绝不出现在命令行参数里；
 *  - 捕获默认 private（真实笔记不是合成数据）；
 *  - 审批必须带上面板显示给你的 proposal_id，绝不重新生成；
 *  - 全部批准 / 部分批准 / 零链接批准 / 全部拒绝是四个不同的动作；
 *  - 冲突裁决必须带上你实际看过的版本摘要。
 */
const { Plugin, ItemView, Modal, Notice, PluginSettingTab, Setting, TFile } = require('obsidian');
const { spawn } = require('child_process');
const path = require('path');
const fs = require('fs');

const VIEW_TYPE = 'knowledge-os-review';
const DEFAULT_SETTINGS = {
  engineRoot: '',
  pythonPath: 'python',
  autoOpenReview: false,
  defaultPrivacy: 'private',
};

/* ---------------------------------------------------------------- bridge */
class Bridge {
  constructor(plugin) {
    this.plugin = plugin;
  }

  get root() {
    return this.plugin.resolveEngineRoot();
  }

  get vaultPath() {
    return this.plugin.app.vault.adapter.getBasePath();
  }

  script() {
    return path.join(this.root, 'tools', 'bridge.py');
  }

  available() {
    try {
      return fs.existsSync(this.script());
    } catch (e) {
      return false;
    }
  }

  /** Run a bridge command. `body` (if given) is piped to stdin. */
  run(args, body) {
    return new Promise((resolve) => {
      if (!this.available()) {
        resolve({ ok: false, error: '找不到引擎脚本 tools/bridge.py，请在插件设置里填写引擎目录。' });
        return;
      }
      const child = spawn(this.plugin.settings.pythonPath || 'python',
        [this.script(), '--vault', this.vaultPath, ...args],
        { cwd: this.root, env: { ...process.env, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8' } });
      let out = '';
      let err = '';
      const timer = setTimeout(() => { try { child.kill(); } catch (e) {} }, 120000);
      child.stdout.on('data', (d) => { out += d.toString('utf8'); });
      child.stderr.on('data', (d) => { err += d.toString('utf8'); });
      child.on('error', (e) => {
        clearTimeout(timer);
        resolve({ ok: false, error: '无法启动引擎: ' + e.message });
      });
      child.on('close', () => {
        clearTimeout(timer);
        const text = out.trim();
        if (!text) {
          resolve({ ok: false, error: (err || '引擎没有返回结果').slice(0, 400) });
          return;
        }
        try {
          resolve(JSON.parse(text));
        } catch (e) {
          resolve({ ok: false, error: '无法解析引擎输出: ' + text.slice(0, 200) });
        }
      });
      if (body !== undefined && body !== null) child.stdin.write(body, 'utf8');
      child.stdin.end();
    });
  }

  capture(text, privacy) { return this.run(['capture', '--privacy', privacy], text); }
  queue() { return this.run(['pending']); }
  propose(noteId) { return this.run(['propose', '--note', noteId]); }
  review(noteId, proposalId, action, extra) {
    return this.run(['review', '--note', noteId, '--proposal', proposalId,
      '--action', action, ...(extra || [])]);
  }
  revoke(noteId, reason) { return this.run(['revoke', '--note', noteId, '--reason', reason]); }
  resolve(journalId, choice, sha) {
    return this.run(['resolve', '--journal', journalId, '--choice', choice, '--expected-sha', sha]);
  }
  search(q) { return this.run(['search', '--query', q]); }
  engine() { return this.run(['engine']); }
  testModel() { return this.run(['test-model']); }
}

/* ---------------------------------------------------------------- capture */
class CaptureModal extends Modal {
  constructor(app, plugin) {
    super(app);
    this.plugin = plugin;
    this.privacy = plugin.settings.defaultPrivacy === 'synthetic' ? 'synthetic' : 'private';
    this.busy = false;
  }

  onOpen() {
    const { contentEl } = this;
    contentEl.createEl('h2', { text: '快速捕获' });
    contentEl.createEl('p', {
      text: '原文按你写的原样保存（首尾空格与换行都保留），稍后审核。',
      cls: 'kos-hint',
    });
    this.input = contentEl.createEl('textarea', {
      cls: 'kos-capture-input',
      attr: { rows: 5, placeholder: '为什么一家店一直盈利却没钱发工资？' },
    });
    this.input.focus();

    const row = contentEl.createDiv({ cls: 'kos-row' });
    row.createSpan({ text: '隐私：' });
    this.privacyBtn = row.createEl('button', {});
    this.paintPrivacy();
    this.privacyBtn.onclick = () => {
      this.privacy = this.privacy === 'private' ? 'synthetic' : 'private';
      this.paintPrivacy();
    };

    this.status = contentEl.createEl('p', { cls: 'kos-hint' });
    const actions = contentEl.createDiv({ cls: 'kos-actions' });
    this.saveBtn = actions.createEl('button', { text: '存入 Inbox', cls: 'mod-cta' });
    this.saveBtn.onclick = () => this.submit();
    actions.createEl('button', { text: '取消' }).onclick = () => this.close();
    this.actionsRow = actions;

    this.input.addEventListener('keydown', (evt) => {
      if ((evt.metaKey || evt.ctrlKey) && evt.key === 'Enter') this.submit();
    });
  }

  paintPrivacy() {
    const isPrivate = this.privacy === 'private';
    this.privacyBtn.setText(isPrivate ? '私人 · 禁止外发（默认）' : '合成 · 可外发');
    this.privacyBtn.toggleClass('kos-private', isPrivate);
  }

  async submit() {
    if (this.busy) return;
    const text = this.input.value || '';
    if (!text.trim()) { new Notice('先写点什么再保存。'); return; }
    this.busy = true;
    this.status.setText('正在保存…');
    const res = await this.plugin.bridge.capture(text, this.privacy);
    this.busy = false;
    if (res.ok) {
      new Notice('已捕获（' + (res.privacy === 'private' ? '私人' : '合成') + '），原文原样保留。');
      this.close();
      this.plugin.refreshReviewView();
      if (this.plugin.settings.autoOpenReview) this.plugin.openReviewView();
    } else {
      this.status.setText('保存失败：' + (res.error || '未知错误'));
      this.status.addClass('kos-error');
    }
  }

  onClose() { this.contentEl.empty(); }
}

/* ----------------------------------------------------------------- search */
class SearchModal extends Modal {
  constructor(app, plugin) { super(app); this.plugin = plugin; }

  onOpen() {
    const { contentEl } = this;
    contentEl.createEl('h2', { text: '中文检索' });
    this.input = contentEl.createEl('input', {
      cls: 'kos-search-input',
      attr: { type: 'text', placeholder: '例如：现金流 / 周转资金' },
    });
    this.results = contentEl.createDiv({ cls: 'kos-results' });
    this.input.focus();
    let timer = null;
    this.input.addEventListener('input', () => {
      clearTimeout(timer);
      timer = setTimeout(() => this.search(), 220);
    });
  }

  async search() {
    const query = (this.input.value || '').trim();
    this.results.empty();
    if (!query) return;
    const res = await this.plugin.bridge.search(query);
    if (!res.ok) {
      this.results.createEl('p', { text: '检索失败：' + (res.error || ''), cls: 'kos-error' });
      return;
    }
    this.results.createEl('p', { text: `命中 ${res.count} 条`, cls: 'kos-hint' });
    for (const item of res.items || []) {
      const row = this.results.createDiv({ cls: 'kos-result' });
      const link = row.createEl('a', { text: item.title, cls: 'kos-result-title' });
      link.onclick = () => { this.open(item.note_id); this.close(); };
      if (item.domains && item.domains.length) {
        row.createEl('span', {
          text: item.domains.map((d) => d.label).join(' · '), cls: 'kos-badge' });
      }
      row.createEl('p', { text: item.excerpt || '', cls: 'kos-excerpt' });
    }
  }

  open(noteId) {
    const match = this.app.vault.getMarkdownFiles().find((f) => {
      const cache = this.app.metadataCache.getFileCache(f);
      return cache && cache.frontmatter && cache.frontmatter.id === noteId;
    });
    if (match instanceof TFile) this.app.workspace.getLeaf(false).openFile(match);
  }

  onClose() { this.contentEl.empty(); }
}

/* ----------------------------------------------------------------- review */
class ReviewView extends ItemView {
  constructor(leaf, plugin) { super(leaf); this.plugin = plugin; this.tab = 'pending'; }

  getViewType() { return VIEW_TYPE; }
  getDisplayText() { return 'Knowledge OS 审核'; }
  getIcon() { return 'checkmark-done'; }

  async onOpen() { await this.render(); }

  async render() {
    const c = this.contentEl;
    c.empty();
    c.addClass('kos-review');
    c.createEl('h2', { text: 'Knowledge OS' });

    if (!this.plugin.bridge.available()) {
      const warn = c.createDiv({ cls: 'kos-card kos-error' });
      warn.createEl('p', { text: '找不到引擎：' + this.plugin.bridge.script() });
      warn.createEl('p', { text: '请在 设置 → Knowledge OS 填写「引擎目录」。' });
      return;
    }

    const res = await this.plugin.bridge.queue();
    if (!res.ok) {
      const box = c.createDiv({ cls: 'kos-card' });
      box.createEl('p', { text: '读取失败：' + (res.error || ''), cls: 'kos-error' });
      box.createEl('button', { text: '重试' }).onclick = () => this.render();
      return;
    }

    const counts = res.counts || {};
    const tabs = c.createDiv({ cls: 'kos-tabs' });
    [['pending', '待审核'], ['deferred', '稍后'], ['conflicts', '冲突'], ['published', '已发布']]
      .forEach(([key, label]) => {
        const b = tabs.createEl('button', {
          text: `${label} (${counts[key] || 0})`,
          cls: this.tab === key ? 'kos-tab kos-tab-active' : 'kos-tab',
        });
        b.onclick = () => { this.tab = key; this.render(); };
      });

    const list = c.createDiv({ cls: 'kos-list' });
    const items = (res.queue && res.queue[this.tab]) || [];
    if (!items.length) {
      list.createEl('p', { text: '这个队列是空的。', cls: 'kos-hint' });
      return;
    }
    for (const item of items) {
      if (this.tab === 'conflicts') this.renderConflict(list, item);
      else if (this.tab === 'published') this.renderPublished(list, item);
      else this.renderPending(list, item, this.tab);
    }
  }

  renderPending(list, item, tab) {
    const card = list.createDiv({ cls: 'kos-card' });
    card.createEl('h3', { text: item.title });
    if (item.suggested_title && item.suggested_title !== item.title) {
      card.createEl('p', { text: '建议标题：' + item.suggested_title, cls: 'kos-suggested-title' });
    }
    const meta = card.createDiv({ cls: 'kos-meta' });
    meta.createSpan({ text: item.privacy === 'private' ? '🔒 私人' : '合成' });
    meta.createSpan({ text: item.model_id || 'local' });
    if (item.remote_status && item.remote_status !== 'not_requested') {
      meta.createSpan({ text: '远程：' + item.remote_status });
    }
    card.createEl('p', { text: item.excerpt, cls: 'kos-excerpt' });

    if (item.error) {
      card.createEl('p', { text: '⚠ ' + item.error, cls: 'kos-error' });
      const retry = card.createDiv({ cls: 'kos-actions' });
      retry.createEl('button', { text: '重试建议' }).onclick = () => this.plugin.bridge.propose(item.note_id)
        .then(() => this.render());
      return;
    }

    if (item.suggested_domains && item.suggested_domains.length) {
      const row = card.createDiv({ cls: 'kos-meta' });
      row.createSpan({ text: '建议领域：' });
      item.suggested_domains.forEach((d) => row.createEl('span', { text: d.label, cls: 'kos-badge' }));
    }
    if (item.suggested_topics && item.suggested_topics.length) {
      const row = card.createDiv({ cls: 'kos-meta' });
      row.createSpan({ text: '建议主题：' });
      item.suggested_topics.forEach((t) => row.createEl('span', { text: t.label, cls: 'kos-badge' }));
    }

    const links = item.suggested_links || [];
    const chosen = new Set(links.map((l) => l.target_id));
    const linksBox = card.createDiv({ cls: 'kos-links' });
    if (!links.length) {
      linksBox.createEl('p', { text: '没有候选关联。可以「只批准分类」，或拒绝。', cls: 'kos-hint' });
    }
    for (const link of links) {
      const label = linksBox.createEl('label', { cls: 'kos-link' });
      const box = label.createEl('input', { attr: { type: 'checkbox' } });
      box.checked = true;
      box.onchange = () => {
        if (box.checked) chosen.add(link.target_id); else chosen.delete(link.target_id);
      };
      label.createSpan({ text: ` ${link.title}` });
      if (link.domains && link.domains.length) {
        label.createEl('span', { text: ' ' + link.domains.map((d) => d.label).join('/'), cls: 'kos-badge' });
      }
      label.createEl('div', { text: `${link.relation} · ${link.reason}`, cls: 'kos-reason' });
    }

    const actions = card.createDiv({ cls: 'kos-actions' });
    const btn = (text, cls, fn) => {
      const b = actions.createEl('button', { text, cls });
      b.onclick = async () => {
        b.disabled = true;
        const r = await fn();
        b.disabled = false;
        if (r.ok) { new Notice('已处理：' + r.action); await this.render(); }
        else {
          const err = card.createDiv({ cls: 'kos-error' });
          err.setText('失败：' + (r.error || ''));
          err.createEl('button', { text: '重试' }).onclick = () => { err.remove(); b.click(); };
        }
      };
    };

    if (tab === 'deferred') {
      btn('重新打开', 'mod-cta', () => this.plugin.bridge.review(item.note_id, item.proposal_id, 'reopen'));
      return;
    }

    if (links.length) {
      btn('全部批准', 'mod-cta', () => this.plugin.bridge.review(item.note_id, item.proposal_id, 'approve-all'));
      btn('批准所选', '', () => {
        if (chosen.size === 0) {
          new Notice('一条都没选。要只批准分类请点「只批准分类」。');
          return Promise.resolve({ ok: false, error: '未选择任何关联' });
        }
        return this.plugin.bridge.review(item.note_id, item.proposal_id, 'approve-selected',
          ['--targets', Array.from(chosen).join(',')]);
      });
      btn('只批准分类', '', () => this.plugin.bridge.review(item.note_id, item.proposal_id, 'approve-no-links'));
    } else {
      btn('只批准分类', 'mod-cta', () => this.plugin.bridge.review(item.note_id, item.proposal_id, 'approve-no-links'));
    }
    btn('全部拒绝', '', () => {
      const reason = window.prompt('拒绝理由（必填）', '');
      if (!reason) return Promise.resolve({ ok: false, error: '拒绝需要理由' });
      return this.plugin.bridge.review(item.note_id, item.proposal_id, 'reject', ['--reason', reason]);
    });
    btn('稍后', '', () => this.plugin.bridge.review(item.note_id, item.proposal_id, 'defer'));
  }

  renderPublished(list, item) {
    const card = list.createDiv({ cls: 'kos-card' });
    card.createEl('h3', { text: item.title });
    const meta = card.createDiv({ cls: 'kos-meta' });
    (item.domains || []).forEach((d) => meta.createEl('span', { text: d.label, cls: 'kos-badge' }));
    if (item.related && item.related.length) {
      card.createEl('p', { text: '关联：' + item.related.join(' '), cls: 'kos-excerpt' });
    }
    const actions = card.createDiv({ cls: 'kos-actions' });
    const b = actions.createEl('button', { text: '撤销批准' });
    b.onclick = async () => {
      const reason = window.prompt('撤销理由（必填）', '');
      if (!reason) return;
      const r = await this.plugin.bridge.revoke(item.note_id, reason);
      if (r.ok) { new Notice('已撤销'); await this.render(); }
      else {
        const err = card.createDiv({ cls: 'kos-error' });
        err.setText('撤销失败：' + (r.error || ''));
        err.createEl('button', { text: '重试' }).onclick = () => { err.remove(); b.click(); };
      }
    };
  }

  renderConflict(list, item) {
    const card = list.createDiv({ cls: 'kos-card' });
    card.createEl('h3', { text: '版本冲突：' + (item.note_relpath || item.journal_id) });
    card.createEl('p', { text: item.reason || '', cls: 'kos-excerpt' });
    if (item.pending_observation) {
      card.createEl('p', { text: '还有一个最新版本等待保存，运行一次恢复即可补存。', cls: 'kos-hint' });
    }
    const table = card.createDiv({ cls: 'kos-meta' });
    for (const o of item.observations || []) {
      table.createEl('span', { text: `${o.role} · ${o.bytes}B · ${String(o.sha).slice(0, 8)}`, cls: 'kos-badge' });
    }
    card.createEl('p', {
      text: '当前版本摘要：' + String(item.current_sha || '').slice(0, 12),
      cls: 'kos-hint',
    });
    const actions = card.createDiv({ cls: 'kos-actions' });
    ['current', 'original', 'intended'].forEach((choice) => {
      const b = actions.createEl('button', {
        text: choice === 'current' ? '保留当前' : choice === 'original' ? '回到原始' : '采用建议版本',
      });
      b.onclick = async () => {
        const ok = window.confirm(`确认以「${b.textContent}」为准？会覆盖当前文件内容。`);
        if (!ok) return;
        const r = await this.plugin.bridge.resolve(item.journal_id, choice, item.current_sha);
        if (r.ok) { new Notice('已裁决'); await this.render(); }
        else {
          const err = card.createDiv({ cls: 'kos-error' });
          err.setText('裁决失败：' + (r.error || ''));
          err.createEl('button', { text: '重试' }).onclick = () => { err.remove(); b.click(); };
        }
      };
    });
  }
}

/* ----------------------------------------------------------------- plugin */
module.exports = class KnowledgeOSPlugin extends Plugin {
  async onload() {
    this.settings = Object.assign({}, DEFAULT_SETTINGS, await this.loadData());
    this.bridge = new Bridge(this);
    this.registerView(VIEW_TYPE, (leaf) => new ReviewView(leaf, this));

    this.addRibbonIcon('plus-circle', 'Knowledge OS：快速捕获', () => new CaptureModal(this.app, this).open());
    this.addRibbonIcon('checkmark-done', 'Knowledge OS：审核', () => this.openReviewView());
    this.addRibbonIcon('search', 'Knowledge OS：中文检索', () => new SearchModal(this.app, this).open());

    this.addCommand({ id: 'kos-capture', name: '快速捕获',
      hotkeys: [{ modifiers: ['Mod', 'Shift'], key: 'k' }],
      callback: () => new CaptureModal(this.app, this).open() });
    this.addCommand({ id: 'kos-review', name: '打开审核面板', callback: () => this.openReviewView() });
    this.addCommand({ id: 'kos-search', name: '中文检索', callback: () => new SearchModal(this.app, this).open() });
    this.addCommand({ id: 'kos-stats', name: '查看统计', callback: async () => {
      const res = await this.bridge.run(['stats']);
      new Notice(res.ok ? `笔记 ${res.notes} 条，待审核 ${res.pending} 条`
        : '读取失败：' + (res.error || ''));
    } });

    this.addSettingTab(new KnowledgeOSSettingTab(this.app, this));
    this.app.workspace.onLayoutReady(() => {
      if (!this.bridge.available()) {
        new Notice('Knowledge OS：找不到引擎，请在插件设置里填写「引擎目录」。', 10000);
      }
      if (this.settings.autoOpenReview) this.openReviewView();
    });
  }

  /** Locate tools/bridge.py: explicit setting, then vault, then its parents. */
  resolveEngineRoot() {
    const configured = (this.settings.engineRoot || '').trim();
    if (configured && fs.existsSync(path.join(configured, 'tools', 'bridge.py'))) return configured;
    let dir = this.app.vault.adapter.getBasePath();
    for (let i = 0; i < 4 && dir; i += 1) {
      if (fs.existsSync(path.join(dir, 'tools', 'bridge.py'))) return dir;
      const parent = path.dirname(dir);
      if (parent === dir) break;
      dir = parent;
    }
    return configured || this.app.vault.adapter.getBasePath();
  }

  async openReviewView() {
    const { workspace } = this.app;
    let leaf = workspace.getLeavesOfType(VIEW_TYPE)[0];
    if (!leaf) {
      leaf = workspace.getRightLeaf(false);
      await leaf.setViewState({ type: VIEW_TYPE, active: true });
    }
    workspace.revealLeaf(leaf);
  }

  async refreshReviewView() {
    const leaf = this.app.workspace.getLeavesOfType(VIEW_TYPE)[0];
    if (leaf && leaf.view && leaf.view.render) await leaf.view.render();
  }

  async saveSettings() { await this.saveData(this.settings); }
};

/* --------------------------------------------------------------- settings */
class KnowledgeOSSettingTab extends PluginSettingTab {
  constructor(app, plugin) { super(app, plugin); this.plugin = plugin; }

  display() {
    const { containerEl } = this;
    containerEl.empty();
    containerEl.createEl('h2', { text: 'Knowledge OS 设置' });
    const bridge = this.plugin.bridge;

    containerEl.createEl('p', {
      text: '引擎目录：' + (bridge.available() ? '✅ ' + bridge.root : '❌ 未找到 tools/bridge.py'),
      cls: bridge.available() ? 'kos-hint' : 'kos-error',
    });

    new Setting(containerEl)
      .setName('引擎目录')
      .setDesc('包含 tools/bridge.py 的工程目录。留空则自动从 Vault 目录向上查找。')
      .addText((t) => t.setPlaceholder('E:\\Work\\Knowledge-OS\\Knowledge-OS-Codex')
        .setValue(this.plugin.settings.engineRoot)
        .onChange(async (v) => { this.plugin.settings.engineRoot = v.trim(); await this.plugin.saveSettings(); this.display(); }))
      .addButton((b) => b.setButtonText('自动检测').onClick(async () => {
        this.plugin.settings.engineRoot = '';
        await this.plugin.saveSettings();
        this.display();
        new Notice(bridge.available() ? '已找到：' + bridge.root : '仍未找到引擎');
      }));

    new Setting(containerEl)
      .setName('Python 路径')
      .setDesc('运行 bridge.py 的解释器。')
      .addText((t) => t.setValue(this.plugin.settings.pythonPath)
        .onChange(async (v) => { this.plugin.settings.pythonPath = v.trim() || 'python'; await this.plugin.saveSettings(); }));

    new Setting(containerEl)
      .setName('默认隐私')
      .setDesc('私人（推荐）：任何模型都不得接触。合成：仅用于测试数据。')
      .addDropdown((d) => d.addOption('private', '私人 · 禁止外发')
        .addOption('synthetic', '合成 · 可外发')
        .setValue(this.plugin.settings.defaultPrivacy)
        .onChange(async (v) => { this.plugin.settings.defaultPrivacy = v; await this.plugin.saveSettings(); }));

    new Setting(containerEl)
      .setName('启动后自动打开审核面板')
      .addToggle((t) => t.setValue(this.plugin.settings.autoOpenReview)
        .onChange(async (v) => { this.plugin.settings.autoOpenReview = v; await this.plugin.saveSettings(); }));

    /* ---- engine status + connection test ---- */
    const statusBox = containerEl.createDiv({ cls: 'kos-card' });
    statusBox.createEl('h3', { text: '分类引擎' });
    const paint = async () => {
      statusBox.querySelectorAll('.kos-engine-line').forEach((n) => n.remove());
      const res = await bridge.engine();
      if (!res.ok) {
        statusBox.createEl('p', { text: '无法读取引擎状态：' + (res.error || ''), cls: 'kos-error kos-engine-line' });
        return;
      }
      const line = (text, cls) => statusBox.createEl('p', { text, cls: 'kos-engine-line ' + (cls || '') });
      line(`规则引擎：可用（${res.rule_engine.model_id}）`);
      const local = res.local_model || {};
      line(local.configured
        ? `本地模型：${local.model} @ ${local.base_url}（${local.flavor}）${local.trusts_private ? ' · 已授权处理私人笔记' : ' · 仅处理合成数据'}`
        : '本地模型：未配置（使用规则引擎）', local.configured ? '' : 'kos-hint');
      line(res.remote && res.remote.configured
        ? `远程模型：${res.remote.model || ''} @ ${res.remote.base_url} · 仅合成数据`
        : '远程模型：未配置（未授权出站）', 'kos-hint');
      if (local.loopback && !local.trusts_private) {
        line('提示：localhost 只代表网络路径，不代表模型可信。私人笔记仍需在配置里显式授权 trusts_private。', 'kos-hint');
      }
    };
    paint();

    new Setting(containerEl)
      .setName('测试连接')
      .setDesc('只发送一句测试文本，不发送任何笔记内容。')
      .addButton((b) => b.setButtonText('测试').onClick(async () => {
        b.setButtonText('测试中…');
        const r = await bridge.testModel();
        b.setButtonText('测试');
        new Notice(r.ok ? `连接成功：${r.model} 回复 ${r.reply}`
          : '连接失败：' + (r.error || ''), 8000);
      }))
      .addButton((b) => b.setButtonText('刷新状态').onClick(() => paint()));

    containerEl.createEl('p', {
      text: '隐私：私人笔记在请求构造前就被拒绝；所有建议必须由你点击批准。',
      cls: 'kos-hint',
    });
  }
}
