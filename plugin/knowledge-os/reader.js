/* Render derived navigation outside the Markdown editor. Never rewrite the note. */
exports.installReader = function installReader(plugin) {
  const {workspace, metadataCache, vault} = plugin.app;
  const sections = new Map();
  let domains = new Map();
  function render() {
    for (const panel of sections.values()) panel.remove();
    sections.clear();
    for (const leaf of workspace.getLeavesOfType('markdown')) {
      const view = leaf.view, file = view.file;
      if (!file || !/^(Inbox|Notes|Sources)\/[^/]+\.md$/i.test(file.path)) continue;
      const meta = metadataCache.getFileCache(file)?.frontmatter || {};
      const panel = document.createElement('section');
      panel.className = 'kos-reader';
      view.containerEl.insertBefore(panel, view.contentEl);
      sections.set(leaf, panel);
      panel.createEl('strong', {text: typeof meta.title === 'string' ? meta.title : file.basename});
      if (!meta.id) {
        if (file.parent?.path === 'Inbox') {
          panel.createEl('button', {text:'加入工作台'}).onclick = async () => {
            const id = await plugin.registerNative(file);
            if (id) await plugin.openReviewView(id);
          };
        }
        continue;
      }
      for (const id of Array.isArray(meta.domains) ? meta.domains : []) {
        const name = domains.get(id);
        if (name) panel.createSpan({text:name, cls:'kos-badge'});
      }
      panel.createEl('button', {text:meta.ai_status === 'approved' ? '查看审核记录' : '审核这篇笔记'})
        .onclick = () => plugin.openReviewView(meta.id);
      if (meta.ai_status !== 'approved') continue;
      for (const ref of Array.isArray(meta.related) ? meta.related : []) {
        const match = typeof ref === 'string' && /^\[\[([^|\]]+)(?:\|([^\]]+))?\]\]$/.exec(ref);
        if (!match) continue;
        const target = metadataCache.getFirstLinkpathDest(match[1], file.path);
        const button = panel.createEl('button', {text:'相关笔记 · '+(match[2] || target?.basename || '目标已移动')});
        button.disabled = !target;
        if (target) button.onclick = () => leaf.openFile(target);
      }
    }
  }
  let timer;
  function schedule() { clearTimeout(timer); timer=setTimeout(render,80); }
  for (const event of ['layout-change','file-open']) plugin.registerEvent(workspace.on(event,schedule));
  plugin.registerEvent(metadataCache.on('changed',schedule));
  workspace.onLayoutReady(async () => {
    try { const reg=JSON.parse(await vault.adapter.read('System/taxonomy.json'));
      domains=new Map(reg.domains.map(d=>[d.id,d.label])); } finally {schedule();}
  });
  plugin.register(()=>{clearTimeout(timer);for(const panel of sections.values())panel.remove();});
};
