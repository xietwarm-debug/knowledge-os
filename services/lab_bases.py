"""Native Obsidian Bases definitions shared by the template and lab."""
import json


def make_bases(registry):
    names = {"file.name": "笔记", "file.mtime": "最近编辑", "note.created": "记录时间",
             "formula.kind": "类型", "formula.state": "整理状态", "formula.area": "领域"}
    kinds = {"idea": "灵感", "question": "问题", "concept": "概念", "source": "资料", "research": "研究"}

    def translate(field, mapping, default):
        expr = json.dumps(default, ensure_ascii=False)
        for key, label in reversed(mapping.items()):
            expr = f'if({field} == "{key}", "{label}", {expr})'
        return expr

    labels = {d["id"]: d["label"] for d in registry["domains"]}
    formula = {
        "kind": translate("note.type", kinds, "笔记"),
        "state": translate("note.ai_status", {"pending": "待整理", "review": "待审核", "approved": "已批准", "deferred": "稍后处理", "conflict": "需要裁决"}, "尚未整理"),
        "area": 'if(note.domains, note.domains.map(' + translate("value", labels, "其他领域") + ').join("、"), "待归类")',
    }

    def view(name, style="table", *, group=False, where=None):
        result = {"type": style, "name": name, "order": ["file.name", "formula.kind", "formula.area", "formula.state", "file.mtime"],
                  "sort": [{"property": "file.mtime", "direction": "DESC"}]}
        if group:
            result["groupBy"] = {"property": "formula.area", "direction": "ASC"}
        if where:
            result["filters"] = {"and": [where]}
        return result

    def base(filters, *views):
        return {"filters": {"and": ['file.ext == "md"', *filters]}, "formulas": formula,
                "properties": {key: {"displayName": value} for key, value in names.items()}, "views": list(views)}

    inbox = 'file.inFolder("Inbox")'
    records = 'file.inFolder("Inbox") || file.inFolder("Notes") || file.inFolder("Sources")'
    approved = 'note.ai_status == "approved"'
    pending = 'note.ai_status == "pending"'
    timeline = view("时间流")
    timeline["order"] = ["file.name", "note.created", "formula.state", "formula.area"]
    timeline["sort"] = [{"property": "note.created", "direction": "DESC"}]
    bases = {
        "灵感宇宙": base([inbox], view("灵感卡片墙", "cards"), timeline, view("待整理", where=pending),
                       view("已批准", where=approved), view("按领域浏览", group=True)),
        "世界地图": base([records, approved], view("领域知识", "cards", group=True), view("知识清单", group=True)),
        "第二大脑": base(['file.inFolder("Notes")'], view("概念卡片", "cards"), view("按领域浏览", group=True)),
        "审核队列": base([inbox, pending], view("待整理记录")),
        "数字图书馆": base([records, 'note.type == "source"'], view("资料书架", "cards"), view("资料清单")),
        "研究院": base([records, 'note.type == "research"'], view("研究课题")),
        "学习中心": base([records, 'note.type == "question"'], view("待解答问题")),
    }
    for key, label in labels.items():
        bases[key] = base([records, approved, f'note.domains.contains("{key}")'], view(label, "cards"), view("知识清单"))
    return bases


def write_bases(destination, registry):
    directory = destination / "Bases"
    directory.mkdir(exist_ok=True)
    for name, definition in make_bases(registry).items():
        # JSON is a YAML-compatible representation; no runtime dependency.
        (directory / f"{name}.base").write_text(json.dumps(definition, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
