/*
 * Knowledge OS — Obsidian 前端 V0.2 (protocol v2+)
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
const obsidianApi = require('obsidian');
const { Plugin, ItemView, Modal, Notice, PluginSettingTab, Setting, TFile } = obsidianApi;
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

const RELATIONS = { related: '相关', example_of: '举例', contrasts_with: '对照', extends: '延伸' };
const ROLES = { current: '当前版本', original: '编辑前', intended: '建议版本', absent: '文件缺失' };

function friendlyError(detail) {
  const message = String(detail || '');
  if (/stale|changed|digest|proposal|版本|变化/i.test(message)) return '笔记或建议已更新，请刷新并重新审核。';
  if (/private|privacy|隐私/i.test(message)) return '当前隐私设置禁止此操作。';
  if (/spawn|ENOENT|bridge|引擎/i.test(message)) return '本地引擎未连接，请在设置中检查运行环境。';
  if (/64 KiB|too long/i.test(message)) return '本次记录过长，请拆成几条笔记。';
  if (/^[\p{Script=Han}0-9A-Za-z，。！？、；：·（）《》\-—\s]+$/u.test(message)) return message;
  return '操作未完成。请刷新后重试，或在设置中检查本地引擎。';
}

function ask(app, title, question, needsText) {
  return new Promise((resolve) => {
    class Decision extends Modal {
      onOpen() {
        this.contentEl.createEl('h2', { text: title });
        this.contentEl.createEl('p', { text: question });
        const input = needsText && this.contentEl.createEl('textarea', { cls: 'kos-capture-input' });
        const row = this.contentEl.createDiv({ cls: 'kos-actions' });
        row.createEl('button', { text: '取消' }).onclick = () => this.close();
        row.createEl('button', { text: '确认', cls: 'mod-cta' }).onclick = () => {
          if (input && !input.value.trim()) { new Notice('请填写理由。'); return; }
          this.answer = input ? input.value.trim() : true;
          this.close();
        };
        if (input) input.focus();
      }
      onClose() { this.contentEl.empty(); resolve(this.answer || null); }
    }
    new Decision(app).open();
  });
}

function detectWindowsPython(configured) {
  const c = (configured || '').trim();
  if (c && c !== 'python' && fs.existsSync(c)) return c;
  if (process.platform === 'win32') {
    const local = process.env.LOCALAPPDATA || '';
    const roaming = process.env.APPDATA || '';
    const candidates = [
      'C:\\Python314\\python.exe',
      'C:\\Python313\\python.exe',
      'C:\\Python312\\python.exe',
      'C:\\Python311\\python.exe',
      path.join(local, 'Programs', 'Python', 'Python313', 'python.exe'),
      path.join(local, 'Programs', 'Python', 'Python312', 'python.exe'),
      path.join(local, 'Programs', 'Python', 'Python311', 'python.exe'),
    ];
    try {
      const uvDir = path.join(roaming, 'uv', 'python');
      if (fs.existsSync(uvDir)) {
        for (const name of fs.readdirSync(uvDir).sort().reverse()) {
          candidates.push(path.join(uvDir, name, 'python.exe'));
        }
      }
    } catch (e) {}
    for (const p of candidates) {
      try { if (fs.existsSync(p)) return p; } catch (e) {}
    }
  }
  return c || 'python';
}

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
      const pyExe = detectWindowsPython(this.plugin.settings.pythonPath);
      const child = spawn(pyExe,
        [this.script(), '--vault', this.vaultPath, ...args],
        { cwd: this.root, env: { ...process.env, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8' } });
      let out = '';
      let err = '';
      const timer = setTimeout(() => { try { child.kill(); } catch (e) {} }, 120000);
      child.stdout.setEncoding('utf8');
      child.stderr.setEncoding('utf8');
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

  runJson(args, obj) { return this.run(args, JSON.stringify(obj || {})); }

  capture(title, body, privacy, type) {
    return this.run(['capture', '--structured', '--privacy', privacy], JSON.stringify({ title, body, type }));
  }
  queue(noteId) { return this.run(noteId ? ['pending', '--note', noteId] : ['pending']); }
  propose(noteId) { return this.run(['propose', '--note', noteId]); }
  review(noteId, proposalId, action, extra) {
    return this.run(['review', '--note', noteId, '--proposal', proposalId, '--action', action, ...(extra || [])]);
  }
  approveEdited(noteId, proposalId, overrides) {
    return this.runJson(['approve-edited', '--note', noteId, '--proposal', proposalId], overrides);
  }
  revoke(noteId, reason) { return this.run(['revoke', '--note', noteId, '--reason', reason]); }
  resolve(journalId, choice, sha) {
    return this.run(['resolve', '--journal', journalId, '--choice', choice, '--expected-sha', sha]);
  }
  search(q, filters = {}) {
    const args = ['search', '--query', q || ''];
    if (filters.type) args.push('--type', filters.type);
    if (filters.domain) args.push('--domain', filters.domain);
    if (filters.topic) args.push('--topic', filters.topic);
    return this.run(args);
  }
  engine() { return this.run(['engine']); }
  saveModelConfig(cfg) { return this.runJson(['save-model-config'], cfg); }
  testModel() { return this.run(['test-model']); }

  // Unified note management
  createNote(payload) { return this.runJson(['create-note'], payload); }
  noteDetail(noteId) { return this.run(['note-detail', '--note', noteId]); }
  updateNote(noteId, changes) { return this.runJson(['update-note', '--note', noteId], changes); }
  renameNote(noteId, title) { return this.runJson(['rename-note', '--note', noteId], { title }); }
  linkAdd(noteId, targetId, relation = 'related') {
    return this.run(['link-add', '--note', noteId, '--target', targetId, '--relation', relation]);
  }
  linkRemove(noteId, targetId) { return this.run(['link-remove', '--note', noteId, '--target', targetId]); }
  archiveNote(noteId) { return this.run(['archive-note', '--note', noteId]); }
  unarchiveNote(noteId) { return this.run(['unarchive-note', '--note', noteId]); }
  listArchived() { return this.run(['list-archived']); }

  // World map & taxonomy
  domains() { return this.run(['domains']); }
  topics(opts = {}) {
    const args = ['topics'];
    if (opts.domain) args.push('--domain', opts.domain);
    if (opts.facet) args.push('--facet', opts.facet);
    if (opts.query) args.push('--query', opts.query);
    if (opts.origin) args.push('--origin', opts.origin);
    return this.run(args);
  }
  topicDetail(topicId) { return this.run(['topic-detail', '--topic', topicId]); }
  topicSuggest(payload) { return this.runJson(['topic-suggest'], payload); }
  topicApprove(proposalId, overrides = null) {
    if (overrides && Object.keys(overrides).length) {
      return this.runJson(['topic-approve', '--proposal', proposalId, '--with-overrides'], overrides);
    }
    return this.run(['topic-approve', '--proposal', proposalId]);
  }
  topicReject(proposalId, reason = '') { return this.run(['topic-reject', '--proposal', proposalId, '--reason', reason]); }
  topicCreate(payload) { return this.runJson(['topic-create'], payload); }
  topicUpdate(topicId, payload) { return this.runJson(['topic-update', '--topic', topicId], payload); }

  // Private library
  libraryList(opts = {}) {
    const args = ['library-list'];
    if (opts.material_type) args.push('--material-type', opts.material_type);
    if (opts.reading_status) args.push('--reading-status', opts.reading_status);
    if (opts.query) args.push('--query', opts.query);
    return this.run(args);
  }
  libraryRegister(payload) { return this.runJson(['library-register'], payload); }
  libraryOpen(noteId) { return this.run(['library-open', '--note', noteId]); }

  // Backup & restore
  backupCreate() { return this.run(['backup-create']); }
  backupList() { return this.run(['backup-list']); }
  backupRestore(archive, target) { return this.run(['backup-restore', '--archive', archive, '--target', target]); }
}

/* ---------------------------------------------------------------- capture */
class CaptureModal extends Modal {
  constructor(app, plugin) {
    super(app);
    this.plugin = plugin;
    this.privacy = plugin.settings.defaultPrivacy === 'synthetic' ? 'synthetic' : 'private';
    this.noteType = 'idea';
    this.busy = false;
  }

  onOpen() {
    const { contentEl } = this;
    contentEl.createEl('h2', { text: '记录灵感' });
    contentEl.createEl('p', {
      text: '直接写下想法、小知识、问题或观察。标题可选，保存后立即可在灵感宇宙浏览，原文绝不被 AI 修改。',
      cls: 'kos-hint',
    });

    // Optional lightweight kind selector (default idea, zero friction)
    const kindRow = contentEl.createDiv({ cls: 'kos-pill-picker' });
    const kindBtns = {};
    [['idea', '灵感 / 观察'], ['question', '问题'], ['concept', '概念草稿']].forEach(([k, label]) => {
      const b = kindRow.createEl('button', { text: label, cls: k === this.noteType ? 'kos-pick-pill is-selected' : 'kos-pick-pill' });
      kindBtns[k] = b;
      b.onclick = () => {
        this.noteType = k;
        for (const [id, el] of Object.entries(kindBtns)) el.toggleClass('is-selected', id === k);
      };
    });

    const titleLabel = contentEl.createEl('label', { text: '标题（选填）', cls: 'kos-field' });
    this.titleInput = titleLabel.createEl('input', { type: 'text', attr: { maxlength: 80, placeholder: '留空时自动用正文首行命名' } });
    const bodyLabel = contentEl.createEl('label', { text: '正文（Ctrl+Enter 快速保存）', cls: 'kos-field' });
    this.input = bodyLabel.createEl('textarea', {
      cls: 'kos-capture-input',
      attr: { rows: 5, placeholder: '随手记下此刻的想法、问题或观察…' },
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
    this.saveBtn = actions.createEl('button', { text: '保存灵感', cls: 'mod-cta' });
    this.saveBtn.onclick = () => this.submit();
    this.editBtn = actions.createEl('button', { text: '保存并继续写' });
    this.editBtn.onclick = () => this.submit(true);
    actions.createEl('button', { text: '取消' }).onclick = () => this.close();
    this.actionsRow = actions;

    this.saveBtn.disabled = this.editBtn.disabled = true;
    this.input.addEventListener('input', () => {
      this.saveBtn.disabled = this.editBtn.disabled = this.busy || !this.input.value.trim();
    });
    this.titleInput.addEventListener('keydown', (evt) => {
      if (evt.key === 'Enter' && !evt.isComposing && evt.keyCode !== 229) {
        evt.preventDefault();
        this.input.focus();
      }
    });
    this.input.addEventListener('keydown', (evt) => {
      if ((evt.metaKey || evt.ctrlKey) && evt.key === 'Enter' && !evt.isComposing && evt.keyCode !== 229) {
        evt.preventDefault();
        this.submit();
      }
    });
  }

  paintPrivacy() {
    const isPrivate = this.privacy === 'private';
    this.privacyBtn.setText(isPrivate ? '🔒 私人 · 禁止外发（默认）' : '合成 · 可用于模型测试');
    this.privacyBtn.toggleClass('kos-private', isPrivate);
  }

  async submit(continueWriting = false) {
    if (this.busy) return;
    const text = this.input.value || '';
    if (!text.trim()) { new Notice('先写点什么再保存。'); return; }
    this.busy = true;
    this.saveBtn.disabled = this.editBtn.disabled = true;
    this.titleInput.readOnly = this.input.readOnly = true;
    this.privacyBtn.disabled = true;
    this.status.setText('正在保存…');
    const res = await this.plugin.bridge.capture(this.titleInput.value, text, this.privacy, this.noteType);
    this.busy = false;
    this.titleInput.readOnly = this.input.readOnly = false;
    this.privacyBtn.disabled = false;
    this.saveBtn.disabled = this.editBtn.disabled = !this.input.value.trim();
    if (res.ok) {
      const feedback = document.createDocumentFragment();
      feedback.createSpan({ text: '灵感已保存　' });
      const open = feedback.createEl('button', { text: '打开笔记' });
      const notice = new Notice(feedback, 10000);
      open.onclick = async () => {
        if (await this.plugin.ui.openNoteById(this.app, res.note_id)) notice.hide();
      };
      this.close();
      this.plugin.refreshWorkspaceBlocks();
      if (continueWriting) {
        if (await this.plugin.ui.openNoteById(this.app, res.note_id, true)) notice.hide();
      } else if (this.plugin.settings.autoOpenReview) {
        await this.plugin.openReviewView(res.note_id);
      } else {
        this.plugin.refreshReviewView();
      }
    } else {
      this.status.setText('保存失败：' + friendlyError(res.error));
      this.status.addClass('kos-error');
    }
  }

  onClose() { this.contentEl.empty(); }
}

/* ----------------------------------------------------------------- search */
class SearchModal extends Modal {
  constructor(app, plugin) {
    super(app);
    this.plugin = plugin;
    this.filterType = '';
    this.filterDomain = '';
  }

  async onOpen() {
    this.modalEl.addClass('kos-modal-wide');
    const { contentEl } = this;
    contentEl.createEl('h2', { text: '全库中文搜索' });
    const bar = contentEl.createDiv({ cls: 'kos-filter-bar' });
    this.input = bar.createEl('input', {
      cls: 'kos-search-input',
      attr: { type: 'search', placeholder: '输入标题、正文、同义词、领域或主题中文词…' },
    });
    const typeSel = bar.createEl('select');
    typeSel.createEl('option', { value: '', text: '全部类型' });
    for (const [k, v] of Object.entries(this.plugin.ui.TYPE_LABELS)) typeSel.createEl('option', { value: k, text: v });
    typeSel.onchange = () => { this.filterType = typeSel.value; this.search(); };

    const domSel = bar.createEl('select');
    domSel.createEl('option', { value: '', text: '全部领域' });
    this.plugin.bridge.domains().then((r) => {
      if (!r.ok) return;
      for (const d of r.domains || []) domSel.createEl('option', { value: d.id, text: d.label });
    });
    domSel.onchange = () => { this.filterDomain = domSel.value; this.search(); };

    this.results = contentEl.createDiv({ cls: 'kos-results kos-scroll-list' });
    this.input.focus();
    let timer = null;
    this.input.addEventListener('input', () => {
      clearTimeout(timer);
      timer = setTimeout(() => this.search(), 200);
    });
    this.search();
  }

  async search() {
    const query = (this.input.value || '').trim();
    const res = await this.plugin.bridge.search(query, {
      type: this.filterType || undefined,
      domain: this.filterDomain || undefined,
    });
    if (!this.results.isConnected) return;
    this.results.empty();
    if (!res.ok) {
      this.results.createEl('p', { text: '检索失败：' + friendlyError(res.error), cls: 'kos-error' });
      return;
    }
    this.results.createEl('p', {
      text: query ? `命中 ${res.count} 条记录` : `共 ${res.count} 条记录（可输入关键词或筛选类型/领域）`,
      cls: 'kos-hint',
    });
    for (const item of res.items || []) {
      const row = this.results.createDiv({ cls: 'kos-result' });
      const top = row.createDiv({ cls: 'kos-mini-card-head' });
      const link = top.createEl('button', { text: item.title, cls: 'kos-result-title' });
      link.onclick = async () => {
        this.close();
        if (!(await this.plugin.ui.openFileByPath(this.app, item.path))) {
          await this.plugin.ui.openNoteById(this.app, item.note_id);
        }
      };
      const badges = top.createDiv({ cls: 'kos-chip-row' });
      badges.createEl('span', { text: item.type_label || '笔记', cls: `kos-pill kos-type-${item.type}` });
      for (const d of item.domains || []) badges.createEl('span', { text: d.label, cls: 'kos-badge' });
      for (const t of item.topics || []) badges.createEl('span', { text: '#' + t.label, cls: 'kos-pill kos-pill-personal' });
      if (item.excerpt) row.createEl('p', { text: item.excerpt, cls: 'kos-excerpt' });
    }
  }

  onClose() { this.contentEl.empty(); }
}

/* ----------------------------------------------------------------- review */
class ReviewView extends ItemView {
  constructor(leaf, plugin) { super(leaf); this.plugin = plugin; this.tab = 'pending'; }

  getViewType() { return VIEW_TYPE; }
  getDisplayText() { return '审核中心'; }
  getIcon() { return 'checkmark-done'; }

  async setState(state, result) { this.focusId = state?.noteId || null; await super.setState(state, result); }
  async onOpen() {
    await this.render();
  }

  async render() {
    const c = this.contentEl;
    c.empty();
    c.addClass('kos-review');
    const header = c.createDiv({ cls: 'kos-panel-head' });
    header.createEl('h2', { text: '审核与整理中心' });
    header.createEl('button', { text: '刷新' }).onclick = () => this.render();

    if (!this.plugin.bridge.available()) {
      const warn = c.createDiv({ cls: 'kos-card kos-error' });
      warn.createEl('p', { text: '本地引擎未连接，仍可浏览已保存的笔记。' });
      warn.createEl('p', { text: '请在 设置 → 知识工作台 检查运行环境。' });
      return;
    }

    const generation = this.generation = (this.generation || 0) + 1;
    const [res, eng, domRes, topRes] = await Promise.all([
      this.plugin.bridge.queue(this.focusId),
      this.plugin.bridge.engine(),
      this.plugin.bridge.domains(),
      this.plugin.bridge.topics(),
    ]);
    if (generation !== this.generation) return;

    this._allDomains = domRes.ok ? (domRes.domains || []) : [];
    this._allTopics = topRes.ok ? (topRes.topics || []) : [];

    // AI / Offline status banner
    const banner = c.createDiv({ cls: 'kos-status-banner' });
    banner.createSpan({ text: eng.ok ? (eng.status_label || '本地规则引擎（离线可用）') : '离线模式：本地规则与手动整理可用' });

    if (!res.ok) {
      const box = c.createDiv({ cls: 'kos-card' });
      box.createEl('p', { text: '读取失败：' + friendlyError(res.error), cls: 'kos-error' });
      box.createEl('button', { text: '重试' }).onclick = () => this.render();
      return;
    }

    if (this.focusId) {
      this.tab = ['conflicts', 'pending', 'deferred', 'published'].find((k) => res.queue[k]?.length) || 'pending';
      const fRow = c.createDiv({ cls: 'kos-row' });
      fRow.createSpan({ text: '正在查看单篇笔记的整理建议', cls: 'kos-hint' });
      fRow.createEl('button', { text: '查看全部记录' }).onclick = () => { this.focusId = null; this.render(); };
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
    const filter = !this.focusId && c.createEl('input', {
      cls: 'kos-search-input',
      attr: { type: 'search', placeholder: '按标题筛选记录…', 'aria-label': '查找审核记录' },
    });
    if (filter) {
      c.insertBefore(filter, list);
      filter.oninput = () => Array.from(list.children).forEach((card) => {
        card.hidden = !card.querySelector('h3')?.textContent.includes(filter.value.trim());
      });
    }
    for (const item of items) {
      if (this.tab === 'conflicts') this.renderConflict(list, item);
      else if (this.tab === 'published') this.renderPublished(list, item);
      else this.renderPending(list, item, this.tab);
    }
  }

  renderPending(list, item, tab) {
    const card = list.createDiv({ cls: 'kos-card' });
    const head = card.createDiv({ cls: 'kos-mini-card-head' });
    const titleEl = head.createEl('h3', { text: item.title });
    titleEl.onclick = () => this.plugin.ui.openNoteById(this.app, item.note_id);
    titleEl.addClass('kos-clickable');

    if (item.suggested_title && item.suggested_title !== item.title) {
      card.createEl('p', { text: '建议标题：' + item.suggested_title, cls: 'kos-hint' });
    }
    const meta = card.createDiv({ cls: 'kos-meta' });
    meta.createSpan({ text: item.privacy === 'private' ? '🔒 私人' : '合成' });
    if (item.model_id) {
      meta.createSpan({ text: item.model_id === 'local-controlled-rules-v1' ? '本地规则建议' : '模型建议' });
    }
    if (item.remote_status && item.remote_status !== 'not_requested') {
      meta.createSpan({
        text: ({ applied: '模型建议可用', failed: '模型不可用 · 已降级本地规则', rejected_by_contract: '模型输出未通过校验 · 已降级本地规则' })[item.remote_status] || '模型状态待确认',
      });
    }
    card.createEl('p', { text: item.excerpt, cls: 'kos-excerpt' });

    if (item.proposal_status === 'rejected' || item.proposal_status === 'consumed') {
      card.createEl('p', {
        text: item.proposal_status === 'rejected'
          ? '已拒绝这份建议，笔记保留在收件箱。' : '这份建议已处理，笔记目前待审核。',
      });
      const act = card.createDiv({ cls: 'kos-actions' });
      const next = act.createEl('button', { text: '重新分析', cls: 'mod-cta' });
      next.onclick = async () => {
        next.disabled = true;
        const result = await this.plugin.bridge.propose(item.note_id);
        if (result.ok) await this.render();
        else { next.disabled = false; new Notice(friendlyError(result.error)); }
      };
      act.createEl('button', { text: '手动编辑分类' }).onclick = () =>
        new this.plugin.ui.NoteEditModal(this.app, this.plugin, item.note_id, () => this.render()).open();
      return;
    }
    if (item.error) {
      card.createEl('p', { text: friendlyError(item.error), cls: 'kos-error' });
      const retry = card.createDiv({ cls: 'kos-actions' });
      retry.createEl('button', { text: '重新分析' }).onclick = () => this.plugin.bridge.propose(item.note_id).then(() => this.render());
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
      item.suggested_topics.forEach((t) => row.createEl('span', { text: t.label, cls: 'kos-pill kos-pill-personal' }));
    }

    const links = item.suggested_links || [];
    const chosen = new Set(links.map((l) => l.target_id));
    const linksBox = card.createDiv({ cls: 'kos-links' });
    if (!links.length) {
      const hasClassification = item.suggested_domains?.length || item.suggested_topics?.length;
      linksBox.createEl('p', {
        text: hasClassification ? '没有候选关联。可以直接只批准分类，或展开下方手动修正。' : '暂未匹配到现成领域或主题。可展开下方手动指定分类，或稍后处理。',
        cls: 'kos-hint',
      });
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
      label.createEl('div', { text: `${RELATIONS[link.relation] || '关联'} · ${link.reason}`, cls: 'kos-reason' });
    }

    // Inline direct correction drawer (P0 Idea Universe: fix wrong domain/topic/type directly!)
    if (tab !== 'deferred') {
      const editDetails = card.createEl('details', { cls: 'kos-inline-edit' });
      editDetails.createEl('summary', { text: '修正分类、主题或类型后批准' });
      const editDomains = new Set((item.suggested_domains || []).map((d) => d.id));
      const editTopics = new Set((item.suggested_topics || []).map((t) => t.id));

      const typeSel = editDetails.createEl('select');
      for (const [k, v] of Object.entries(this.plugin.ui.TYPE_LABELS)) {
        const o = typeSel.createEl('option', { value: k, text: `类型：${v}` });
        if ((item.suggested_type || 'idea') === k) o.selected = true;
      }

      editDetails.createEl('div', { text: '领域（最多 3 个）：', cls: 'kos-hint' });
      const dPicker = editDetails.createDiv({ cls: 'kos-pill-picker' });
      for (const d of this._allDomains || []) {
        const pill = dPicker.createEl('button', {
          text: d.label,
          cls: editDomains.has(d.id) ? 'kos-pick-pill is-selected' : 'kos-pick-pill',
        });
        pill.onclick = () => {
          if (editDomains.has(d.id)) editDomains.delete(d.id);
          else if (editDomains.size < 3) editDomains.add(d.id);
          else { new Notice('最多选择 3 个领域。'); return; }
          pill.toggleClass('is-selected', editDomains.has(d.id));
        };
      }

      editDetails.createEl('div', { text: '主题（最多 5 个）：', cls: 'kos-hint' });
      const tFilter = editDetails.createEl('input', { type: 'search', attr: { placeholder: '筛选中文主题…' } });
      const tPicker = editDetails.createDiv({ cls: 'kos-pill-picker kos-pill-picker-scroll' });
      const drawEditTopics = () => {
        tPicker.empty();
        const q = tFilter.value.trim().toLowerCase();
        for (const t of (this._allTopics || []).filter((x) =>
          editTopics.has(x.id) || !q || x.label.toLowerCase().includes(q)
        ).slice(0, 24)) {
          const pill = tPicker.createEl('button', {
            text: t.label,
            cls: editTopics.has(t.id) ? 'kos-pick-pill is-selected' : 'kos-pick-pill',
          });
          pill.onclick = () => {
            if (editTopics.has(t.id)) editTopics.delete(t.id);
            else if (editTopics.size < 5) editTopics.add(t.id);
            else { new Notice('最多选择 5 个主题。'); return; }
            pill.toggleClass('is-selected', editTopics.has(t.id));
          };
        }
      };
      tFilter.oninput = drawEditTopics;
      drawEditTopics();

      const saveEditBtn = editDetails.createEl('button', { text: '按修正结果保存并批准', cls: 'mod-cta' });
      saveEditBtn.onclick = async () => {
        saveEditBtn.disabled = true;
        const r = await this.plugin.bridge.approveEdited(item.note_id, item.proposal_id, {
          type: typeSel.value,
          domains: Array.from(editDomains),
          topics: Array.from(editTopics),
          accepted_links: Array.from(chosen),
        });
        saveEditBtn.disabled = false;
        if (r.ok) { new Notice('已按修正结果保存'); await this.render(); this.plugin.refreshWorkspaceBlocks(); }
        else new Notice('保存失败：' + friendlyError(r.error));
      };
    }

    const actions = card.createDiv({ cls: 'kos-actions' });
    const btn = (text, cls, fn) => {
      const b = actions.createEl('button', { text, cls });
      b.onclick = async () => {
        b.disabled = true;
        const r = await fn();
        b.disabled = false;
        if (r.ok) { new Notice('已处理：' + text); await this.render(); this.plugin.refreshWorkspaceBlocks(); }
        else {
          const err = card.createDiv({ cls: 'kos-error' });
          err.setText('失败：' + friendlyError(r.error));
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
    btn('重新分析', '', () => this.plugin.bridge.propose(item.note_id));
    btn('全部拒绝', '', async () => {
      const reason = await ask(this.app, '拒绝建议', '请写下拒绝理由。', true);
      if (!reason) return Promise.resolve({ ok: false, error: '拒绝需要理由' });
      return this.plugin.bridge.review(item.note_id, item.proposal_id, 'reject', ['--reason', reason]);
    });
    btn('稍后', '', () => this.plugin.bridge.review(item.note_id, item.proposal_id, 'defer'));
  }

  renderPublished(list, item) {
    const card = list.createDiv({ cls: 'kos-card' });
    const titleEl = card.createEl('h3', { text: item.title, cls: 'kos-clickable' });
    titleEl.onclick = () => this.plugin.ui.openNoteById(this.app, item.note_id);
    const meta = card.createDiv({ cls: 'kos-meta' });
    meta.createSpan({ text: { private: '🔒 私人', synthetic: '合成' }[item.privacy] || '隐私状态未知' });
    if (item.type_label) meta.createEl('span', { text: item.type_label, cls: 'kos-pill' });
    (item.domains || []).forEach((d) => meta.createEl('span', { text: d.label, cls: 'kos-badge' }));
    (item.topics || []).forEach((t) => meta.createEl('span', { text: '#' + t.label, cls: 'kos-pill kos-pill-personal' }));
    if (item.related && item.related.length) {
      card.createEl('p', { text: `已关联 ${item.related.length} 篇笔记`, cls: 'kos-excerpt' });
    }
    const actions = card.createDiv({ cls: 'kos-actions' });
    actions.createEl('button', { text: '修改分类与主题' }).onclick = () =>
      new this.plugin.ui.NoteEditModal(this.app, this.plugin, item.note_id, () => this.render()).open();
    if (item.review_ref) {
      const b = actions.createEl('button', { text: '撤销批准' });
      b.onclick = async () => {
        const reason = await ask(this.app, '撤销批准', '请写下撤销理由。', true);
        if (!reason) return;
        const r = await this.plugin.bridge.revoke(item.note_id, reason);
        if (r.ok) { new Notice('已撤销'); await this.render(); }
        else {
          const err = card.createDiv({ cls: 'kos-error' });
          err.setText('撤销失败：' + friendlyError(r.error));
          err.createEl('button', { text: '重试' }).onclick = () => { err.remove(); b.click(); };
        }
      };
    }
  }

  renderConflict(list, item) {
    const card = list.createDiv({ cls: 'kos-card' });
    card.createEl('h3', { text: '版本冲突：' + (this.plugin.titleFor(item.note_id) || '待核对笔记') });
    card.createEl('p', { text: '笔记出现多个版本，请核对后选择要保留的一份。', cls: 'kos-excerpt' });
    if (item.pending_observation) {
      card.createEl('p', { text: '还有一个最新版本等待保存，运行一次恢复即可补存。', cls: 'kos-hint' });
    }
    const table = card.createDiv({ cls: 'kos-meta' });
    for (const o of item.observations || []) {
      table.createEl('span', { text: `${ROLES[o.role] || '保存版本'} · ${o.bytes} 字节`, cls: 'kos-badge' });
    }
    const previews = card.createEl('details');
    previews.createEl('summary', { text: '阅读各版本内容' });
    previews.ontoggle = async () => {
      if (!previews.open || previews.dataset.loaded) return;
      previews.dataset.loaded = '1';
      const r = await this.plugin.bridge.run(['preview', '--journal', item.journal_id]);
      if (!r.ok) { previews.createEl('p', { text: friendlyError(r.error) }); return; }
      for (const version of r.versions) {
        previews.createEl('h4', { text: ROLES[version.role] || '保存版本' });
        previews.createEl('pre', { text: version.text || '（空文件）' });
      }
    };
    const actions = card.createDiv({ cls: 'kos-actions' });
    ['current', 'original', 'intended'].forEach((choice) => {
      const b = actions.createEl('button', {
        text: choice === 'current' ? '保留当前' : choice === 'original' ? '回到原始' : '采用建议版本',
      });
      b.onclick = async () => {
        const ok = await ask(this.app, '确认保留版本', `选择「${b.textContent}」将覆盖当前文件内容。`, false);
        if (!ok) return;
        const r = await this.plugin.bridge.resolve(item.journal_id, choice, item.current_sha);
        if (r.ok) { new Notice('已裁决'); await this.render(); }
        else {
          const err = card.createDiv({ cls: 'kos-error' });
          err.setText('裁决失败：' + friendlyError(r.error));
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
    const pluginDir = path.join(this.app.vault.adapter.getBasePath(), this.manifest.dir);
    this.ui = require(path.join(pluginDir, 'ui.js')).createUI(obsidianApi);
    require(path.join(pluginDir, 'reader.js')).installReader(this, obsidianApi);
    this.ui.installBlocks(this);
    this.registerView(VIEW_TYPE, (leaf) => new ReviewView(leaf, this));

    this.addRibbonIcon('plus-circle', '知识工作台：记录灵感', () => new CaptureModal(this.app, this).open());
    this.addRibbonIcon('file-plus', '知识工作台：新建笔记', () => new this.ui.NoteCreateModal(this.app, this).open());
    this.addRibbonIcon('checkmark-done', '知识工作台：审核中心', () => this.openReviewView());
    this.addRibbonIcon('search', '知识工作台：搜索笔记', () => this.openSearchModal());
    this.addRibbonIcon('book-open', '知识工作台：登记资料', () => new this.ui.RegisterMaterialModal(this.app, this).open());

    this.addCommand({
      id: 'kos-capture', name: '记录灵感',
      hotkeys: [{ modifiers: ['Mod', 'Shift'], key: 'k' }],
      callback: () => new CaptureModal(this.app, this).open(),
    });
    this.addCommand({ id: 'kos-create-note', name: '新建知识笔记', callback: () => new this.ui.NoteCreateModal(this.app, this).open() });
    this.addCommand({ id: 'kos-review', name: '打开审核中心', callback: () => this.openReviewView() });
    this.addCommand({ id: 'kos-search', name: '搜索笔记', callback: () => this.openSearchModal() });
    this.addCommand({ id: 'kos-topics', name: '主题词表管理', callback: () => new this.ui.TopicManagerModal(this.app, this).open() });
    this.addCommand({ id: 'kos-library-add', name: '登记私人图书馆资料', callback: () => new this.ui.RegisterMaterialModal(this.app, this).open() });
    this.addCommand({ id: 'kos-archive-box', name: '打开归档箱与恢复', callback: () => new this.ui.ArchiveModal(this.app, this).open() });
    this.addCommand({ id: 'kos-backup', name: '本地备份与隔离恢复', callback: () => new this.ui.BackupModal(this.app, this).open() });
    this.addCommand({
      id: 'kos-home', name: '打开中文首页',
      callback: () => this.ui.openFileByPath(this.app, '首页.md'),
    });
    this.addCommand({
      id: 'kos-stats', name: '查看知识库统计',
      callback: async () => {
        const res = await this.bridge.run(['stats']);
        new Notice(res.ok ? `共 ${res.notes} 条记录，待审核 ${res.pending} 条，已积累 ${res.personal_topics} 个主题`
          : '读取失败：' + friendlyError(res.error));
      },
    });

    this.registerMarkdownCodeBlockProcessor('kos-actions', (_source, el) => {
      const row = el.createDiv({ cls: 'kos-actions kos-home-actions' });
      row.createEl('button', { text: '记录灵感', cls: 'mod-cta' }).onclick = () => new CaptureModal(this.app, this).open();
      row.createEl('button', { text: '新建笔记' }).onclick = () => new this.ui.NoteCreateModal(this.app, this).open();
      row.createEl('button', { text: '搜索笔记' }).onclick = () => this.openSearchModal();
      row.createEl('button', { text: '登记资料' }).onclick = () => new this.ui.RegisterMaterialModal(this.app, this).open();
      const review = row.createEl('button', { text: '审核中心' });
      review.onclick = () => this.openReviewView();
      this.bridge.run(['stats']).then((r) => { if (r.ok) review.setText('审核中心（' + r.pending + '）'); });
    });

    this.registerEvent(this.app.workspace.on('file-open', (file) => {
      if (!file || !(file.path === '首页.md' || /^(World|Dashboards)\//.test(file.path))) return;
      const leaf = this.app.workspace.activeLeaf;
      const view = leaf?.getViewState();
      if (view?.type === 'markdown' && view.state?.file === file.path && view.state.mode !== 'preview') {
        void leaf.setViewState({ ...view, state: { ...view.state, mode: 'preview' } });
      }
    }));

    this.addSettingTab(new KnowledgeOSSettingTab(this.app, this));
    this.app.workspace.onLayoutReady(async () => {
      if (!this.settings.homeOpened) {
        const home = this.app.vault.getAbstractFileByPath('首页.md');
        if (home instanceof TFile) {
          await this.app.workspace.getLeaf(false).openFile(home, { state: { mode: 'preview' } });
          this.settings.homeOpened = true;
          await this.saveSettings();
        }
      }
      if (!this.bridge.available()) {
        new Notice('知识工作台：找不到引擎，请在插件设置里填写「引擎目录」。', 10000);
      }
      if (this.settings.autoOpenReview) this.openReviewView();
    });
  }

  openSearchModal() { new SearchModal(this.app, this).open(); }

  refreshWorkspaceBlocks() {
    if (typeof this.refreshReader === 'function') this.refreshReader();
    // Re-render open portal preview leaves gently so counts & cards reflect updates
    for (const leaf of this.app.workspace.getLeavesOfType('markdown')) {
      const f = leaf.view?.file;
      if (f && (f.path === '首页.md' || /^(World|Dashboards)\//.test(f.path))) {
        if (leaf.view?.previewMode?.rerender) leaf.view.previewMode.rerender(true);
      }
    }
  }

  /** Locate tools/bridge.py: explicit setting, then vault, then its parents. */
  resolveEngineRoot() {
    const configured = (this.settings.engineRoot || '').trim();
    if (configured && fs.existsSync(path.join(configured, 'tools', 'bridge.py'))) return configured;
    let dir = this.app.vault.adapter.getBasePath();
    for (let i = 0; i < 5 && dir; i += 1) {
      if (fs.existsSync(path.join(dir, 'tools', 'bridge.py'))) return dir;
      const parent = path.dirname(dir);
      if (parent === dir) break;
      dir = parent;
    }
    return configured || this.app.vault.adapter.getBasePath();
  }

  titleFor(id) {
    const file = this.app.vault.getMarkdownFiles().find((f) => this.app.metadataCache.getFileCache(f)?.frontmatter?.id === id);
    return file && !/^[0-9a-f-]{36}$/i.test(file.basename) ? file.basename : '';
  }

  async registerNative(file) {
    const view = this.app.workspace.activeLeaf?.view;
    if (view?.file?.path === file.path && typeof view.save === 'function') await view.save();
    const out = await this.bridge.run(['register'], file.path);
    if (!out.ok) { new Notice('加入失败：' + friendlyError(out.error)); return null; }
    new Notice('已作为私人笔记加入工作台');
    return out.note_id;
  }

  async openReviewView(noteId = null) {
    const { workspace } = this.app;
    let leaf = workspace.getLeavesOfType(VIEW_TYPE)[0];
    if (!leaf) {
      leaf = workspace.getRightLeaf(false);
      await leaf.setViewState({ type: VIEW_TYPE, active: true, state: { noteId } });
    }
    await workspace.revealLeaf(leaf);
    leaf.view.focusId = noteId;
    await leaf.view.render();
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
    containerEl.createEl('h2', { text: '知识工作台 V0.2 设置' });
    const bridge = this.plugin.bridge;

    containerEl.createEl('p', {
      text: bridge.available() ? '本地引擎已连接 · 离线与基础功能完整可用' : '尚未找到本地引擎，请展开下方运行环境检查目录。',
      cls: bridge.available() ? 'kos-hint' : 'kos-error',
    });

    new Setting(containerEl)
      .setName('日常维护入口')
      .setDesc('无需命令行即可完成备份恢复、词表管理和归档恢复。')
      .addButton((b) => b.setButtonText('本地备份与恢复').setCta().onClick(() => new this.plugin.ui.BackupModal(this.app, this.plugin).open()))
      .addButton((b) => b.setButtonText('主题词表管理').onClick(() => new this.plugin.ui.TopicManagerModal(this.app, this.plugin).open()))
      .addButton((b) => b.setButtonText('归档箱').onClick(() => new this.plugin.ui.ArchiveModal(this.app, this.plugin).open()));

    new Setting(containerEl)
      .setName('默认隐私')
      .setDesc('私人笔记严禁上传至远程模型。合成标签仅用于测试样例。')
      .addDropdown((d) => d.addOption('private', '私人 · 禁止外发（默认）')
        .addOption('synthetic', '合成 · 可用于模型测试')
        .setValue(this.plugin.settings.defaultPrivacy)
        .onChange(async (v) => { this.plugin.settings.defaultPrivacy = v; await this.plugin.saveSettings(); }));

    new Setting(containerEl)
      .setName('启动后自动打开审核面板')
      .addToggle((t) => t.setValue(this.plugin.settings.autoOpenReview)
        .onChange(async (v) => { this.plugin.settings.autoOpenReview = v; await this.plugin.saveSettings(); }));

    /* ---- AI engine status + local model configuration ---- */
    const statusBox = containerEl.createDiv({ cls: 'kos-card' });
    statusBox.createEl('h3', { text: 'AI 分类引擎与隐私边界' });
    const paint = async () => {
      statusBox.querySelectorAll('.kos-engine-line').forEach((n) => n.remove());
      const res = await bridge.engine();
      if (!res.ok) {
        statusBox.createEl('p', { text: '无法读取引擎状态：' + friendlyError(res.error), cls: 'kos-error kos-engine-line' });
        return;
      }
      const line = (text, cls) => statusBox.createEl('p', { text, cls: 'kos-engine-line ' + (cls || '') });
      line('当前状态：' + (res.status_label || '本地规则引擎（离线可用）'));
      const local = res.local_model || {};
      line(local.configured
        ? `本机模型：${local.model}（${local.base_url}）${local.trusts_private ? ' · 已授权处理私人笔记' : ' · 未授权私人笔记'}`
        : '本机模型：未配置（使用本地规则引擎与手动整理）', local.configured ? '' : 'kos-hint');
      line(res.remote && res.remote.configured
        ? `远程反代网关：已配置（仅允许合成测试数据，严禁发送私人内容）`
        : '远程反代网关：未配置（零网络出站）', 'kos-hint');

      // Populate local model settings inputs if present
      if (urlInput) urlInput.value = local.base_url || '';
      if (modelInput) modelInput.value = local.model || '';
      if (flavorSel) flavorSel.value = local.flavor || 'ollama';
      if (trustToggle) trustToggle.checked = !!local.trusts_private;
    };

    const localForm = containerEl.createEl('details');
    localForm.createEl('summary', { text: '配置本机推理模型（Ollama / llama.cpp，选配）' });
    localForm.createEl('p', {
      text: '仅当你在本机运行了 Ollama 或兼容 OpenAI 接口的本地模型时填写；留空则完全离线使用本地规则。私人内容绝不会发往远程服务器。',
      cls: 'kos-hint',
    });
    const urlField = localForm.createEl('label', { text: '本机地址（例如 http://127.0.0.1:11434）', cls: 'kos-field' });
    const urlInput = urlField.createEl('input', { type: 'text', attr: { placeholder: 'http://127.0.0.1:11434' } });
    const modelField = localForm.createEl('label', { text: '模型名称（例如 qwen2.5:7b）', cls: 'kos-field' });
    const modelInput = modelField.createEl('input', { type: 'text', attr: { placeholder: 'qwen2.5:7b' } });
    const flavorField = localForm.createEl('label', { text: '接口协议', cls: 'kos-field' });
    const flavorSel = flavorField.createEl('select');
    flavorSel.createEl('option', { value: 'ollama', text: 'Ollama 原生 (/api/chat)' });
    flavorSel.createEl('option', { value: 'openai', text: 'OpenAI 兼容 (/v1/chat/completions)' });
    const trustRow = localForm.createEl('label', { cls: 'kos-row' });
    const trustToggle = trustRow.createEl('input', { attr: { type: 'checkbox' } });
    trustRow.createSpan({ text: '我确认该模型仅运行在本机（127.0.0.1），明确授权其处理我的私人笔记' });
    const saveLocalBtn = localForm.createEl('button', { text: '保存本机模型配置', cls: 'mod-cta' });
    saveLocalBtn.onclick = async () => {
      const r = await bridge.saveModelConfig({
        base_url: urlInput.value.trim(),
        model: modelInput.value.trim(),
        flavor: flavorSel.value,
        trusts_private: trustToggle.checked,
      });
      if (r.ok) { new Notice('已更新本机模型配置'); paint(); }
      else new Notice('保存失败：' + friendlyError(r.error), 6000);
    };

    paint();

    new Setting(containerEl)
      .setName('测试模型连接')
      .setDesc('只发送一句测试文本，绝不发送任何笔记内容。')
      .addButton((b) => b.setButtonText('测试连接').onClick(async () => {
        b.setButtonText('测试中…');
        const r = await bridge.testModel();
        b.setButtonText('测试连接');
        new Notice(r.ok ? `连接成功（${r.model}）` : '连接不可用：' + friendlyError(r.error), 8000);
      }))
      .addButton((b) => b.setButtonText('刷新状态').onClick(() => paint()));

    const advanced = containerEl.createEl('details');
    advanced.createEl('summary', { text: '高级设置 · 本地运行环境路径' });
    new Setting(advanced)
      .setName('工作台引擎目录')
      .setDesc('默认自动查找。仅在移动过工程目录后填写。')
      .addText((t) => t.setPlaceholder('自动查找')
        .setValue(this.plugin.settings.engineRoot)
        .onChange(async (v) => { this.plugin.settings.engineRoot = v.trim(); await this.plugin.saveSettings(); }))
      .addButton((b) => b.setButtonText('自动检测').onClick(async () => {
        this.plugin.settings.engineRoot = '';
        await this.plugin.saveSettings();
        this.display();
        new Notice(bridge.available() ? '已找到引擎：' + bridge.root : '仍未找到引擎');
      }));

    new Setting(advanced)
      .setName('Python 运行程序')
      .setDesc('留空或 python 时会自动检测本机 Python 3.10+。')
      .addText((t) => t.setValue(this.plugin.settings.pythonPath)
        .onChange(async (v) => { this.plugin.settings.pythonPath = v.trim() || 'python'; await this.plugin.saveSettings(); }));
  }
}
