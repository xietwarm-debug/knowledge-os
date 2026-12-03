/*
 * Knowledge OS V0.2 — Interactive Modals & Embedded Workspace Blocks
 *
 * Pure UI layer: every state transition, privacy gate, taxonomy mutation,
 * library registration, and backup/restore runs through tools/bridge.py.
 */
const path = require('path');

exports.createUI = function createUI(obsidianApi) {
const { Modal, Notice, TFile } = obsidianApi;

const TYPE_LABELS = { idea: '灵感', question: '问题', concept: '概念', source: '资料', research: '研究' };
const FACET_LABELS = { discipline: '学科', technology: '技术', industry: '产业', concept: '概念与方法', issue: '现实议题' };
const UNDERSTANDING_LABELS = { not_assessed: '未自测', can_explain: '能讲清', can_apply: '能应用' };
const VERIFICATION_LABELS = { unverified: '未核实', supported: '有据支持', disputed: '存在争议' };
const READING_LABELS = { unread: '待读', reading: '在读', read: '已读', mastered: '精读完成' };
const MATERIAL_LABELS = { pdf_ebook: 'PDF 与电子书', webpage: '网页与文章', video_course: '视频课程', local_file: '其他本地资料' };
const PROJECT_STATUS_LABELS = { active: '推进中', paused: '暂缓', completed: '已完成' };
const RELATION_LABELS = { related: '相关', example_of: '举例', extends: '延伸', contrasts_with: '对照' };

async function openNoteById(app, noteId, edit = false) {
  for (let attempt = 0; attempt < 6; attempt++) {
    const file = app.vault.getMarkdownFiles().find((f) =>
      app.metadataCache.getFileCache(f)?.frontmatter?.id === noteId);
    if (file instanceof TFile) {
      await app.workspace.getLeaf(false).openFile(file, edit ? { state: { mode: 'source' } } : {});
      return true;
    }
    if (attempt < 5) await new Promise((resolve) => setTimeout(resolve, 180));
  }
  new Notice('笔记暂未出现在索引中，请稍后通过搜索打开。');
  return false;
}

async function openFileByPath(app, relPath, edit = false) {
  for (let attempt = 0; attempt < 6; attempt++) {
    const file = app.vault.getAbstractFileByPath(relPath);
    if (file instanceof TFile) {
      await app.workspace.getLeaf(false).openFile(file, edit ? { state: { mode: 'source' } } : {});
      return true;
    }
    if (attempt < 5) await new Promise((resolve) => setTimeout(resolve, 180));
  }
  return false;
}

async function openExternalLocation(resolved) {
  if (!resolved || !resolved.ok) {
    new Notice('无法定位原始资料：' + (resolved?.error || '请检查登记状态'));
    return;
  }
  if (resolved.kind === 'unavailable') {
    new Notice(resolved.reason || '原件当前离线或未绑定本地文件。', 6000);
    return;
  }
  try {
    const electron = require('electron');
    const shell = electron?.shell || electron?.remote?.shell;
    if (resolved.kind === 'url') {
      if (shell?.openExternal) {
        await shell.openExternal(resolved.url);
        return;
      }
      window.open(resolved.url, '_blank');
      return;
    }
    if (resolved.kind === 'file' && resolved.path) {
      if (shell?.openPath) {
        const err = await shell.openPath(resolved.path);
        if (err) new Notice('无法打开原件：' + err, 6000);
        return;
      }
    }
  } catch (e) {
    // Fallback below
  }
  new Notice('已定位原件：' + (resolved.path || resolved.url), 6000);
}

/* ----------------------------------------------------- Topic Detail Modal */
class TopicDetailModal extends Modal {
  constructor(app, plugin, topicId) {
    super(app);
    this.plugin = plugin;
    this.topicId = topicId;
    this.activeTab = 'all';
  }

  async onOpen() {
    this.modalEl.addClass('kos-modal-wide');
    await this.render();
  }

  async render() {
    const { contentEl } = this;
    contentEl.empty();
    contentEl.createEl('p', { text: '正在加载主题详情…', cls: 'kos-hint' });
    const res = await this.plugin.bridge.topicDetail(this.topicId);
    contentEl.empty();
    if (!res.ok) {
      contentEl.createEl('p', { text: '加载失败：' + (res.error || '未找到主题'), cls: 'kos-error' });
      return;
    }
    const t = res.topic;
    const head = contentEl.createDiv({ cls: 'kos-topic-header' });
    const titleRow = head.createDiv({ cls: 'kos-topic-title-row' });
    titleRow.createEl('h2', { text: t.label });
    titleRow.createEl('span', { text: t.facet_label, cls: `kos-pill kos-facet-${t.facet_kind}` });
    titleRow.createEl('span', {
      text: t.is_accumulated ? '个人已积累主题' : '世界知识导航',
      cls: t.is_accumulated ? 'kos-pill kos-pill-personal' : 'kos-pill kos-pill-nav',
    });

    if (t.scope_note) {
      head.createEl('p', { text: t.scope_note, cls: 'kos-topic-scope' });
    }

    // Domains & synonyms
    const metaGrid = contentEl.createDiv({ cls: 'kos-topic-meta-grid' });
    if (t.domains?.length) {
      const domRow = metaGrid.createDiv({ cls: 'kos-chip-row' });
      domRow.createSpan({ text: '归属领域：', cls: 'kos-meta-label' });
      for (const d of t.domains) {
        const btn = domRow.createEl('button', { text: d.label, cls: 'kos-chip kos-chip-link' });
        btn.onclick = async () => {
          this.close();
          await openFileByPath(this.app, `World/${d.label}.md`);
        };
      }
    }
    if (t.aliases?.length) {
      const aliasRow = metaGrid.createDiv({ cls: 'kos-chip-row' });
      aliasRow.createSpan({ text: '同义词：', cls: 'kos-meta-label' });
      for (const a of t.aliases) aliasRow.createEl('span', { text: a, cls: 'kos-chip' });
    }
    if (t.broader?.length) {
      const row = metaGrid.createDiv({ cls: 'kos-chip-row' });
      row.createSpan({ text: '上位主题：', cls: 'kos-meta-label' });
      for (const b of t.broader) {
        const btn = row.createEl('button', { text: b.label, cls: 'kos-chip kos-chip-link' });
        btn.onclick = () => { this.topicId = b.id; this.activeTab = 'all'; this.render(); };
      }
    }
    if (t.narrower?.length) {
      const row = metaGrid.createDiv({ cls: 'kos-chip-row' });
      row.createSpan({ text: '下位主题：', cls: 'kos-meta-label' });
      for (const n of t.narrower) {
        const btn = row.createEl('button', { text: n.label, cls: 'kos-chip kos-chip-link' });
        btn.onclick = () => { this.topicId = n.id; this.activeTab = 'all'; this.render(); };
      }
    }
    if (t.related?.length) {
      const row = metaGrid.createDiv({ cls: 'kos-chip-row' });
      row.createSpan({ text: '相关主题：', cls: 'kos-meta-label' });
      for (const r of t.related) {
        const btn = row.createEl('button', { text: r.label, cls: 'kos-chip kos-chip-link' });
        btn.onclick = () => { this.topicId = r.id; this.activeTab = 'all'; this.render(); };
      }
    }

    // Actions bar
    const actions = contentEl.createDiv({ cls: 'kos-actions' });
    actions.createEl('button', { text: '在此主题下新建笔记', cls: 'mod-cta' }).onclick = () => {
      this.close();
      new NoteCreateModal(this.app, this.plugin, {
        defaultDomains: (t.domains || []).map((d) => d.id),
        defaultTopics: [t.id],
      }).open();
    };
    actions.createEl('button', { text: '编辑主题信息' }).onclick = () => {
      new TopicFormModal(this.app, this.plugin, {
        mode: 'edit',
        topic: t,
        onSaved: () => this.render(),
      }).open();
    };
    actions.createEl('button', { text: '主题词表管理' }).onclick = () => {
      this.close();
      new TopicManagerModal(this.app, this.plugin).open();
    };

    // Categorized linked notes
    const counts = res.counts || {};
    const tabs = contentEl.createDiv({ cls: 'kos-tabs' });
    [
      ['all', `全部记录 (${counts.total || 0})`],
      ['notes', `知识笔记 (${counts.notes || 0})`],
      ['sources', `资料来源 (${counts.sources || 0})`],
      ['questions', `待解问题 (${counts.questions || 0})`],
      ['research', `研究课题 (${counts.research || 0})`],
    ].forEach(([key, label]) => {
      const b = tabs.createEl('button', {
        text: label,
        cls: this.activeTab === key ? 'kos-tab kos-tab-active' : 'kos-tab',
      });
      b.onclick = () => { this.activeTab = key; this.render(); };
    });

    const list = contentEl.createDiv({ cls: 'kos-list' });
    const items = this.activeTab === 'all' ? (res.notes || []) : ((res.grouped || {})[this.activeTab] || []);
    if (!items.length) {
      list.createEl('p', {
        text: '该分类下还没有记录。不预建空笔记，等你真正记录或归类到本主题时这里会自动汇聚。',
        cls: 'kos-hint',
      });
      return;
    }
    for (const item of items) {
      const card = list.createDiv({ cls: 'kos-mini-card' });
      const top = card.createDiv({ cls: 'kos-mini-card-head' });
      const titleBtn = top.createEl('button', { text: item.title, cls: 'kos-result-title' });
      titleBtn.onclick = async () => {
        this.close();
        if (!(await openFileByPath(this.app, item.path))) await openNoteById(this.app, item.note_id);
      };
      top.createEl('span', { text: item.type_label, cls: `kos-pill kos-type-${item.type}` });
      if (item.excerpt) card.createEl('p', { text: item.excerpt, cls: 'kos-excerpt' });
    }
  }

  onClose() { this.contentEl.empty(); }
}

/* ------------------------------------------------------ Topic Form Modal */
class TopicFormModal extends Modal {
  constructor(app, plugin, opts = {}) {
    super(app);
    this.plugin = plugin;
    this.mode = opts.mode || 'create'; // create | suggest | edit
    this.topic = opts.topic || null;
    this.defaultDomain = opts.defaultDomain || null;
    this.onSaved = opts.onSaved || null;
  }

  async onOpen() {
    this.modalEl.addClass('kos-modal-wide');
    const { contentEl } = this;
    contentEl.empty();
    const titleText = this.mode === 'edit' ? '编辑主题' : this.mode === 'suggest' ? '提交新主题建议' : '新增个人知识主题';
    contentEl.createEl('h2', { text: titleText });

    const domRes = await this.plugin.bridge.domains();
    const topRes = await this.plugin.bridge.topics();
    const domains = domRes.ok ? domRes.domains : [];
    const allTopics = topRes.ok ? topRes.topics : [];

    const nameField = contentEl.createEl('label', { text: '中文名称（必填）', cls: 'kos-field' });
    const nameInput = nameField.createEl('input', { type: 'text', attr: { maxlength: 40, placeholder: '例如：行为金融学、间隔重复' } });
    if (this.topic?.label) nameInput.value = this.topic.label;

    const facetField = contentEl.createEl('label', { text: '五维分面', cls: 'kos-field' });
    const facetSelect = facetField.createEl('select');
    for (const [k, v] of Object.entries(FACET_LABELS)) {
      const opt = facetSelect.createEl('option', { value: k, text: v });
      if ((this.topic?.facet_kind || 'concept') === k) opt.selected = true;
    }

    const domBox = contentEl.createDiv({ cls: 'kos-field' });
    domBox.createEl('span', { text: '归属领域（选 1 到 3 个，支持跨领域）' });
    const chosenDomains = new Set(
      this.topic?.domains?.map((d) => d.id || d) || (this.defaultDomain ? [this.defaultDomain] : ['D01'])
    );
    const domGrid = domBox.createDiv({ cls: 'kos-pill-picker' });
    for (const d of domains) {
      const pill = domGrid.createEl('button', {
        text: d.label,
        cls: chosenDomains.has(d.id) ? 'kos-pick-pill is-selected' : 'kos-pick-pill',
      });
      pill.onclick = () => {
        if (chosenDomains.has(d.id)) {
          chosenDomains.delete(d.id);
        } else {
          if (chosenDomains.size >= 3) { new Notice('最多选择 3 个归属领域。'); return; }
          chosenDomains.add(d.id);
        }
        pill.toggleClass('is-selected', chosenDomains.has(d.id));
      };
    }

    const aliasField = contentEl.createEl('label', { text: '同义词（选填，用逗号或顿号分隔）', cls: 'kos-field' });
    const aliasInput = aliasField.createEl('input', { type: 'text', attr: { placeholder: '例如：Spaced Repetition、间隔复习' } });
    if (this.topic?.aliases?.length) aliasInput.value = this.topic.aliases.join('、');

    const broaderField = contentEl.createEl('label', { text: '上位主题（选填，最多一层上下位）', cls: 'kos-field' });
    const broaderSelect = broaderField.createEl('select');
    broaderSelect.createEl('option', { value: '', text: '无上位主题（独立主题）' });
    const currentBroader = this.topic?.broader?.[0]?.id || '';
    for (const t of allTopics) {
      if (this.topic && t.id === this.topic.id) continue;
      if (t.broader?.length) continue; // enforce max 1-level hierarchy
      const opt = broaderSelect.createEl('option', { value: t.id, text: `${t.label}（${t.facet_label}）` });
      if (t.id === currentBroader) opt.selected = true;
    }

    const scopeField = contentEl.createEl('label', { text: '范围说明（选填，一句话界定边界）', cls: 'kos-field' });
    const scopeInput = scopeField.createEl('textarea', { cls: 'kos-capture-input', attr: { rows: 2, placeholder: '说明该主题涵盖什么、不涵盖什么' } });
    if (this.topic?.scope_note) scopeInput.value = this.topic.scope_note;

    const status = contentEl.createEl('p', { cls: 'kos-hint' });
    const actions = contentEl.createDiv({ cls: 'kos-actions' });
    const submitBtn = actions.createEl('button', {
      text: this.mode === 'edit' ? '保存修改' : this.mode === 'suggest' ? '提交至待审建议池' : '创建并启用主题',
      cls: 'mod-cta',
    });
    actions.createEl('button', { text: '取消' }).onclick = () => this.close();

    submitBtn.onclick = async () => {
      const label = nameInput.value.trim();
      if (!label) { new Notice('请填写主题中文名称。'); return; }
      if (chosenDomains.size === 0) { new Notice('请至少选择一个归属领域。'); return; }
      const aliases = aliasInput.value.split(/[，,、;；]/).map((s) => s.trim()).filter(Boolean);
      const payload = {
        label,
        facet_kind: facetSelect.value,
        domains: Array.from(chosenDomains),
        aliases,
        broader: broaderSelect.value ? [broaderSelect.value] : [],
        scope_note: scopeInput.value.trim(),
      };
      submitBtn.disabled = true;
      status.setText('正在保存…');
      let res;
      if (this.mode === 'edit') res = await this.plugin.bridge.topicUpdate(this.topic.id, payload);
      else if (this.mode === 'suggest') res = await this.plugin.bridge.topicSuggest(payload);
      else res = await this.plugin.bridge.topicCreate(payload);
      submitBtn.disabled = false;
      if (!res.ok) {
        status.setText(res.error || '保存失败');
        status.addClass('kos-error');
        return;
      }
      new Notice(this.mode === 'suggest' ? '已提交主题建议，请在主题管理中批准启用。' : `主题「${label}」已保存。`);
      this.close();
      if (this.onSaved) this.onSaved(res);
      this.plugin.refreshWorkspaceBlocks();
    };
  }

  onClose() { this.contentEl.empty(); }
}

/* --------------------------------------------------- Topic Manager Modal */
class TopicManagerModal extends Modal {
  constructor(app, plugin, initialTab = 'all') {
    super(app);
    this.plugin = plugin;
    this.tab = initialTab;
    this.query = '';
    this.facet = '';
  }

  async onOpen() {
    this.modalEl.addClass('kos-modal-wide');
    await this.render();
  }

  async render() {
    const { contentEl } = this;
    contentEl.empty();
    const head = contentEl.createDiv({ cls: 'kos-modal-head' });
    head.createEl('h2', { text: '主题词表管理' });
    const topBtns = head.createDiv({ cls: 'kos-actions' });
    topBtns.createEl('button', { text: '+ 新增个人主题', cls: 'mod-cta' }).onclick = () => {
      new TopicFormModal(this.app, this.plugin, { mode: 'create', onSaved: () => this.render() }).open();
    };
    topBtns.createEl('button', { text: '提交新主题建议' }).onclick = () => {
      new TopicFormModal(this.app, this.plugin, { mode: 'suggest', onSaved: () => { this.tab = 'staging'; this.render(); } }).open();
    };

    const res = await this.plugin.bridge.topics({ query: this.query || undefined, facet: this.facet || undefined });
    if (!res.ok) {
      contentEl.createEl('p', { text: '加载词表失败：' + (res.error || ''), cls: 'kos-error' });
      return;
    }
    const allTopics = res.topics || [];
    const personal = allTopics.filter((t) => t.is_accumulated);
    const worldNav = allTopics.filter((t) => t.origin === 'world_nav');
    const staging = res.staging || [];

    const tabs = contentEl.createDiv({ cls: 'kos-tabs' });
    [
      ['all', `全部主题 (${allTopics.length})`],
      ['personal', `个人已积累 (${personal.length})`],
      ['world_nav', `世界知识导航 (${worldNav.length})`],
      ['staging', `待审建议 (${staging.length})`],
    ].forEach(([key, label]) => {
      const b = tabs.createEl('button', { text: label, cls: this.tab === key ? 'kos-tab kos-tab-active' : 'kos-tab' });
      b.onclick = () => { this.tab = key; this.render(); };
    });

    if (this.tab !== 'staging') {
      const bar = contentEl.createDiv({ cls: 'kos-filter-bar' });
      const input = bar.createEl('input', { type: 'search', value: this.query, attr: { placeholder: '搜索中文主题名或同义词…' } });
      let timer = null;
      input.oninput = () => {
        this.query = input.value.trim();
        clearTimeout(timer);
        timer = setTimeout(() => this.render(), 220);
      };
      const sel = bar.createEl('select');
      sel.createEl('option', { value: '', text: '全部分面' });
      for (const [k, v] of Object.entries(FACET_LABELS)) {
        const opt = sel.createEl('option', { value: k, text: v });
        if (this.facet === k) opt.selected = true;
      }
      sel.onchange = () => { this.facet = sel.value; this.render(); };
    }

    const list = contentEl.createDiv({ cls: 'kos-list kos-scroll-list' });
    if (this.tab === 'staging') {
      if (!staging.length) {
        list.createEl('p', { text: '当前没有待批准的新主题建议。点击上方「提交新主题建议」可走人工审批流程。', cls: 'kos-hint' });
        return;
      }
      for (const s of staging) {
        const card = list.createDiv({ cls: 'kos-card' });
        const row = card.createDiv({ cls: 'kos-mini-card-head' });
        row.createEl('strong', { text: s.label });
        row.createEl('span', { text: FACET_LABELS[s.facet_kind] || '概念与方法', cls: 'kos-pill' });
        if (s.scope_note) card.createEl('p', { text: s.scope_note, cls: 'kos-excerpt' });
        const act = card.createDiv({ cls: 'kos-actions' });
        act.createEl('button', { text: '批准并启用', cls: 'mod-cta' }).onclick = async () => {
          const r = await this.plugin.bridge.topicApprove(s.proposal_id);
          if (r.ok) { new Notice(`已批准新主题「${s.label}」`); this.render(); this.plugin.refreshWorkspaceBlocks(); }
          else new Notice(r.error || '批准失败');
        };
        act.createEl('button', { text: '拒绝' }).onclick = async () => {
          const r = await this.plugin.bridge.topicReject(s.proposal_id, '暂不纳入词表');
          if (r.ok) { new Notice('已拒绝该主题建议'); this.render(); }
          else new Notice(r.error || '操作失败');
        };
      }
      return;
    }

    const shown = this.tab === 'personal' ? personal : this.tab === 'world_nav' ? worldNav : allTopics;
    if (!shown.length) {
      list.createEl('p', { text: '没有符合条件的主题。', cls: 'kos-hint' });
      return;
    }
    for (const t of shown) {
      const card = list.createDiv({ cls: 'kos-mini-card' });
      const headRow = card.createDiv({ cls: 'kos-mini-card-head' });
      const nameBtn = headRow.createEl('button', { text: t.label, cls: 'kos-result-title' });
      nameBtn.onclick = () => { this.close(); new TopicDetailModal(this.app, this.plugin, t.id).open(); };
      headRow.createEl('span', { text: t.facet_label, cls: `kos-pill kos-facet-${t.facet_kind}` });
      headRow.createEl('span', {
        text: t.note_count ? `${t.note_count} 篇笔记` : (t.origin === 'personal' ? '个人主题' : '导航词表'),
        cls: t.is_accumulated ? 'kos-pill kos-pill-personal' : 'kos-pill kos-pill-nav',
      });
      if (t.domains?.length) {
        const meta = card.createDiv({ cls: 'kos-meta' });
        meta.createSpan({ text: t.domains.map((d) => d.label).join(' · ') });
        if (t.aliases?.length) meta.createSpan({ text: '别名：' + t.aliases.join('、') });
      }
      const act = card.createDiv({ cls: 'kos-actions kos-actions-compact' });
      act.createEl('button', { text: '详情' }).onclick = () => { this.close(); new TopicDetailModal(this.app, this.plugin, t.id).open(); };
      act.createEl('button', { text: '编辑' }).onclick = () => {
        new TopicFormModal(this.app, this.plugin, { mode: 'edit', topic: t, onSaved: () => this.render() }).open();
      };
    }
  }

  onClose() { this.contentEl.empty(); }
}

/* ----------------------------------------------------- Note Create Modal */
class NoteCreateModal extends Modal {
  constructor(app, plugin, opts = {}) {
    super(app);
    this.plugin = plugin;
    this.defaultType = opts.defaultType || 'concept';
    this.workspaceRole = opts.workspaceRole || null;
    this.defaultDomains = opts.defaultDomains || [];
    this.defaultTopics = opts.defaultTopics || [];
  }

  async onOpen() {
    this.modalEl.addClass('kos-modal-wide');
    const { contentEl } = this;
    contentEl.empty();
    const isProject = this.workspaceRole === 'project';
    contentEl.createEl('h2', { text: isProject ? '新建项目记录' : '新建知识笔记' });

    const domRes = await this.plugin.bridge.domains();
    const topRes = await this.plugin.bridge.topics();
    const domains = domRes.ok ? domRes.domains : [];
    const topics = topRes.ok ? topRes.topics : [];

    const titleField = contentEl.createEl('label', { text: '标题（必填）', cls: 'kos-field' });
    const titleInput = titleField.createEl('input', {
      type: 'text',
      attr: { maxlength: 80, placeholder: isProject ? '例如：2026 个人知识体系落地项目' : '例如：峰谷电价与户用储能回报' },
    });

    const typeField = contentEl.createEl('label', { text: '笔记类型', cls: 'kos-field' });
    const typeSelect = typeField.createEl('select');
    const typeOpts = isProject
      ? [['concept', '项目记录（目标 → 知识 → 决策 → 待办）']]
      : [['concept', '概念理解（第二大脑 / 学习中心）'], ['question', '学习问题（提问 → 资料 → 理解）'],
         ['research', '研究课题（问题 → 假设 → 证据与反证 → 结论）'], ['idea', '灵感随记（灵感宇宙）']];
    for (const [k, v] of typeOpts) {
      const opt = typeSelect.createEl('option', { value: k, text: v });
      if (k === this.defaultType) opt.selected = true;
    }

    const templateFor = (kind) => {
      if (isProject) {
        return '## 项目目标\n\n\n## 相关知识与资料\n\n- \n\n## 关键决策\n\n- \n\n## 待办事项\n\n- [ ] \n';
      }
      if (kind === 'question') return '## 我想弄明白的问题\n\n\n## 学习资料与线索\n\n- \n\n## 我的阶段理解\n\n';
      if (kind === 'research') return '## 研究问题\n\n\n## 核心假设\n\n\n## 支持证据\n\n- \n\n## 反证与质疑\n\n- \n\n## 阶段结论\n\n';
      if (kind === 'concept') return '## 用自己的话解释\n\n\n## 适用边界与反例\n\n- \n\n## 关联问题与来源\n\n';
      return '';
    };

    const bodyField = contentEl.createEl('label', { text: '正文内容', cls: 'kos-field' });
    const bodyInput = bodyField.createEl('textarea', { cls: 'kos-capture-input', attr: { rows: 7 } });
    bodyInput.value = templateFor(typeSelect.value);
    typeSelect.onchange = () => {
      if (!bodyInput.dataset.edited) bodyInput.value = templateFor(typeSelect.value);
    };
    bodyInput.oninput = () => { bodyInput.dataset.edited = '1'; };

    // Domain picker
    const domBox = contentEl.createDiv({ cls: 'kos-field' });
    domBox.createEl('span', { text: '所属领域（选填，最多 3 个）' });
    const chosenDomains = new Set(this.defaultDomains);
    const domGrid = domBox.createDiv({ cls: 'kos-pill-picker' });
    for (const d of domains) {
      const pill = domGrid.createEl('button', {
        text: d.label,
        cls: chosenDomains.has(d.id) ? 'kos-pick-pill is-selected' : 'kos-pick-pill',
      });
      pill.onclick = () => {
        if (chosenDomains.has(d.id)) chosenDomains.delete(d.id);
        else if (chosenDomains.size < 3) chosenDomains.add(d.id);
        else { new Notice('最多选择 3 个领域。'); return; }
        pill.toggleClass('is-selected', chosenDomains.has(d.id));
      };
    }

    // Topic picker with filter
    const topBox = contentEl.createDiv({ cls: 'kos-field' });
    topBox.createEl('span', { text: '所属主题（选填，最多 5 个）' });
    const topFilter = topBox.createEl('input', { type: 'search', attr: { placeholder: '输入关键词筛选主题…' } });
    const chosenTopics = new Set(this.defaultTopics);
    const topGrid = topBox.createDiv({ cls: 'kos-pill-picker kos-pill-picker-scroll' });
    const renderTopics = () => {
      topGrid.empty();
      const q = topFilter.value.trim().toLowerCase();
      const filtered = topics.filter((t) =>
        chosenTopics.has(t.id) || !q || t.label.toLowerCase().includes(q) || (t.aliases || []).some((a) => a.toLowerCase().includes(q))
      ).slice(0, 36);
      for (const t of filtered) {
        const pill = topGrid.createEl('button', {
          text: `${t.label}`,
          cls: chosenTopics.has(t.id) ? 'kos-pick-pill is-selected' : 'kos-pick-pill',
        });
        pill.onclick = () => {
          if (chosenTopics.has(t.id)) chosenTopics.delete(t.id);
          else if (chosenTopics.size < 5) chosenTopics.add(t.id);
          else { new Notice('最多选择 5 个主题。'); return; }
          pill.toggleClass('is-selected', chosenTopics.has(t.id));
        };
      }
    };
    topFilter.oninput = renderTopics;
    renderTopics();

    const actions = contentEl.createDiv({ cls: 'kos-actions' });
    const saveBtn = actions.createEl('button', { text: '创建并打开笔记', cls: 'mod-cta' });
    actions.createEl('button', { text: '取消' }).onclick = () => this.close();
    titleInput.focus();

    saveBtn.onclick = async () => {
      const title = titleInput.value.trim();
      if (!title) { new Notice('请先填写标题。'); return; }
      saveBtn.disabled = true;
      const body = `# ${title}\n\n` + bodyInput.value;
      const extra_meta = {};
      if (isProject) {
        extra_meta.workspace_role = 'project';
        extra_meta.project_status = 'active';
      } else if (this.workspaceRole) {
        extra_meta.workspace_role = this.workspaceRole;
      }
      const res = await this.plugin.bridge.createNote({
        title,
        body,
        type: typeSelect.value,
        domains: Array.from(chosenDomains),
        topics: Array.from(chosenTopics),
        privacy: this.plugin.settings.defaultPrivacy === 'synthetic' ? 'synthetic' : 'private',
        extra_meta,
      });
      saveBtn.disabled = false;
      if (!res.ok) { new Notice('创建失败：' + (res.error || '')); return; }
      new Notice(`已创建「${title}」`);
      this.close();
      this.plugin.refreshWorkspaceBlocks();
      if (!(await openFileByPath(this.app, res.path, true))) await openNoteById(this.app, res.note_id, true);
    };
  }

  onClose() { this.contentEl.empty(); }
}

/* ------------------------------------------------------- Note Edit Modal */
class NoteEditModal extends Modal {
  constructor(app, plugin, noteId, onSaved = null) {
    super(app);
    this.plugin = plugin;
    this.noteId = noteId;
    this.onSaved = onSaved;
  }

  async onOpen() {
    this.modalEl.addClass('kos-modal-wide');
    const { contentEl } = this;
    contentEl.empty();
    contentEl.createEl('p', { text: '正在读取笔记信息…', cls: 'kos-hint' });
    const [detail, domRes, topRes] = await Promise.all([
      this.plugin.bridge.noteDetail(this.noteId),
      this.plugin.bridge.domains(),
      this.plugin.bridge.topics(),
    ]);
    contentEl.empty();
    if (!detail.ok) {
      contentEl.createEl('p', { text: '无法读取笔记：' + (detail.error || ''), cls: 'kos-error' });
      return;
    }
    contentEl.createEl('h2', { text: '编辑分类、主题与属性' });
    contentEl.createEl('p', { text: '此处仅更新笔记元数据，你的正文原话不会被修改。', cls: 'kos-hint' });

    const titleField = contentEl.createEl('label', { text: '标题（修改将同步安全重命名并更新所有引用）', cls: 'kos-field' });
    const titleInput = titleField.createEl('input', { type: 'text', value: detail.title, attr: { maxlength: 80 } });

    const row2 = contentEl.createDiv({ cls: 'kos-grid-3' });
    const mkSelect = (parent, label, map, current) => {
      const f = parent.createEl('label', { text: label, cls: 'kos-field' });
      const s = f.createEl('select');
      for (const [k, v] of Object.entries(map)) {
        const o = s.createEl('option', { value: k, text: v });
        if (k === current) o.selected = true;
      }
      return s;
    };
    const typeSel = mkSelect(row2, '笔记类型', TYPE_LABELS, detail.type);
    const undSel = mkSelect(row2, '掌握程度', UNDERSTANDING_LABELS, detail.understanding);
    const verSel = mkSelect(row2, '核实状态', VERIFICATION_LABELS, detail.verification);

    let readSel = null;
    if (detail.type === 'source') {
      readSel = mkSelect(contentEl, '阅读状态', READING_LABELS, detail.reading_status || 'unread');
    }
    let projSel = null;
    if (detail.workspace_role === 'project' || detail.project_status) {
      projSel = mkSelect(contentEl, '项目状态', PROJECT_STATUS_LABELS, detail.project_status || 'active');
    }

    const aliasField = contentEl.createEl('label', { text: '别名（用逗号或顿号分隔，便于中文搜索）', cls: 'kos-field' });
    const aliasInput = aliasField.createEl('input', { type: 'text', value: (detail.aliases || []).join('、') });

    const chosenDomains = new Set((detail.domains || []).map((d) => d.id));
    const domBox = contentEl.createDiv({ cls: 'kos-field' });
    domBox.createEl('span', { text: '所属领域（最多 3 个）' });
    const domGrid = domBox.createDiv({ cls: 'kos-pill-picker' });
    for (const d of (domRes.domains || [])) {
      const pill = domGrid.createEl('button', {
        text: d.label,
        cls: chosenDomains.has(d.id) ? 'kos-pick-pill is-selected' : 'kos-pick-pill',
      });
      pill.onclick = () => {
        if (chosenDomains.has(d.id)) chosenDomains.delete(d.id);
        else if (chosenDomains.size < 3) chosenDomains.add(d.id);
        else { new Notice('最多选择 3 个领域。'); return; }
        pill.toggleClass('is-selected', chosenDomains.has(d.id));
      };
    }

    const chosenTopics = new Set((detail.topics || []).map((t) => t.id));
    const topBox = contentEl.createDiv({ cls: 'kos-field' });
    const topHead = topBox.createDiv({ cls: 'kos-mini-card-head' });
    topHead.createSpan({ text: '所属主题（最多 5 个）' });
    const addTopBtn = topHead.createEl('button', { text: '+ 新增主题' });
    addTopBtn.onclick = () => {
      new TopicFormModal(this.app, this.plugin, {
        mode: 'create',
        defaultDomain: Array.from(chosenDomains)[0],
        onSaved: (created) => {
          if (created?.topic?.id && chosenTopics.size < 5) chosenTopics.add(created.topic.id);
          this.onOpen();
        },
      }).open();
    };
    const topFilter = topBox.createEl('input', { type: 'search', attr: { placeholder: '筛选中文主题…' } });
    const topGrid = topBox.createDiv({ cls: 'kos-pill-picker kos-pill-picker-scroll' });
    const renderTopics = () => {
      topGrid.empty();
      const q = topFilter.value.trim().toLowerCase();
      const shown = (topRes.topics || []).filter((t) =>
        chosenTopics.has(t.id) || !q || t.label.toLowerCase().includes(q) || (t.aliases || []).some((a) => a.toLowerCase().includes(q))
      ).slice(0, 42);
      for (const t of shown) {
        const pill = topGrid.createEl('button', {
          text: t.label,
          cls: chosenTopics.has(t.id) ? 'kos-pick-pill is-selected' : 'kos-pick-pill',
        });
        pill.onclick = () => {
          if (chosenTopics.has(t.id)) chosenTopics.delete(t.id);
          else if (chosenTopics.size < 5) chosenTopics.add(t.id);
          else { new Notice('最多选择 5 个主题。'); return; }
          pill.toggleClass('is-selected', chosenTopics.has(t.id));
        };
      }
    };
    topFilter.oninput = renderTopics;
    renderTopics();

    const actions = contentEl.createDiv({ cls: 'kos-actions' });
    const saveBtn = actions.createEl('button', { text: '保存更改', cls: 'mod-cta' });
    actions.createEl('button', { text: '取消' }).onclick = () => this.close();

    saveBtn.onclick = async () => {
      saveBtn.disabled = true;
      const newTitle = titleInput.value.trim();
      const aliases = aliasInput.value.split(/[，,、;；]/).map((s) => s.trim()).filter(Boolean);
      const changes = {
        type: typeSel.value,
        understanding: undSel.value,
        verification: verSel.value,
        domains: Array.from(chosenDomains),
        topics: Array.from(chosenTopics),
        aliases,
        mark_approved: true,
        reason: '人工编辑分类与属性',
      };
      if (readSel) changes.reading_status = readSel.value;
      if (projSel) changes.project_status = projSel.value;
      const r1 = await this.plugin.bridge.updateNote(this.noteId, changes);
      if (!r1.ok) { saveBtn.disabled = false; new Notice('保存失败：' + (r1.error || '')); return; }
      if (newTitle && newTitle !== detail.title) {
        const r2 = await this.plugin.bridge.renameNote(this.noteId, newTitle);
        if (!r2.ok) new Notice('属性已保存，但重命名失败：' + (r2.error || ''));
      }
      new Notice('已保存笔记分类与属性');
      this.close();
      this.plugin.refreshWorkspaceBlocks();
      if (this.onSaved) this.onSaved();
    };
  }

  onClose() { this.contentEl.empty(); }
}

/* ----------------------------------------------------- Link Manager Modal */
class LinkManagerModal extends Modal {
  constructor(app, plugin, noteId, onChanged = null) {
    super(app);
    this.plugin = plugin;
    this.noteId = noteId;
    this.onChanged = onChanged;
  }

  async onOpen() {
    this.modalEl.addClass('kos-modal-wide');
    await this.render();
  }

  async render() {
    const { contentEl } = this;
    contentEl.empty();
    const detail = await this.plugin.bridge.noteDetail(this.noteId);
    if (!detail.ok) {
      contentEl.createEl('p', { text: '读取关联失败：' + (detail.error || ''), cls: 'kos-error' });
      return;
    }
    contentEl.createEl('h2', { text: `管理知识关联 · ${detail.title}` });

    // Outgoing
    contentEl.createEl('h3', { text: `已建立的关联 (${(detail.outgoing || []).length})` });
    const outBox = contentEl.createDiv({ cls: 'kos-list' });
    if (!(detail.outgoing || []).length) {
      outBox.createEl('p', { text: '暂无主动建立的关联笔记。可在下方搜索并添加。', cls: 'kos-hint' });
    }
    for (const o of detail.outgoing || []) {
      const row = outBox.createDiv({ cls: 'kos-mini-card kos-mini-card-head' });
      const openBtn = row.createEl('button', { text: o.title, cls: 'kos-result-title' });
      openBtn.onclick = async () => { this.close(); await openFileByPath(this.app, o.path); };
      const rmBtn = row.createEl('button', { text: '移除关联' });
      rmBtn.onclick = async () => {
        const r = await this.plugin.bridge.linkRemove(this.noteId, o.note_id);
        if (r.ok) { new Notice('已移除关联'); this.render(); if (this.onChanged) this.onChanged(); }
        else new Notice(r.error || '移除失败');
      };
    }

    // Backlinks
    if ((detail.backlinks || []).length) {
      contentEl.createEl('h3', { text: `反向链接（被这些笔记提及 · ${detail.backlinks.length}）` });
      const backBox = contentEl.createDiv({ cls: 'kos-chip-row' });
      for (const b of detail.backlinks) {
        const btn = backBox.createEl('button', { text: `← ${b.title}`, cls: 'kos-chip kos-chip-link' });
        btn.onclick = async () => { this.close(); await openFileByPath(this.app, b.path); };
      }
    }

    // Add link search
    contentEl.createEl('h3', { text: '添加新关联' });
    const searchRow = contentEl.createDiv({ cls: 'kos-filter-bar' });
    const qInput = searchRow.createEl('input', { type: 'search', attr: { placeholder: '搜索要关联的目标笔记标题或关键词…' } });
    const relSel = searchRow.createEl('select');
    for (const [k, v] of Object.entries(RELATION_LABELS)) relSel.createEl('option', { value: k, text: `关系：${v}` });
    const resultsBox = contentEl.createDiv({ cls: 'kos-list kos-scroll-list' });
    const linkedIds = new Set((detail.outgoing || []).map((x) => x.note_id));

    const runSearch = async () => {
      const r = await this.plugin.bridge.search(qInput.value.trim());
      resultsBox.empty();
      if (!r.ok) return;
      const items = (r.items || []).filter((it) => it.note_id !== this.noteId && !linkedIds.has(it.note_id)).slice(0, 15);
      if (!items.length) {
        resultsBox.createEl('p', { text: '未找到可关联的其他笔记。', cls: 'kos-hint' });
        return;
      }
      for (const it of items) {
        const row = resultsBox.createDiv({ cls: 'kos-mini-card kos-mini-card-head' });
        const left = row.createDiv();
        left.createEl('strong', { text: it.title });
        left.createEl('span', { text: ' ' + it.type_label, cls: 'kos-pill' });
        const addBtn = row.createEl('button', { text: '建立关联', cls: 'mod-cta' });
        addBtn.onclick = async () => {
          const res = await this.plugin.bridge.linkAdd(this.noteId, it.note_id, relSel.value);
          if (res.ok) { new Notice(`已关联「${it.title}」`); this.render(); if (this.onChanged) this.onChanged(); }
          else new Notice(res.error || '关联失败');
        };
      }
    };
    let timer = null;
    qInput.oninput = () => { clearTimeout(timer); timer = setTimeout(runSearch, 200); };
    runSearch();
  }

  onClose() { this.contentEl.empty(); }
}

/* --------------------------------------------------------- Archive Modal */
class ArchiveModal extends Modal {
  constructor(app, plugin) { super(app); this.plugin = plugin; }

  async onOpen() {
    this.modalEl.addClass('kos-modal-wide');
    await this.render();
  }

  async render() {
    const { contentEl } = this;
    contentEl.empty();
    contentEl.createEl('h2', { text: '归档箱 · 安全恢复' });
    contentEl.createEl('p', { text: '已归档的笔记不会出现在日常推荐中，但保留稳定身份与正文，随时可一键恢复到原位置。', cls: 'kos-hint' });
    const res = await this.plugin.bridge.listArchived();
    if (!res.ok) { contentEl.createEl('p', { text: res.error || '读取失败', cls: 'kos-error' }); return; }
    if (!(res.items || []).length) {
      contentEl.createEl('p', { text: '归档箱为空。', cls: 'kos-hint' });
      return;
    }
    const list = contentEl.createDiv({ cls: 'kos-list' });
    for (const item of res.items) {
      const row = list.createDiv({ cls: 'kos-mini-card kos-mini-card-head' });
      const info = row.createDiv();
      info.createEl('strong', { text: item.title });
      info.createEl('span', { text: ' ' + item.type_label, cls: 'kos-pill' });
      const btn = row.createEl('button', { text: '恢复到原目录', cls: 'mod-cta' });
      btn.onclick = async () => {
        const r = await this.plugin.bridge.unarchiveNote(item.note_id);
        if (r.ok) { new Notice(`已恢复「${item.title}」`); this.render(); this.plugin.refreshWorkspaceBlocks(); }
        else new Notice(r.error || '恢复失败');
      };
    }
  }

  onClose() { this.contentEl.empty(); }
}

/* ----------------------------------------------- Register Material Modal */
class RegisterMaterialModal extends Modal {
  constructor(app, plugin, onSaved = null) {
    super(app);
    this.plugin = plugin;
    this.onSaved = onSaved;
  }

  async onOpen() {
    this.modalEl.addClass('kos-modal-wide');
    const { contentEl } = this;
    contentEl.empty();
    contentEl.createEl('h2', { text: '登记私人图书馆资料' });
    contentEl.createEl('p', { text: '原始大文件（PDF、电子书、视频等）保留在库外原位置，知识库仅生成轻量资料卡并记录稳定资产身份。', cls: 'kos-hint' });

    const [domRes, topRes] = await Promise.all([this.plugin.bridge.domains(), this.plugin.bridge.topics()]);
    let selectedType = 'pdf_ebook';
    const typeRow = contentEl.createDiv({ cls: 'kos-pill-picker' });
    const typeBtns = {};
    for (const [k, label] of Object.entries(MATERIAL_LABELS)) {
      const b = typeRow.createEl('button', { text: label, cls: k === selectedType ? 'kos-pick-pill is-selected' : 'kos-pick-pill' });
      typeBtns[k] = b;
      b.onclick = () => {
        selectedType = k;
        for (const [id, el] of Object.entries(typeBtns)) el.toggleClass('is-selected', id === k);
        locInput.placeholder = k === 'webpage' ? 'https://example.com/article' : '粘贴本地文件完整路径，或点右侧「选择文件」';
      };
    }

    const titleField = contentEl.createEl('label', { text: '资料标题（必填）', cls: 'kos-field' });
    const titleInput = titleField.createEl('input', { type: 'text', attr: { maxlength: 80, placeholder: '例如：《设计数据密集型应用》' } });

    const rowMeta = contentEl.createDiv({ cls: 'kos-grid-2' });
    const authorField = rowMeta.createEl('label', { text: '作者 / 讲师 / 来源', cls: 'kos-field' });
    const authorInput = authorField.createEl('input', { type: 'text', attr: { placeholder: '例如：Martin Kleppmann' } });
    const statusField = rowMeta.createEl('label', { text: '阅读状态', cls: 'kos-field' });
    const statusSel = statusField.createEl('select');
    for (const [k, v] of Object.entries(READING_LABELS)) statusSel.createEl('option', { value: k, text: v });

    const locField = contentEl.createDiv({ cls: 'kos-field' });
    locField.createEl('span', { text: '文件位置或网页链接（库外原件路径不会被写入 Markdown 文本）' });
    const locRow = locField.createDiv({ cls: 'kos-filter-bar' });
    const locInput = locRow.createEl('input', { type: 'text', attr: { placeholder: '粘贴本地文件完整路径，或点右侧「选择文件」' } });
    const pickBtn = locRow.createEl('button', { text: '选择本地文件' });
    pickBtn.onclick = () => {
      const picker = document.createElement('input');
      picker.type = 'file';
      picker.onchange = () => {
        const f = picker.files?.[0];
        if (f?.path) {
          locInput.value = f.path;
          if (!titleInput.value.trim()) titleInput.value = path.basename(f.path, path.extname(f.path));
        } else if (f?.name) {
          new Notice('请将文件完整路径粘贴到输入框中。');
        }
      };
      picker.click();
    };

    const chosenDomains = new Set();
    const domBox = contentEl.createDiv({ cls: 'kos-field' });
    domBox.createEl('span', { text: '所属领域（选填，最多 3 个）' });
    const domGrid = domBox.createDiv({ cls: 'kos-pill-picker' });
    for (const d of (domRes.domains || [])) {
      const pill = domGrid.createEl('button', { text: d.label, cls: 'kos-pick-pill' });
      pill.onclick = () => {
        if (chosenDomains.has(d.id)) chosenDomains.delete(d.id);
        else if (chosenDomains.size < 3) chosenDomains.add(d.id);
        else { new Notice('最多选择 3 个领域。'); return; }
        pill.toggleClass('is-selected', chosenDomains.has(d.id));
      };
    }

    const chosenTopics = new Set();
    const topBox = contentEl.createDiv({ cls: 'kos-field' });
    topBox.createEl('span', { text: '关联主题（选填，最多 5 个）' });
    const topFilter = topBox.createEl('input', { type: 'search', attr: { placeholder: '搜索主题…' } });
    const topGrid = topBox.createDiv({ cls: 'kos-pill-picker kos-pill-picker-scroll' });
    const drawTopics = () => {
      topGrid.empty();
      const q = topFilter.value.trim().toLowerCase();
      for (const t of (topRes.topics || []).filter((x) => chosenTopics.has(x.id) || !q || x.label.toLowerCase().includes(q)).slice(0, 30)) {
        const pill = topGrid.createEl('button', { text: t.label, cls: chosenTopics.has(t.id) ? 'kos-pick-pill is-selected' : 'kos-pick-pill' });
        pill.onclick = () => {
          if (chosenTopics.has(t.id)) chosenTopics.delete(t.id);
          else if (chosenTopics.size < 5) chosenTopics.add(t.id);
          else { new Notice('最多选择 5 个主题。'); return; }
          pill.toggleClass('is-selected', chosenTopics.has(t.id));
        };
      }
    };
    topFilter.oninput = drawTopics;
    drawTopics();

    const notesField = contentEl.createEl('label', { text: '初始阅读笔记 / 摘录（选填）', cls: 'kos-field' });
    const notesInput = notesField.createEl('textarea', { cls: 'kos-capture-input', attr: { rows: 3, placeholder: '记录为什么收藏这份资料、关键页码或初步想法…' } });

    const status = contentEl.createEl('p', { cls: 'kos-hint' });
    const actions = contentEl.createDiv({ cls: 'kos-actions' });
    const saveBtn = actions.createEl('button', { text: '登记资料并生成资料卡', cls: 'mod-cta' });
    actions.createEl('button', { text: '取消' }).onclick = () => this.close();
    titleInput.focus();

    saveBtn.onclick = async () => {
      const title = titleInput.value.trim();
      if (!title) { new Notice('请填写资料标题。'); return; }
      saveBtn.disabled = true;
      status.setText('正在登记资产并创建资料卡…');
      const res = await this.plugin.bridge.libraryRegister({
        title,
        material_type: selectedType,
        author: authorInput.value.trim(),
        source_location: locInput.value.trim(),
        domains: Array.from(chosenDomains),
        topics: Array.from(chosenTopics),
        reading_status: statusSel.value,
        notes: notesInput.value.trim(),
        privacy: this.plugin.settings.defaultPrivacy === 'synthetic' ? 'synthetic' : 'private',
      });
      saveBtn.disabled = false;
      if (!res.ok) { status.setText(res.error || '登记失败'); status.addClass('kos-error'); return; }
      new Notice(`已登记资料「${title}」`);
      this.close();
      this.plugin.refreshWorkspaceBlocks();
      if (this.onSaved) this.onSaved(res);
      if (!(await openFileByPath(this.app, res.path))) await openNoteById(this.app, res.note_id);
    };
  }

  onClose() { this.contentEl.empty(); }
}

/* ---------------------------------------------------------- Backup Modal */
class BackupModal extends Modal {
  constructor(app, plugin) { super(app); this.plugin = plugin; }

  async onOpen() {
    this.modalEl.addClass('kos-modal-wide');
    await this.render();
  }

  async render() {
    const { contentEl } = this;
    contentEl.empty();
    contentEl.createEl('h2', { text: '本地安全备份与隔离恢复' });
    contentEl.createEl('p', {
      text: '备份包保存在被 Git 忽略的本地 backups 目录，包含逐文件 SHA-256 校验清单，绝不包含模型密钥。恢复始终写入新的空目录，绝不覆盖当前知识库。',
      cls: 'kos-hint',
    });

    const bar = contentEl.createDiv({ cls: 'kos-actions' });
    const createBtn = bar.createEl('button', { text: '立即创建本地备份', cls: 'mod-cta' });
    const msg = contentEl.createEl('p', { cls: 'kos-hint' });

    createBtn.onclick = async () => {
      createBtn.disabled = true;
      msg.setText('正在打包并计算逐文件 SHA-256 校验…');
      const r = await this.plugin.bridge.backupCreate();
      createBtn.disabled = false;
      if (r.ok) {
        new Notice(`备份完成：${r.file_count} 个文件已校验归档`);
        await this.render();
      } else {
        msg.setText('备份失败：' + (r.error || ''));
        msg.addClass('kos-error');
      }
    };

    const res = await this.plugin.bridge.backupList();
    const list = contentEl.createDiv({ cls: 'kos-list' });
    if (!res.ok || !(res.items || []).length) {
      list.createEl('p', { text: '暂无本地备份记录。点击上方按钮即可创建第一份快照。', cls: 'kos-hint' });
      return;
    }
    for (const item of res.items) {
      const card = list.createDiv({ cls: 'kos-mini-card kos-mini-card-head' });
      const left = card.createDiv();
      left.createEl('strong', { text: item.archive_name });
      left.createEl('div', {
        text: `${item.created_at} · ${item.file_count} 个文件 · ${(item.archive_bytes / 1024).toFixed(1)} KB`,
        cls: 'kos-hint',
      });
      const restoreBtn = card.createEl('button', { text: '隔离恢复并校验' });
      restoreBtn.onclick = async () => {
        const targetDir = path.join(res.backup_dir, 'restored-' + Date.now());
        restoreBtn.disabled = true;
        const rr = await this.plugin.bridge.backupRestore(item.archive_path, targetDir);
        restoreBtn.disabled = false;
        if (rr.ok) {
          new Notice(`隔离恢复成功！已校验 ${rr.verified_files}/${rr.expected_files} 个文件（SHA-256 全部一致）`, 8000);
          msg.setText(`已恢复到隔离目录：${rr.restored_to}`);
        } else {
          new Notice('恢复失败：' + (rr.error || ''), 6000);
        }
      };
    }
  }

  onClose() { this.contentEl.empty(); }
}

/* ------------------------------------------- Embedded Workspace Blocks */
function installBlocks(plugin) {
  const app = plugin.app;

  // 1. Home live status strip
  plugin.registerMarkdownCodeBlockProcessor('kos-home-overview', (_source, el) => {
    const box = el.createDiv({ cls: 'kos-overview-strip' });
    box.createEl('span', { text: '正在读取工作台状态…', cls: 'kos-hint' });
    Promise.all([plugin.bridge.run(['stats']), plugin.bridge.engine()]).then(([st, eng]) => {
      box.empty();
      if (!st.ok) {
        box.createEl('p', { text: '本地引擎未连接，仍可自由阅读和编辑全部 Markdown 笔记。', cls: 'kos-hint' });
        return;
      }
      const modePill = st.vault_mode === 'personal' ? '个人知识库 · 本地私密' : '合成演示库 · 试用体验';
      const topRow = box.createDiv({ cls: 'kos-overview-banner' });
      topRow.createEl('span', { text: modePill, cls: 'kos-pill kos-pill-personal' });
      topRow.createEl('span', { text: eng?.status_label || '本地规则引擎（离线可用）', cls: 'kos-pill kos-pill-nav' });

      const kpis = box.createDiv({ cls: 'kos-kpi-grid' });
      [
        ['知识记录', `${st.notes || 0}`, '全库已登记笔记'],
        ['待审核灵感', `${st.pending || 0}`, '点击审核中心处理'],
        ['已积累主题', `${st.personal_topics || 0} / ${st.topics || 0}`, '个人主题 / 世界导航'],
        ['资料馆藏', `${(st.by_type && st.by_type.source) || 0}`, '原件留库外'],
      ].forEach(([label, val, sub]) => {
        const c = kpis.createDiv({ cls: 'kos-kpi-card' });
        c.createEl('div', { text: val, cls: 'kos-kpi-val' });
        c.createEl('div', { text: label, cls: 'kos-kpi-label' });
        c.createEl('div', { text: sub, cls: 'kos-kpi-sub' });
      });
    });
  });

  // 2. World Map global 5-facet explorer
  plugin.registerMarkdownCodeBlockProcessor('kos-world-explorer', (_source, el) => {
    const root = el.createDiv({ cls: 'kos-panel-block' });
    let state = { query: '', facet: '', origin: 'all' };

    const draw = async () => {
      root.empty();
      const head = root.createDiv({ cls: 'kos-panel-head' });
      head.createEl('strong', { text: '世界知识五维主题导航（区分基础词表与个人已积累主题）' });
      const headBtns = head.createDiv({ cls: 'kos-actions kos-actions-compact' });
      headBtns.createEl('button', { text: '+ 新增主题', cls: 'mod-cta' }).onclick = () =>
        new TopicFormModal(app, plugin, { mode: 'create', onSaved: draw }).open();
      headBtns.createEl('button', { text: '主题管理与审批' }).onclick = () =>
        new TopicManagerModal(app, plugin).open();

      const controls = root.createDiv({ cls: 'kos-filter-bar' });
      const searchIn = controls.createEl('input', { type: 'search', value: state.query, attr: { placeholder: '搜索全部主题中文名、同义词或范围…' } });
      const originSel = controls.createEl('select');
      [['all', '全部主题'], ['personal', '仅看个人已积累主题'], ['world_nav', '世界知识基础导航']].forEach(([k, v]) => {
        const o = originSel.createEl('option', { value: k, text: v });
        if (state.origin === k) o.selected = true;
      });

      const facetTabs = root.createDiv({ cls: 'kos-tabs' });
      [['', '全部分面'], ...Object.entries(FACET_LABELS)].forEach(([k, v]) => {
        const b = facetTabs.createEl('button', { text: v, cls: state.facet === k ? 'kos-tab kos-tab-active' : 'kos-tab' });
        b.onclick = () => { state.facet = k; draw(); };
      });

      const grid = root.createDiv({ cls: 'kos-topic-grid' });
      const res = await plugin.bridge.topics({
        query: state.query || undefined,
        facet: state.facet || undefined,
        origin: state.origin === 'all' ? undefined : state.origin,
      });
      if (!res.ok) {
        grid.createEl('p', { text: '引擎未连接，仍可通过下方十二大领域链接正常浏览。', cls: 'kos-hint' });
        return;
      }
      const list = res.topics || [];
      if (!list.length) {
        grid.createEl('p', { text: '暂无匹配主题。可点击右上角「+ 新增主题」扩展你的个人知识地图。', cls: 'kos-hint' });
      } else {
        for (const t of list.slice(0, 36)) {
          const chip = grid.createEl('button', {
            cls: t.is_accumulated ? 'kos-topic-card is-personal' : 'kos-topic-card',
          });
          const r1 = chip.createDiv({ cls: 'kos-topic-card-top' });
          r1.createSpan({ text: t.label, cls: 'kos-topic-card-name' });
          r1.createSpan({ text: t.facet_label, cls: `kos-pill kos-facet-${t.facet_kind}` });
          const r2 = chip.createDiv({ cls: 'kos-topic-card-sub' });
          r2.createSpan({ text: (t.domains || []).map((d) => d.label).join(' · ') });
          r2.createSpan({ text: t.note_count ? `${t.note_count} 篇` : (t.origin === 'personal' ? '个人' : '导航') });
          chip.onclick = () => new TopicDetailModal(app, plugin, t.id).open();
        }
      }
      let timer = null;
      searchIn.oninput = () => { state.query = searchIn.value.trim(); clearTimeout(timer); timer = setTimeout(draw, 220); };
      originSel.onchange = () => { state.origin = originSel.value; draw(); };
    };
    draw();
  });

  // 3. Per-domain 5-facet topic navigator
  plugin.registerMarkdownCodeBlockProcessor('kos-domain-topics', (source, el) => {
    const domainId = source.trim();
    const root = el.createDiv({ cls: 'kos-panel-block' });
    let state = { facet: '', origin: 'all', query: '' };

    const draw = async () => {
      root.empty();
      const head = root.createDiv({ cls: 'kos-panel-head' });
      head.createEl('strong', { text: '按五维分面探索主题（点击主题查看笔记、资料、问题与研究）' });
      const btns = head.createDiv({ cls: 'kos-actions kos-actions-compact' });
      btns.createEl('button', { text: '+ 新增主题' }).onclick = () =>
        new TopicFormModal(app, plugin, { mode: 'create', defaultDomain: domainId, onSaved: draw }).open();
      btns.createEl('button', { text: '在此领域新建笔记', cls: 'mod-cta' }).onclick = () =>
        new NoteCreateModal(app, plugin, { defaultDomains: [domainId] }).open();

      const tabs = root.createDiv({ cls: 'kos-tabs' });
      [['', '全部'], ...Object.entries(FACET_LABELS)].forEach(([k, v]) => {
        const b = tabs.createEl('button', { text: v, cls: state.facet === k ? 'kos-tab kos-tab-active' : 'kos-tab' });
        b.onclick = () => { state.facet = k; draw(); };
      });

      const bar = root.createDiv({ cls: 'kos-filter-bar' });
      const searchIn = bar.createEl('input', { type: 'search', value: state.query, attr: { placeholder: '筛选本领域主题…' } });
      const originSel = bar.createEl('select');
      [['all', '全部主题'], ['personal', '个人已积累'], ['world_nav', '世界基础导航']].forEach(([k, v]) => {
        const o = originSel.createEl('option', { value: k, text: v });
        if (state.origin === k) o.selected = true;
      });

      const grid = root.createDiv({ cls: 'kos-topic-grid' });
      const res = await plugin.bridge.topics({
        domain: domainId,
        facet: state.facet || undefined,
        query: state.query || undefined,
        origin: state.origin === 'all' ? undefined : state.origin,
      });
      if (!res.ok) {
        grid.createEl('p', { text: '本地引擎未连接。', cls: 'kos-hint' });
        return;
      }
      const list = res.topics || [];
      if (!list.length) {
        grid.createEl('p', { text: '该筛选下暂无主题，可切换到「全部」或点击「+ 新增主题」。', cls: 'kos-hint' });
      } else {
        for (const t of list) {
          const card = grid.createEl('button', { cls: t.is_accumulated ? 'kos-topic-card is-personal' : 'kos-topic-card' });
          const r1 = card.createDiv({ cls: 'kos-topic-card-top' });
          r1.createSpan({ text: t.label, cls: 'kos-topic-card-name' });
          r1.createSpan({ text: t.facet_label, cls: `kos-pill kos-facet-${t.facet_kind}` });
          const r2 = card.createDiv({ cls: 'kos-topic-card-sub' });
          const cross = (t.domains || []).length > 1 ? '跨领域 · ' : '';
          r2.createSpan({ text: cross + (t.aliases?.length ? t.aliases.slice(0, 2).join(' / ') : (t.scope_note || '').slice(0, 24)) });
          r2.createSpan({ text: t.note_count ? `${t.note_count} 篇` : (t.origin === 'personal' ? '个人' : '导航') });
          card.onclick = () => new TopicDetailModal(app, plugin, t.id).open();
        }
      }
      let timer = null;
      searchIn.oninput = () => { state.query = searchIn.value.trim(); clearTimeout(timer); timer = setTimeout(draw, 220); };
      originSel.onchange = () => { state.origin = originSel.value; draw(); };
    };
    draw();
  });

  // 4. Private Library interactive shelf
  plugin.registerMarkdownCodeBlockProcessor('kos-library', (_source, el) => {
    const root = el.createDiv({ cls: 'kos-panel-block' });
    let state = { material_type: '', reading_status: '', query: '' };

    const draw = async () => {
      root.empty();
      const head = root.createDiv({ cls: 'kos-panel-head' });
      head.createEl('strong', { text: '私人图书馆 · 轻量资料登记与阅读闭环' });
      head.createEl('button', { text: '+ 登记新资料', cls: 'mod-cta' }).onclick = () =>
        new RegisterMaterialModal(app, plugin, draw).open();

      const bar = root.createDiv({ cls: 'kos-filter-bar' });
      const searchIn = bar.createEl('input', { type: 'search', value: state.query, attr: { placeholder: '搜索资料标题、作者或摘录…' } });
      const typeSel = bar.createEl('select');
      typeSel.createEl('option', { value: '', text: '全部类型' });
      for (const [k, v] of Object.entries(MATERIAL_LABELS)) {
        const o = typeSel.createEl('option', { value: k, text: v });
        if (state.material_type === k) o.selected = true;
      }
      const readSel = bar.createEl('select');
      readSel.createEl('option', { value: '', text: '全部阅读状态' });
      for (const [k, v] of Object.entries(READING_LABELS)) {
        const o = readSel.createEl('option', { value: k, text: v });
        if (state.reading_status === k) o.selected = true;
      }

      const list = root.createDiv({ cls: 'kos-library-grid' });
      const res = await plugin.bridge.libraryList({
        material_type: state.material_type || undefined,
        reading_status: state.reading_status || undefined,
        query: state.query || undefined,
      });
      if (!res.ok) {
        list.createEl('p', { text: '无法加载图书馆清单。', cls: 'kos-hint' });
        return;
      }
      if (!(res.items || []).length) {
        list.createEl('p', { text: '还没有登记资料。点击右上角「+ 登记新资料」，登记 PDF、电子书、网页文章或视频课程。', cls: 'kos-hint' });
      } else {
        for (const it of res.items) {
          const card = list.createDiv({ cls: 'kos-lib-card' });
          const top = card.createDiv({ cls: 'kos-mini-card-head' });
          const titleBtn = top.createEl('button', { text: it.title, cls: 'kos-result-title' });
          titleBtn.onclick = () => openFileByPath(app, it.path);
          top.createEl('span', { text: it.material_label, cls: 'kos-pill' });
          const meta = card.createDiv({ cls: 'kos-meta' });
          if (it.author) meta.createSpan({ text: `作者：${it.author}` });
          meta.createSpan({ text: `阅读：${it.reading_label}` });
          meta.createSpan({ text: it.can_open ? (it.open_kind === 'url' ? '网页可直达' : '本地原件可用') : '演示/离线摘录' });
          if (it.domains?.length) meta.createSpan({ text: it.domains.map((d) => d.label).join(' · ') });

          const act = card.createDiv({ cls: 'kos-actions kos-actions-compact' });
          const openBtn = act.createEl('button', {
            text: it.open_kind === 'url' ? '打开网页' : '打开原始文件',
            cls: it.can_open ? 'mod-cta' : '',
          });
          openBtn.onclick = async () => {
            const loc = await plugin.bridge.libraryOpen(it.note_id);
            await openExternalLocation(loc);
          };
          act.createEl('button', { text: '阅读笔记' }).onclick = () => openFileByPath(app, it.path);
          act.createEl('button', { text: '关联知识' }).onclick = () =>
            new LinkManagerModal(app, plugin, it.note_id, draw).open();
        }
      }
      let timer = null;
      searchIn.oninput = () => { state.query = searchIn.value.trim(); clearTimeout(timer); timer = setTimeout(draw, 220); };
      typeSel.onchange = () => { state.material_type = typeSel.value; draw(); };
      readSel.onchange = () => { state.reading_status = readSel.value; draw(); };
    };
    draw();
  });

  // 5. Learning / Research / Project / Concept workbenches
  plugin.registerMarkdownCodeBlockProcessor('kos-workbench', (source, el) => {
    const kind = source.trim();
    const box = el.createDiv({ cls: 'kos-panel-block' });
    const configs = {
      learning: {
        flow: '学习闭环：问题 → 学习资料 → 个人理解',
        buttons: [
          ['+ 新建学习问题', 'mod-cta', () => new NoteCreateModal(app, plugin, { defaultType: 'question', workspaceRole: 'learning' }).open()],
          ['+ 登记学习资料', '', () => new RegisterMaterialModal(app, plugin).open()],
          ['+ 写个人概念理解', '', () => new NoteCreateModal(app, plugin, { defaultType: 'concept', workspaceRole: 'learning' }).open()],
        ],
      },
      research: {
        flow: '研究闭环：研究问题 → 假设 → 证据与反证 → 阶段结论',
        buttons: [
          ['+ 新建研究课题', 'mod-cta', () => new NoteCreateModal(app, plugin, { defaultType: 'research', workspaceRole: 'research' }).open()],
          ['+ 登记证据资料', '', () => new RegisterMaterialModal(app, plugin).open()],
          ['+ 提出研究问题', '', () => new NoteCreateModal(app, plugin, { defaultType: 'question', workspaceRole: 'research' }).open()],
        ],
      },
      project: {
        flow: '项目闭环：项目目标 → 相关知识 → 决策 → 待办事项',
        buttons: [
          ['+ 新建项目记录', 'mod-cta', () => new NoteCreateModal(app, plugin, { defaultType: 'concept', workspaceRole: 'project' }).open()],
          ['搜索可复用知识', '', () => plugin.openSearchModal()],
        ],
      },
      concept: {
        flow: '第二大脑：用自己的话沉淀概念、反例与长期心智模型',
        buttons: [
          ['+ 新建概念卡', 'mod-cta', () => new NoteCreateModal(app, plugin, { defaultType: 'concept' }).open()],
          ['主题词表管理', '', () => new TopicManagerModal(app, plugin).open()],
        ],
      },
    };
    const cfg = configs[kind] || configs.concept;
    box.createEl('div', { text: cfg.flow, cls: 'kos-flow-strip' });
    const row = box.createDiv({ cls: 'kos-actions' });
    for (const [text, cls, fn] of cfg.buttons) {
      row.createEl('button', { text, cls }).onclick = fn;
    }

    if (kind === 'project') {
      const projList = box.createDiv({ cls: 'kos-list' });
      const loadProjects = async () => {
        projList.empty();
        const files = app.vault.getMarkdownFiles().filter((f) => {
          const fm = app.metadataCache.getFileCache(f)?.frontmatter;
          return fm && (fm.workspace_role === 'project' || fm.project_status);
        });
        if (!files.length) {
          projList.createEl('p', { text: '还没有项目记录。点击上方「+ 新建项目记录」创建你的第一个项目工作页。', cls: 'kos-hint' });
          return;
        }
        for (const f of files) {
          const fm = app.metadataCache.getFileCache(f)?.frontmatter || {};
          const card = projList.createDiv({ cls: 'kos-mini-card kos-mini-card-head' });
          const left = card.createDiv();
          const btn = left.createEl('button', { text: fm.title || f.basename, cls: 'kos-result-title' });
          btn.onclick = () => app.workspace.getLeaf(false).openFile(f);
          left.createEl('span', { text: ' ' + (PROJECT_STATUS_LABELS[fm.project_status] || '推进中'), cls: 'kos-pill kos-pill-personal' });
          if (fm.id) {
            card.createEl('button', { text: '关联知识' }).onclick = () => new LinkManagerModal(app, plugin, fm.id).open();
          }
        }
      };
      loadProjects();
    }
  });

  // 6. System settings & maintenance panel
  plugin.registerMarkdownCodeBlockProcessor('kos-system-panel', (_source, el) => {
    const box = el.createDiv({ cls: 'kos-panel-block' });
    const statusLine = box.createEl('p', { text: '正在检查运行环境与分类引擎…', cls: 'kos-hint' });
    plugin.bridge.engine().then((r) => {
      if (r.ok) statusLine.setText(`当前引擎状态：${r.status_label || '本地规则引擎（离线可用）'}`);
      else statusLine.setText('本地引擎未连接，请在 Obsidian 设置 → 知识工作台 检查运行环境。');
    });
    const row = box.createDiv({ cls: 'kos-actions' });
    row.createEl('button', { text: '本地备份与隔离恢复', cls: 'mod-cta' }).onclick = () => new BackupModal(app, plugin).open();
    row.createEl('button', { text: '主题词表管理' }).onclick = () => new TopicManagerModal(app, plugin).open();
    row.createEl('button', { text: '归档箱与恢复' }).onclick = () => new ArchiveModal(app, plugin).open();
    row.createEl('button', { text: '测试模型连接' }).onclick = async () => {
      const r = await plugin.bridge.testModel();
      new Notice(r.ok ? `模型连接成功（${r.model}）` : (r.error || '当前未配置模型，已自动降级为本地规则模式'), 6000);
    };
  });
}

  return {
    TYPE_LABELS,
    FACET_LABELS,
    UNDERSTANDING_LABELS,
    VERIFICATION_LABELS,
    READING_LABELS,
    MATERIAL_LABELS,
    PROJECT_STATUS_LABELS,
    RELATION_LABELS,
    openNoteById,
    openFileByPath,
    openExternalLocation,
    TopicDetailModal,
    TopicFormModal,
    TopicManagerModal,
    NoteCreateModal,
    NoteEditModal,
    LinkManagerModal,
    ArchiveModal,
    RegisterMaterialModal,
    BackupModal,
    installBlocks,
  };
};
