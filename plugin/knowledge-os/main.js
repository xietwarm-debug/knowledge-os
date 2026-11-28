/*
 * Knowledge OS — Obsidian 前端。
 *
 * 这一层只做界面：捕获、审核、检索。分类、去重、审批门禁、原文保护
 * 全部由 tools/bridge.py 调用的引擎完成，插件不复制任何安全逻辑，
 * 因此 UI 无法绕过隐私门禁或人工批准。
 *
 * 无构建步骤：Obsidian 直接加载本文件（CommonJS）。
 */
const { Plugin, ItemView, Modal, Notice, PluginSettingTab, Setting, TFile } = require('obsidian');
const { execFile } = require('child_process');
const path = require('path');

const VIEW_TYPE = 'knowledge-os-review';
const DEFAULT_SETTINGS = {
  engineRoot: '',
  pythonPath: 'python',
  autoOpenReview: false,
};

/* ---------------------------------------------------------------- bridge */
class Bridge {
  constructor(plugin) {
    this.plugin = plugin;
  }

  get root() {
    const configured = (this.plugin.settings.engineRoot || '').trim();
    return configured || this.plugin.app.vault.adapter.getBasePath();
  }

  get vaultPath() {
    return this.plugin.app.vault.adapter.getBasePath();
  }

  run(args) {
    const script = path.join(this.root, 'tools', 'bridge.py');
    return new Promise((resolve) => {
      execFile(
        this.plugin.settings.pythonPath || 'python',
        [script, '--vault', this.vaultPath, ...args],
        { cwd: this.root, env: { ...process.env, PYTHONUTF8: '1' }, timeout: 120000 },
        (error, stdout, stderr) => {
          const text = (stdout || '').trim();
          if (!text) {
            resolve({ ok: false, error: (stderr || String(error || '引擎没有返回结果')).slice(0, 400) });
            return;
          }
          try {
            resolve(JSON.parse(text));
          } catch (e) {
            resolve({ ok: false, error: '无法解析引擎输出: ' + text.slice(0, 200) });
          }
        }
      );
    });
  }

  capture(text, privacy) {
    return this.run(['capture', '--text', text, '--privacy', privacy]);
  }
  pending() {
    return this.run(['pending']);
  }
  review(noteId, flags) {
    return this.run(['review', '--note', noteId, ...flags]);
  }
  search(query) {
    return this.run(['search', '--query', query]);
  }
  stats() {
    return this.run(['stats']);
  }
}

/* ---------------------------------------------------------------- capture */
class CaptureModal extends Modal {
  constructor(app, plugin) {
    super(app);
    this.plugin = plugin;
    this.privacy = 'synthetic';
  }

  onOpen() {
    const { contentEl } = this;
    contentEl.createEl('h2', { text: '快速捕获' });
    contentEl.createEl('p', {
      text: '一句话记下来。原文照原样保存，稍后审核。',
      cls: 'kos-hint',
    });

    this.input = contentEl.createEl('textarea', {
      cls: 'kos-capture-input',
      attr: { rows: 4, placeholder: '为什么一家店一直盈利却没钱发工资？' },
    });
    this.input.focus();

    const row = contentEl.createDiv({ cls: 'kos-row' });
    row.createSpan({ text: '隐私：' });
    this.privacyBtn = row.createEl('button', { text: '合成 / 可外发' });
    this.privacyBtn.onclick = () => {
      this.privacy = this.privacy === 'synthetic' ? 'private' : 'synthetic';
      this.privacyBtn.setText(
        this.privacy === 'synthetic' ? '合成 / 可外发' : '私人 / 禁止外发'
      );
      this.privacyBtn.toggleClass('kos-private', this.privacy === 'private');
    };

    const actions = contentEl.createDiv({ cls: 'kos-actions' });
    const save = actions.createEl('button', { text: '存入 Inbox', cls: 'mod-cta' });
    save.onclick = () => this.submit();
    actions.createEl('button', { text: '取消' }).onclick = () => this.close();

    this.input.addEventListener('keydown', (evt) => {
      if ((evt.metaKey || evt.ctrlKey) && evt.key === 'Enter') this.submit();
    });
  }

  async submit() {
    const text = (this.input.value || '').trim();
    if (!text) {
      new Notice('先写点什么再保存。');
      return;
    }
    const res = await this.plugin.bridge.capture(text, this.privacy);
    if (res.ok) {
      new Notice('已捕获：' + text.slice(0, 24));
      this.close();
      this.plugin.refreshReviewView();
      if (this.plugin.settings.autoOpenReview) this.plugin.openReviewView();
    } else {
      new Notice('保存失败：' + (res.error || '未知错误'), 8000);
    }
  }

  onClose() {
    this.contentEl.empty();
  }
}

/* ----------------------------------------------------------------- search */
class SearchModal extends Modal {
  constructor(app, plugin) {
    super(app);
    this.plugin = plugin;
  }

  onOpen() {
    const { contentEl } = this;
    contentEl.createEl('h2', { text: '中文检索' });
    this.input = contentEl.createEl('input', {
      cls: 'kos-search-input',
      attr: { type: 'text', placeholder: '输入关键词，例如：现金流' },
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
      link.onclick = () => {
        const match = this.app.vault.getMarkdownFiles().find((f) => {
          const cache = this.app.metadataCache.getFileCache(f);
          return cache && cache.frontmatter && cache.frontmatter.id === item.note_id;
        });
        if (match instanceof TFile) {
          this.app.workspace.getLeaf(false).openFile(match);
          this.close();
        }
      };
      row.createEl('p', { text: item.excerpt || '', cls: 'kos-excerpt' });
    }
  }

  onClose() {
    this.contentEl.empty();
  }
}

/* ----------------------------------------------------------------- review */
class ReviewView extends ItemView {
  constructor(leaf, plugin) {
    super(leaf);
    this.plugin = plugin;
  }

  getViewType() {
    return VIEW_TYPE;
  }
  getDisplayText() {
    return 'Knowledge OS 审核';
  }
  getIcon() {
    return 'checkmark-done';
  }

  async onOpen() {
    this.render();
  }

  async render() {
    const container = this.contentEl;
    container.empty();
    container.addClass('kos-review');
    container.createEl('h2', { text: '待审核' });

    const res = await this.plugin.bridge.pending();
    if (!res.ok) {
      container.createEl('p', { text: '无法读取待审核队列：' + (res.error || ''), cls: 'kos-error' });
      return;
    }
    container.createEl('p', { text: `共 ${res.count} 条待审核。`, cls: 'kos-hint' });
    if (!res.count) {
      container.createEl('p', { text: '没有待审核记录。捕获新想法后会出现在这里。' });
      return;
    }

    for (const item of res.items) {
      const card = container.createDiv({ cls: 'kos-card' });
      card.createEl('h3', { text: item.title });
      if (item.suggested_title && item.suggested_title !== item.title) {
        card.createEl('p', { text: '建议标题：' + item.suggested_title, cls: 'kos-suggested-title' });
      }
      card.createEl('p', { text: item.excerpt, cls: 'kos-excerpt' });
      if (item.error) {
        card.createEl('p', { text: '⚠ ' + item.error, cls: 'kos-error' });
        continue;
      }

      const meta = card.createDiv({ cls: 'kos-meta' });
      meta.createSpan({ text: '领域：' + (item.suggested_domains || []).join(', ') || '（无）' });
      meta.createSpan({ text: ' 模型：' + (item.model_id || 'local') });
      if (item.remote_status && item.remote_status !== 'not_requested') {
        meta.createSpan({ text: ' 远程：' + item.remote_status });
      }

      const links = card.createDiv({ cls: 'kos-links' });
      const chosen = new Set();
      if (!item.suggested_links || !item.suggested_links.length) {
        links.createEl('p', { text: '没有候选关联（可以只批准分类）。', cls: 'kos-hint' });
      }
      for (const link of item.suggested_links || []) {
        const label = links.createEl('label', { cls: 'kos-link' });
        const box = label.createEl('input', { attr: { type: 'checkbox' } });
        box.checked = true;
        box.onchange = () => {
          if (box.checked) chosen.add(link.target_id);
          else chosen.delete(link.target_id);
        };
        chosen.add(link.target_id);
        label.createSpan({ text: ` ${link.title} · ${link.relation}` });
        label.createEl('div', { text: link.reason || '', cls: 'kos-reason' });
      }

      const actions = card.createDiv({ cls: 'kos-actions' });
      actions.createEl('button', { text: '批准所选', cls: 'mod-cta' }).onclick = async () => {
        const flags = chosen.size === (item.suggested_links || []).length
          ? ['--accept-all']
          : ['--accept', Array.from(chosen).join(',')];
        await this.act(item.note_id, flags);
      };
      actions.createEl('button', { text: '全部拒绝' }).onclick = async () => {
        const reason = window.prompt('拒绝理由（必填）', '语义不匹配');
        if (!reason) return;
        await this.act(item.note_id, ['--reject', reason]);
      };
      actions.createEl('button', { text: '稍后' }).onclick = () => this.act(item.note_id, ['--defer']);
    }
  }

  async act(noteId, flags) {
    const res = await this.plugin.bridge.review(noteId, flags);
    if (res.ok) {
      new Notice('已处理：' + res.action);
    } else {
      new Notice('处理失败：' + (res.error || ''), 8000);
    }
    await this.render();
  }
}

/* ----------------------------------------------------------------- plugin */
module.exports = class KnowledgeOSPlugin extends Plugin {
  async onload() {
    this.settings = Object.assign({}, DEFAULT_SETTINGS, await this.loadData());
    this.bridge = new Bridge(this);

    this.registerView(VIEW_TYPE, (leaf) => new ReviewView(leaf, this));

    this.addRibbonIcon('plus-circle', 'Knowledge OS：快速捕获', () => {
      new CaptureModal(this.app, this).open();
    });
    this.addRibbonIcon('checkmark-done', 'Knowledge OS：审核', () => this.openReviewView());
    this.addRibbonIcon('search', 'Knowledge OS：中文检索', () => {
      new SearchModal(this.app, this).open();
    });

    this.addCommand({
      id: 'kos-capture',
      name: '快速捕获',
      hotkeys: [{ modifiers: ['Mod', 'Shift'], key: 'k' }],
      callback: () => new CaptureModal(this.app, this).open(),
    });
    this.addCommand({
      id: 'kos-review',
      name: '打开审核面板',
      callback: () => this.openReviewView(),
    });
    this.addCommand({
      id: 'kos-search',
      name: '中文检索',
      callback: () => new SearchModal(this.app, this).open(),
    });
    this.addCommand({
      id: 'kos-stats',
      name: '查看统计',
      callback: async () => {
        const res = await this.bridge.stats();
        new Notice(res.ok
          ? `笔记 ${res.notes} 条，待审核 ${res.pending} 条`
          : '读取失败：' + (res.error || ''));
      },
    });

    this.addSettingTab(new KnowledgeOSSettingTab(this.app, this));

    this.app.workspace.onLayoutReady(() => {
      if (this.settings.autoOpenReview) this.openReviewView();
    });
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

  async saveSettings() {
    await this.saveData(this.settings);
  }
};

/* --------------------------------------------------------------- settings */
class KnowledgeOSSettingTab extends PluginSettingTab {
  constructor(app, plugin) {
    super(app, plugin);
    this.plugin = plugin;
  }

  display() {
    const { containerEl } = this;
    containerEl.empty();
    containerEl.createEl('h2', { text: 'Knowledge OS 设置' });

    new Setting(containerEl)
      .setName('引擎目录')
      .setDesc('包含 tools/bridge.py 的工程目录。留空则使用当前 Vault 目录。')
      .addText((text) =>
        text
          .setPlaceholder('E:\\Work\\Knowledge-OS\\Knowledge-OS-Codex')
          .setValue(this.plugin.settings.engineRoot)
          .onChange(async (value) => {
            this.plugin.settings.engineRoot = value.trim();
            await this.plugin.saveSettings();
          })
      );

    new Setting(containerEl)
      .setName('Python 路径')
      .setDesc('运行 bridge.py 的解释器。')
      .addText((text) =>
        text
          .setValue(this.plugin.settings.pythonPath)
          .onChange(async (value) => {
            this.plugin.settings.pythonPath = value.trim() || 'python';
            await this.plugin.saveSettings();
          })
      );

    new Setting(containerEl)
      .setName('启动后自动打开审核面板')
      .addToggle((toggle) =>
        toggle.setValue(this.plugin.settings.autoOpenReview).onChange(async (value) => {
          this.plugin.settings.autoOpenReview = value;
          await this.plugin.saveSettings();
        })
      );

    containerEl.createEl('p', {
      text: '隐私：私人记录不会发送到任何模型；所有建议必须由你点击批准。',
      cls: 'kos-hint',
    });
  }
}
