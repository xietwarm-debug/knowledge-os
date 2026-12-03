"""Native Obsidian Bases definitions shared by the template, demo lab, and personal vaults."""
import json


def make_bases(registry):
    names = {
        "file.name": "笔记",
        "file.mtime": "最近编辑",
        "note.created": "记录时间",
        "formula.kind": "类型",
        "formula.state": "整理状态",
        "formula.area": "领域",
        "formula.mastery": "掌握度",
        "formula.verify": "核实状态",
        "formula.read_state": "阅读状态",
        "formula.mat_kind": "资料类型",
    }
    kinds = {"idea": "灵感", "question": "问题", "concept": "概念", "source": "资料", "research": "研究"}

    def translate(field, mapping, default):
        expr = json.dumps(default, ensure_ascii=False)
        for key, label in reversed(mapping.items()):
            expr = f'if({field} == "{key}", "{label}", {expr})'
        return expr

    labels = {d["id"]: d["label"] for d in registry["domains"]}
    formula = {
        "kind": translate("note.type", kinds, "笔记"),
        "state": translate("note.ai_status", {
            "pending": "待整理", "review": "待审核", "approved": "已批准",
            "deferred": "稍后处理", "conflict": "需要裁决",
        }, "尚未整理"),
        "area": 'if(note.domains, note.domains.map(' + translate("value", labels, "其他领域") + ').join("、"), "待归类")',
        "mastery": translate("note.understanding", {
            "not_assessed": "未自测", "can_explain": "能讲清", "can_apply": "能应用",
        }, "未自测"),
        "verify": translate("note.verification", {
            "unverified": "未核实", "supported": "有据支持", "disputed": "存在争议",
        }, "未核实"),
        "read_state": translate("note.reading_status", {
            "unread": "待读", "reading": "在读", "read": "已读", "mastered": "精读完成",
        }, "待读"),
        "mat_kind": translate("note.material_type", {
            "pdf_ebook": "PDF与电子书", "webpage": "网页与文章",
            "video_course": "视频课程", "local_file": "本地资料",
        }, "本地资料"),
    }

    def view(name, style="table", *, group=False, where=None, order=None, sort_prop="file.mtime"):
        result = {
            "type": style,
            "name": name,
            "order": order or ["file.name", "formula.kind", "formula.area", "formula.state", "file.mtime"],
            "sort": [{"property": sort_prop, "direction": "DESC"}],
        }
        if group:
            result["groupBy"] = {"property": "formula.area", "direction": "ASC"}
        if where:
            result["filters"] = {"and": [where] if isinstance(where, str) else list(where)}
        return result

    def base(filters, *views):
        return {
            "filters": {"and": ['file.ext == "md"', *filters]},
            "formulas": formula,
            "properties": {key: {"displayName": value} for key, value in names.items()},
            "views": list(views),
        }

    inbox = 'file.inFolder("Inbox")'
    records = 'file.inFolder("Inbox") || file.inFolder("Notes") || file.inFolder("Sources")'
    approved = 'note.ai_status == "approved"'
    pending = 'note.ai_status == "pending"'

    timeline = view("时间流", order=["file.name", "note.created", "formula.state", "formula.area"], sort_prop="note.created")
    bases = {
        "灵感宇宙": base(
            [inbox],
            view("灵感卡片墙", "cards"),
            timeline,
            view("待整理", where=pending),
            view("已批准", where=approved),
            view("按领域浏览", group=True),
        ),
        "世界地图": base(
            [records, approved],
            view("领域知识", "cards", group=True),
            view("知识清单", group=True),
        ),
        "第二大脑": base(
            ['file.inFolder("Notes")'],
            view("概念卡片", "cards", order=["file.name", "formula.kind", "formula.area", "formula.mastery", "file.mtime"]),
            view("按领域浏览", group=True, order=["file.name", "formula.kind", "formula.area", "formula.mastery", "file.mtime"]),
        ),
        "审核队列": base([inbox, pending], view("待整理记录")),
        "数字图书馆": base(
            [records, 'note.type == "source"'],
            view("资料书架", "cards", order=["file.name", "formula.mat_kind", "formula.read_state", "formula.area", "file.mtime"]),
            view("资料清单", order=["file.name", "formula.mat_kind", "formula.read_state", "formula.area", "file.mtime"]),
            view("在读与待读", where='note.reading_status != "mastered"',
                 order=["file.name", "formula.mat_kind", "formula.read_state", "formula.area", "file.mtime"]),
        ),
        "研究院": base(
            [records, 'note.type == "research"'],
            view("研究课题", "cards", order=["file.name", "formula.area", "formula.verify", "file.mtime"]),
            view("课题清单", order=["file.name", "formula.area", "formula.verify", "file.mtime"]),
        ),
        "学习中心": base(
            [records, 'note.type == "question" || note.type == "concept"'],
            view("待解答问题", "cards", where='note.type == "question"',
                 order=["file.name", "formula.area", "formula.mastery", "file.mtime"]),
            view("待深化概念", where=['note.type == "concept"', 'note.understanding != "can_apply"'],
                 order=["file.name", "formula.area", "formula.mastery", "file.mtime"]),
            view("已掌握概念", where=['note.type == "concept"', 'note.understanding == "can_apply"'],
                 order=["file.name", "formula.area", "formula.mastery", "file.mtime"]),
        ),
    }
    for key, label in labels.items():
        bases[key] = base(
            [records, approved, f'note.domains.contains("{key}")'],
            view(label, "cards"),
            view("知识清单"),
        )
    return bases


def write_bases(destination, registry):
    directory = destination / "Bases"
    directory.mkdir(exist_ok=True)
    for name, definition in make_bases(registry).items():
        (directory / f"{name}.base").write_text(
            json.dumps(definition, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
