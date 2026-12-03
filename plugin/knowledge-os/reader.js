/* Render derived navigation & management ribbon outside the Markdown editor. Never rewrite the note body. */
exports.installReader = function installReader(plugin, obsidianApi) {
  const { Notice } = obsidianApi;
  const { workspace, metadataCache, vault } = plugin.app;
  const sections = new Map();
  let domains = new Map();
  let topics = new Map();
  const ui = plugin.ui;

  async function loadTaxonomy() {
    try {
      const reg = JSON.parse(await vault.adapter.read('System/taxonomy.json'));
      domains = new Map((reg.domains || []).map((d) => [d.id, d.label]));
      topics = new Map((reg.approved_topics || []).map((t) => [t.id, t.label]));
    } catch (e) {
      // ignore if unreadable
    }
  }

  function render() {
    for (const panel of sections.values()) panel.remove();
    sections.clear();
    for (const leaf of workspace.getLeavesOfType('markdown')) {
      const view = leaf.view;
      const file = view.file;
      if (!file || !/^(Inbox|Notes|Sources)\/[^/]+\.md$/i.test(file.path)) continue;
      const meta = metadataCache.getFileCache(file)?.frontmatter || {};
      const panel = document.createElement('section');
      panel.className = 'kos-reader';
      view.containerEl.insertBefore(panel, view.contentEl);
      sections.set(leaf, panel);

      const topRow = panel.createDiv({ cls: 'kos-reader-row' });
      topRow.createEl('strong', { text: typeof meta.title === 'string' && meta.title.trim() ? meta.title : file.basename });

      if (!meta.id) {
        if (file.parent?.path === 'Inbox') {
          topRow.createEl('button', { text: '加入工作台', cls: 'mod-cta' }).onclick = async () => {
            const id = await plugin.registerNative(file);
            if (id) await plugin.openReviewView(id);
          };
        }
        continue;
      }

      // Chinese badges (never show raw IDs or English enums)
      if (meta.type) {
        topRow.createEl('span', { text: ui.TYPE_LABELS[meta.type] || '笔记', cls: `kos-pill kos-type-${meta.type}` });
      }
      for (const id of Array.isArray(meta.domains) ? meta.domains : []) {
        const name = domains.get(id);
        if (name) {
          const domBtn = topRow.createEl('button', { text: name, cls: 'kos-badge kos-badge-btn' });
          domBtn.onclick = () => ui.openFileByPath(plugin.app, `World/${name}.md`);
        }
      }
      for (const tid of Array.isArray(meta.topics) ? meta.topics : []) {
        const tname = topics.get(tid);
        if (tname) {
          const tBtn = topRow.createEl('button', { text: `# ${tname}`, cls: 'kos-pill kos-pill-personal kos-badge-btn' });
          tBtn.onclick = () => new ui.TopicDetailModal(plugin.app, plugin, tid).open();
        }
      }
      if (meta.type === 'source' && meta.reading_status) {
        topRow.createEl('span', { text: ui.READING_LABELS[meta.reading_status] || '待读', cls: 'kos-pill kos-pill-nav' });
      }

      // Action buttons
      const actRow = panel.createDiv({ cls: 'kos-reader-actions' });
      if (meta.type === 'source') {
        actRow.createEl('button', { text: '打开原始文件', cls: 'mod-cta' }).onclick = async () => {
          const loc = await plugin.bridge.libraryOpen(meta.id);
          await ui.openExternalLocation(loc);
        };
      }
      actRow.createEl('button', { text: '编辑分类与主题' }).onclick = () =>
        new ui.NoteEditModal(plugin.app, plugin, meta.id, () => { loadTaxonomy().then(schedule); }).open();
      actRow.createEl('button', { text: '管理关联' }).onclick = () =>
        new ui.LinkManagerModal(plugin.app, plugin, meta.id, schedule).open();
      actRow.createEl('button', { text: meta.ai_status === 'approved' ? '审核记录' : '审核建议' }).onclick = () =>
        plugin.openReviewView(meta.id);
      actRow.createEl('button', { text: '归档' }).onclick = async () => {
        const r = await plugin.bridge.archiveNote(meta.id);
        if (r.ok) {
          new Notice('已归档笔记，可在「归档箱」随时恢复。');
          plugin.refreshWorkspaceBlocks();
        } else {
          new Notice('归档失败：' + (r.error || ''));
        }
      };

      // Related links & backlinks bar
      const relatedRefs = Array.isArray(meta.related) ? meta.related : [];
      const backlinks = [];
      const resolvedLinks = metadataCache.resolvedLinks || {};
      for (const [srcPath, targets] of Object.entries(resolvedLinks)) {
        if (srcPath !== file.path && targets && targets[file.path] && /^(Inbox|Notes|Sources)\//i.test(srcPath)) {
          const srcFile = vault.getAbstractFileByPath(srcPath);
          if (srcFile) {
            const sfm = metadataCache.getFileCache(srcFile)?.frontmatter || {};
            backlinks.push({ file: srcFile, title: sfm.title || srcFile.basename });
          }
        }
      }

      if (relatedRefs.length || backlinks.length) {
        const linkRow = panel.createDiv({ cls: 'kos-reader-links' });
        for (const ref of relatedRefs) {
          const match = typeof ref === 'string' && /^\[\[([^|\]]+)(?:\|([^\]]+))?\]\]$/.exec(ref);
          if (!match) continue;
          const target = metadataCache.getFirstLinkpathDest(match[1], file.path);
          const btn = linkRow.createEl('button', {
            text: '相关笔记 · ' + (match[2] || target?.basename || '目标已移动'),
            cls: 'kos-chip kos-chip-link',
          });
          btn.disabled = !target;
          if (target) btn.onclick = () => leaf.openFile(target);
        }
        for (const b of backlinks.slice(0, 6)) {
          const btn = linkRow.createEl('button', { text: '← ' + b.title, cls: 'kos-chip kos-chip-back' });
          btn.onclick = () => leaf.openFile(b.file);
        }
      }
    }
  }

  let timer;
  function schedule() { clearTimeout(timer); timer = setTimeout(render, 80); }
  for (const event of ['layout-change', 'file-open']) plugin.registerEvent(workspace.on(event, schedule));
  plugin.registerEvent(metadataCache.on('changed', schedule));
  workspace.onLayoutReady(async () => {
    await loadTaxonomy();
    schedule();
  });
  plugin.refreshReader = async () => { await loadTaxonomy(); schedule(); };
  plugin.register(() => { clearTimeout(timer); for (const panel of sections.values()) panel.remove(); });
};
