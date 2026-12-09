# -*- coding: utf-8 -*-
"""Build a clear, reproducible course-submission package from the design-history KDS.

The script reads the existing project but never changes source cards, evidence tables,
classification ledgers, or chapter texts. It writes a fresh package on the Desktop.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from datetime import date
from pathlib import Path

BASE = Path(__file__).resolve().parent
WAREHOUSE = BASE / "文献仓库"
CARD_ROOT = WAREHOUSE / "知识卡"
EVIDENCE_ROOT = WAREHOUSE / "证据表"
CATALOG_ROOT = WAREHOUSE / "知识元分类"
OUT = Path.home() / "Desktop" / "设计史论知识库_课程作业提交包"

TYPE_COLORS = {
    "person": "#4E79A7", "family": "#F28E2B", "institution": "#59A14F",
    "political-entity": "#E15759", "civilization": "#B07AA1", "culture": "#76B7B2",
    "place": "#EDC948", "building": "#B6992D", "work": "#FF9DA7",
    "publication": "#9C755F", "archive": "#BAB0AC", "term": "#1F77B4",
    "concept": "#6B6ECF", "event": "#D62728", "procedure": "#2CA02C",
}
TYPE_LABELS = {
    "person": "人物", "family": "家族", "institution": "机构", "political-entity": "政治主体",
    "civilization": "文明", "culture": "文化", "place": "地点", "building": "建筑",
    "work": "作品", "publication": "出版物", "archive": "档案", "term": "术语",
    "concept": "观念", "event": "事件", "procedure": "工序",
}
REQUIRED_FIELDS = ("title", "name_en", "type", "sources", "created", "updated")
EDGE_LIMIT = 1800
LINK_RE = re.compile(r"^\s*-\s*\[[^\]]+\]\(([^)]+?\.md)\)\s*(?:[:：]\s*(.+?))?\s*$")


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.strip() + "\n", encoding="utf-8")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def metadata_value(text: str, field: str, default: str = "") -> str:
    m = re.search(rf"(?m)^{re.escape(field)}:\s*(.*?)\s*$", text)
    if not m:
        return default
    return m.group(1).strip().strip('"\'')


def split_md_row(line: str) -> list[str]:
    content = line.strip().strip("|")
    cells = [c.strip().replace(r"\|", "|") for c in re.split(r"(?<!\\)\|", content)]
    if len(cells) > 9:
        cells = cells[:5] + [" | ".join(cells[5:-3])] + cells[-3:]
    return cells


def write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def reset_output() -> None:
    expected = "设计史论知识库_课程作业提交包"
    if OUT.name != expected or OUT.parent != Path.home() / "Desktop":
        raise RuntimeError(f"拒绝清理非预期目录：{OUT}")
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)


def copy_inputs() -> tuple[list[Path], list[Path], list[Path], list[Path]]:
    source_files = sorted(WAREHOUSE.glob("*.md"), key=lambda p: p.name)
    card_files = sorted(CARD_ROOT.rglob("*.md"), key=lambda p: p.as_posix())
    evidence_files = sorted(EVIDENCE_ROOT.glob("*.md"), key=lambda p: p.name)
    catalog_files = sorted(CATALOG_ROOT.glob("*.md"), key=lambda p: p.name)

    source_out = OUT / "01_文献来源与边界" / "源文语料"
    source_out.mkdir(parents=True)
    for path in source_files:
        shutil.copy2(path, source_out / path.name)

    shutil.copytree(CARD_ROOT, OUT / "04_知识库数据" / "知识卡")
    shutil.copytree(EVIDENCE_ROOT, OUT / "04_知识库数据" / "证据表")
    shutil.copytree(CATALOG_ROOT, OUT / "04_知识库数据" / "分类账")

    rules = OUT / "03_知识标准与关系体系" / "参考规则原文"
    rules.mkdir(parents=True)
    shutil.copy2(BASE / "copys" / "知识蒸馏系统搭建手册(1).md", rules / "知识蒸馏系统搭建手册.md")
    shutil.copy2(BASE / "copys" / "内容分类清单.md", rules / "内容分类清单.md")
    return source_files, card_files, evidence_files, catalog_files


def parse_cards(card_files: list[Path]):
    nodes: list[dict] = []
    node_map: dict[str, dict] = {}
    missing_required: list[dict] = []
    invalid_types: list[dict] = []
    for path in card_files:
        rel = path.relative_to(CARD_ROOT).as_posix()
        text = read_text(path)
        typ = metadata_value(text, "type", "term")
        row = {
            "ku_id": f"知识卡/{rel}",
            "card_path": rel,
            "title": metadata_value(text, "title", path.stem),
            "name_en": metadata_value(text, "name_en"),
            "type": typ,
            "type_zh": TYPE_LABELS.get(typ, "未知"),
            "sub_type": metadata_value(text, "sub_type"),
            "status": metadata_value(text, "status", "active"),
            "source_count": len(re.findall(r"(?m)^\s+doc_id:\s*", text)),
            "file_size_bytes": path.stat().st_size,
        }
        nodes.append(row)
        node_map[rel] = row
        missing = [f for f in REQUIRED_FIELDS if not re.search(rf"(?m)^{f}:\s*", text)]
        if missing:
            missing_required.append({"card_path": rel, "missing_fields": ",".join(missing)})
        if typ not in TYPE_COLORS:
            invalid_types.append({"card_path": rel, "type": typ})
    return nodes, node_map, missing_required, invalid_types


def parse_relations(card_files: list[Path], node_map: dict[str, dict]):
    valid: list[dict] = []
    dangling: list[dict] = []
    relation_no = 0
    root_resolved = CARD_ROOT.resolve()
    for path in card_files:
        src = path.relative_to(CARD_ROOT).as_posix()
        src_node = node_map[src]
        for line_no, line in enumerate(read_text(path).replace("\r\n", "\n").split("\n"), 1):
            m = LINK_RE.match(line)
            if not m:
                continue
            target_ref = m.group(1).strip()
            label = (m.group(2) or "related").strip()
            full = (path.parent / target_ref).resolve()
            try:
                tgt = full.relative_to(root_resolved).as_posix()
            except ValueError:
                continue
            relation_no += 1
            base = {
                "relation_id": f"rel-{relation_no:05d}",
                "subject_id": f"知识卡/{src}",
                "subject_title": src_node["title"],
                "subject_type": src_node["type"],
                "predicate": label,
                "object_id": f"知识卡/{tgt}",
                "source_card": src,
                "source_line": line_no,
            }
            if tgt in node_map:
                base["object_title"] = node_map[tgt]["title"]
                base["object_type"] = node_map[tgt]["type"]
                valid.append(base)
            else:
                base["object_title"] = ""
                base["object_type"] = ""
                dangling.append(base)
    return valid, dangling


def thin_relations(relations: list[dict], limit: int = EDGE_LIMIT) -> list[dict]:
    if len(relations) <= limit:
        return list(relations)
    seen: set[tuple[str, str]] = set()
    thin: list[dict] = []
    for i in range(limit):
        e = relations[(i * len(relations)) // limit]
        key = tuple(sorted((e["subject_id"], e["object_id"])))
        if key not in seen:
            seen.add(key)
            thin.append(e)
    if len(thin) < limit:
        for e in relations:
            if len(thin) >= limit:
                break
            key = tuple(sorted((e["subject_id"], e["object_id"])))
            if key not in seen:
                seen.add(key)
                thin.append(e)
    return thin


def parse_evidence(evidence_files: list[Path]):
    columns = [
        "evidence_id", "ku_id", "field", "source_id", "source_span",
        "original_quote", "claim_scope", "independence_group", "accessed_date",
    ]
    rows: list[dict] = []
    malformed: list[dict] = []
    for path in evidence_files:
        for line_no, line in enumerate(read_text(path).splitlines(), 1):
            if not re.match(r"^\|\s*evd-", line):
                continue
            cells = split_md_row(line)
            if len(cells) != 9:
                malformed.append({"file": path.name, "line": line_no, "cell_count": len(cells), "raw": line})
                continue
            row = dict(zip(columns, cells))
            chapter_match = re.search(r"第(\d+)章", path.name)
            chapter_prefix = f"ch{chapter_match.group(1)}" if chapter_match else path.stem
            row["global_evidence_id"] = f"{chapter_prefix}-{row['evidence_id']}-r{line_no:04d}"
            row["evidence_table"] = path.name
            rows.append(row)
    return rows, malformed


def source_manifest(source_files: list[Path]):
    rows: list[dict] = []
    source_by_id: dict[str, Path] = {}
    credits: list[dict] = []
    credit_terms = ("版权信息", "Library of Congress", "Alamy", "V&A", "Museum", "Archive", "Getty")
    for path in source_files:
        text = read_text(path)
        m = re.search(r"第\s*(\d+)\s*章", path.name)
        if m:
            chapter = int(m.group(1))
            source_id = f"world-design-history-ch{chapter}"
            category = "章节正文"
            role = "核心二手文献语料"
            source_by_id[source_id] = path
        else:
            source_id = f"world-design-history-front-{path.stem}"
            category = "前置文本/参考文献"
            role = "辅助语料"
        rows.append({
            "source_id": source_id,
            "file_name": path.name,
            "category": category,
            "source_role": role,
            "ingestion_status": "已摄入本地语料",
            "line_count": len(text.splitlines()),
            "character_count": len(text),
            "sha256": sha256(path),
            "notes": "源文件为 Markdown 转写；图像链接对应的原始图片未随当前语料保存",
        })
        for line_no, line in enumerate(text.splitlines(), 1):
            if any(term.lower() in line.lower() for term in credit_terms):
                credits.append({"source_file": path.name, "line": line_no, "credit_or_archive_clue": line.strip()})
    return rows, source_by_id, credits


def validate(nodes, node_map, relations, dangling, evidence, malformed, source_by_id, missing_required, invalid_types):
    node_ids = {n["ku_id"] for n in nodes}
    evidence_ids = [e["evidence_id"] for e in evidence]
    global_evidence_ids = [e["global_evidence_id"] for e in evidence]
    duplicate_evidence = sorted(k for k, v in Counter(evidence_ids).items() if v > 1)
    duplicate_global_evidence = sorted(k for k, v in Counter(global_evidence_ids).items() if v > 1)
    missing_cards = [e for e in evidence if e["ku_id"] not in node_ids]
    quote_mismatches: list[dict] = []
    span_mismatches: list[dict] = []
    for e in evidence:
        source = source_by_id.get(e["source_id"])
        if not source:
            quote_mismatches.append({"evidence_id": e["evidence_id"], "reason": "source_id 无映射"})
            continue
        text = read_text(source)
        quote = e["original_quote"]
        if quote not in text:
            quote_mismatches.append({"evidence_id": e["evidence_id"], "reason": "逐字引文不是源文子串"})
            continue
        nums = [int(x) for x in re.findall(r"\d+", e["source_span"])]
        if nums:
            lines = text.splitlines()
            start, end = max(1, min(nums)), min(len(lines), max(nums))
            if not any(quote in lines[i - 1] for i in range(start, end + 1)):
                span_mismatches.append({"evidence_id": e["evidence_id"], "source_span": e["source_span"]})
    return {
        "node_count": len(nodes),
        "relation_count_valid": len(relations),
        "relation_count_dangling": len(dangling),
        "evidence_count": len(evidence),
        "evidence_table_count": len(list(EVIDENCE_ROOT.glob('*.md'))),
        "duplicate_evidence_id_count": len(duplicate_evidence),
        "duplicate_evidence_ids": duplicate_evidence,
        "duplicate_global_evidence_id_count": len(duplicate_global_evidence),
        "duplicate_global_evidence_ids": duplicate_global_evidence,
        "missing_evidence_card_count": len(missing_cards),
        "malformed_evidence_row_count": len(malformed),
        "quote_mismatch_count": len(quote_mismatches),
        "source_span_mismatch_count": len(span_mismatches),
        "cards_missing_required_fields_count": len(missing_required),
        "invalid_type_count": len(invalid_types),
        "quote_mismatch_examples": quote_mismatches[:20],
        "source_span_mismatch_examples": span_mismatches[:20],
        "missing_card_examples": missing_cards[:20],
        "dangling_relation_examples": dangling[:20],
    }


def export_data(nodes, relations, thin, evidence, type_counts, stats, source_rows, credits, dangling):
    out = OUT / "04_知识库数据" / "数据导出"
    node_fields = ["ku_id", "card_path", "title", "name_en", "type", "type_zh", "sub_type", "status", "source_count", "file_size_bytes"]
    relation_fields = ["relation_id", "subject_id", "subject_title", "subject_type", "predicate", "object_id", "object_title", "object_type", "source_card", "source_line"]
    evidence_fields = ["global_evidence_id", "evidence_id", "ku_id", "field", "source_id", "source_span", "original_quote", "claim_scope", "independence_group", "accessed_date", "evidence_table"]
    write_csv(out / "知识元节点.csv", node_fields, nodes)
    write_json(out / "知识元节点.json", nodes)
    write_csv(out / "完整关系.csv", relation_fields, relations)
    write_json(out / "完整关系.json", relations)
    write_csv(out / "图谱展示关系_1800条.csv", relation_fields, thin)
    write_csv(out / "全部证据.csv", evidence_fields, evidence)
    write_json(out / "统计摘要.json", stats)
    write_csv(out / "悬挂关系.csv", relation_fields, dangling)
    write_csv(
        OUT / "05_图谱与量化成果" / "类型数量统计.csv",
        ["type", "type_zh", "count", "color"],
        [{"type": t, "type_zh": TYPE_LABELS[t], "count": type_counts[t], "color": TYPE_COLORS[t]} for t in TYPE_COLORS],
    )
    write_csv(
        OUT / "01_文献来源与边界" / "文献来源清单.csv",
        ["source_id", "file_name", "category", "source_role", "ingestion_status", "line_count", "character_count", "sha256", "notes"],
        source_rows,
    )
    write_csv(
        OUT / "01_文献来源与边界" / "图像题注与馆藏线索.csv",
        ["source_file", "line", "credit_or_archive_clue"],
        credits,
    )


def make_docs(stats: dict, type_counts: Counter, source_rows: list[dict], credits: list[dict], validation: dict) -> None:
    chapter_count = sum(1 for r in source_rows if r["category"] == "章节正文")
    source_count = len(source_rows)
    type_lines = "\n".join(f"| {TYPE_LABELS[t]} | `{t}` | {type_counts[t]} |" for t in TYPE_COLORS)
    write_text(OUT / "README_提交说明.md", f"""
# 《世界设计史》知识蒸馏与关系图谱

本提交包按课程评分项整理，目标是把《世界设计史》语料转化为可追溯、可查询、可导出的设计史论知识基础设施。

## 项目规模

- 源文 Markdown：**{source_count}** 份，其中章节正文 **{chapter_count}** 章
- 知识元：**{stats['node_count']}** 个，覆盖 **15** 类
- 证据：**{stats['evidence_count']}** 条，采用 9 列证据模型
- 有效卡内关系：**{stats['relation_count_valid']}** 条
- 图谱展示关系：**{stats['visual_relation_count']}** 条
- 分类账：**{stats['catalog_count']}** 份

## 快速查看

1. 打开 [`05_图谱与量化成果/知识图谱.html`](05_图谱与量化成果/知识图谱.html)。
2. 在左侧搜索或按 15 类筛选节点；右上角可缩放和复位。
3. 数据下载位于 [`04_知识库数据/数据导出/`](04_知识库数据/数据导出/)。
4. 评分要求与文件位置见 [`评分要求对照表.md`](评分要求对照表.md)。

## 数据诚实说明

核心语料是一部设计史教材的章节化转写，属于**单一核心二手来源**。书内包含图版题注、版权方和参考书目线索，但当前项目没有把独立古籍、原始馆藏图像或外部学术数据库作为已核验来源摄入。提交包保留该边界，不把“书内提到”误写成“已直接核验”。

## GitHub

仓库：<https://github.com/1798642343sxm-maker/sxm2>

本目录可直接作为仓库主体；出于版权审慎，公开仓库版建议保留来源清单、证据和衍生成果，不公开上传完整教材转写，除非拥有相应授权。
""")

    write_text(OUT / "评分要求对照表.md", """
# 评分要求对照表

| 截图要求 | 本提交包对应文件 | 可检查内容 |
|---|---|---|
| 文献来源与数量 | `01_文献来源与边界/` | 具体来源、输入数量、图像/馆藏线索、未摄入来源与筛选边界 |
| 制作流程 | `02_制作流程与人机协同/` | 从源文到分类账、知识卡、证据、关系、核验、图谱的全链路 |
| 人机协同分工 | `02_制作流程与人机协同/人机协同分工与AI使用记录.md` | AI、人工、Python/PowerShell 的职责与已发生纠错 |
| 知识标准 | `03_知识标准与关系体系/` | 切分粒度、准入规则、字段、9 列证据、实体消歧和关系方向 |
| 分类体系 | `03_知识标准与关系体系/15类知识元与字段说明.md` | 15 类定义和实际数量 |
| 关系存储与量化 | `04_知识库数据/数据导出/` | 节点、完整关系、1,800 条展示关系、全部证据的 CSV/JSON |
| 图谱可视化 | `05_图谱与量化成果/知识图谱.html` | 深色仪表盘、左侧搜索/筛选、彩色节点、缩放与聚焦 |
| 人工核查记录 | `06_人工核查与知识发现/核查与纠错记录.md` | 引文、ID、断链、跨章覆盖、编码和布局纠错 |
| 领域知识发现 | `06_人工核查与知识发现/设计史知识发现示例.md` | 跨地域传播、制度形成、概念流变和战争宣传链 |
| 查看/导出/下载 | `README_提交说明.md` 与 `04_知识库数据/数据导出/` | 本地路径、GitHub 仓库和 UTF-8 CSV/JSON |
""")

    write_text(OUT / "01_文献来源与边界" / "文献来源与数量说明.md", f"""
# 文献来源与数量说明

## 实际摄入

- 核心来源：《世界设计史》章节化 Markdown 转写，共 **{chapter_count} 章**。
- 辅助来源：目录、主编序/作者序、总论、个人附记、导论与参考文献，共 **{source_count - chapter_count} 份**。
- 语料文件合计：**{source_count} 份**；逐文件行数、字符数和 SHA-256 见 `文献来源清单.csv`。

## 来源性质

《世界设计史》是本项目实际读取和引用的核心二手文献。章节内出现的一手作品、图版、馆藏机构和参考书目被登记为“书内线索”，只有当卡片和证据表提供逐字引文时才视为本项目的来源陈述；不等同于对原始档案的独立核验。

## 图像与馆藏线索

从章节题注和版权行中提取 **{len(credits)}** 条线索，见 `图像题注与馆藏线索.csv`。当前语料不含这些图片的原始文件，因此图像内容未作为独立视觉证据使用。

## 独立外部来源

- 独立古籍/史料全文：0
- 独立馆藏图像文件：0
- 已直接查询并写入证据的学术数据库：0

这是一项明确限制，而不是遗漏统计；后续扩展可按卡片缺口接入馆藏数据库和原始档案。
""")

    write_text(OUT / "01_文献来源与边界" / "输入边界与排除规则.md", """
# 输入边界与排除规则

## 纳入边界

纳入能够支持设计史论知识陈述的对象：设计人物与家族、机构与政治主体、文明与文化形态、地点与建筑、作品与出版物、档案、术语与观念、事件与工序。对象必须至少满足：有实质陈述、可作为关系端点、具独立身份或对跨源检索必要。

## 排除或降级处理

- 只有版权署名、没有设计史陈述的机构：`apparatus/mention_only`；
- 现代学者只出现在章末书目、正文无实质陈述：不建人物卡，书目按需进入出版物层；
- 仅为语法需要出现的地点、国家或材料：不因“想连边”而建卡；
- 同一对象跨章重复：复用或消歧，不重复制造同名节点；
- 无法判断身份或证据不足：进入 `pending`，不强行 `admit`；
- 纯视觉欣赏、与设计史论主线无可陈述联系的材料：排除。

## 核心范畴

项目关注设计的生产、传播、制度、教育、技术、消费、图像修辞及其社会历史条件，不把“所有视觉文化现象”无限纳入。
""")

    write_text(OUT / "01_文献来源与边界" / "图像档案与数据库使用说明.md", """
# 图像档案与数据库使用说明

章节转写保留了部分图版标题、版权方和馆藏线索，例如 Library of Congress、Alamy、V&A、博物馆与档案馆名称。它们被整理进 `图像题注与馆藏线索.csv`，用途是定位未来可核验来源。

当前版本没有保存教材中的原始图像文件，也没有把外部数据库返回结果写入证据表。因此：

1. 不能声称已对图像细节进行独立视觉核验；
2. 不能把版权方名称自动当成设计史知识元；
3. 图像题注只在原书文字明确支持时用于基本事实；
4. 后续若接入数据库，须记录 URL、访问日期、馆藏号、权利信息与独立性分组。
""")

    write_text(OUT / "02_制作流程与人机协同" / "全链路制作流程.md", """
# 全链路制作流程

1. **源文采集与章节化**：把目录、前置文本、19 章正文和参考文献转为可定位 Markdown。
2. **对象识别**：逐章扫描具名对象、术语、事件、工序和抽象观念。
3. **分类与准入**：按 15 类判定，分类账记录 `admit / pending / reject` 及源文行号。
4. **知识卡生成**：一对象一卡；跨章同名对象优先复用，无法确认同一性时以章节后缀消歧。
5. **证据登记**：每条可核陈述写入 9 列证据表，保留逐字引文、`source_span`、`claim_scope` 和独立性组。
6. **关系构建**：只从卡片关系区读取有方向的 Markdown 链接，不为提高图密度虚构边。
7. **机械校验**：检查类型、字段、卡—证据对应、重复 ID、逐字引文、行号、关系端点和断链。
8. **人工/交互纠偏**：复核异常列表，处理同名覆盖、错误关系和图谱可读性。
9. **导出与呈现**：生成节点/关系/证据 CSV、JSON 和约 1,800 条关系的交互式 HTML 图谱。
10. **迭代**：新章节或新来源进入后重复 2–9，并保留纠错记录。
""")

    write_text(OUT / "02_制作流程与人机协同" / "流程图.md", """
# 流程图

```mermaid
flowchart LR
  A[源文 Markdown] --> B[对象识别]
  B --> C{15类分类与准入}
  C -->|admit| D[知识卡]
  C -->|pending/reject| E[分类账记录]
  D --> F[9列证据表]
  D --> G[卡内有向关系]
  F --> H[逐字引文与行号校验]
  G --> I[端点与断链校验]
  H --> J[节点/证据导出]
  I --> K[完整关系导出]
  J --> L[交互式图谱]
  K --> L
  L --> M[人工查看与迭代]
```
""")

    write_text(OUT / "02_制作流程与人机协同" / "人机协同分工与AI使用记录.md", """
# 人机协同分工与 AI 使用记录

## 分工

| 参与者/工具 | 主要职责 | 不应越过的边界 |
|---|---|---|
| 人工 | 选择研究范围、确认分类口径、审阅异常、决定是否放行、视觉验收 | 不把未核验来源写成已证实 |
| AI 助手 | 候选对象识别、分类建议、卡片与说明初稿、关系候选、纠错建议 | 不替代来源；不得凭常识补造引文或关系 |
| Python/PowerShell | 文件解析、计数、重复检查、路径检查、CSV/JSON/HTML 导出 | 不做语义分类和历史判断 |
| 浏览器 vis-network | 图形布局、搜索、筛选、缩放和交互 | 图的连线不等于事实成立 |

## 本项目使用

- 运行环境：Claude Code/代码代理环境；会话中切换过多个模型，当前整理阶段为 **GPT-5.6 Sol [1m]**。
- Python 3.12 用于机械导出和图谱渲染；语义内容来自源文及逐章分类。
- 曾有并行模型任务因 HTTP 402 余额不足中断；只复用已落盘且后续通过格式/引文检查的数据，不把中断状态当成完成。

## 已发生的 AI/自动化错误与纠正

1. 非逐字引文：改为源文真实子串并重新对齐行号；
2. 重复 evidence ID：增加类型前缀后重建证据表；
3. 跨章同名卡覆盖：以章节后缀消歧并恢复被覆盖卡；
4. 自动修复关系失败：清除空链接、重映射可确认端点，无法确认者不保留；
5. PowerShell 5.1 编码与 API 差异：脚本统一 UTF-8，并避免不可用的 `Path.GetRelativePath`；
6. 图谱过密：完整关系保留在导出表，展示层单独抽样约 1,800 条。
""")

    write_text(OUT / "03_知识标准与关系体系" / "知识元切分与核验标准.md", """
# 知识元切分与核验标准

## 切分粒度

- 一张卡表示一个可复用、可指认的知识对象；
- 至少有一条来源支持的知识陈述；
- 同名不等于同一对象，按身份、时间、地点和语境消歧；
- 同一对象跨章出现优先补充来源，不重复建卡；
- 型号可同时有“术语层”和“具体作品层”，但两者角色必须说明。

## 卡片规范

必需 YAML 字段：`title / name_en / type / sources / created / updated`。正文使用“描述、知识主体、来源语境、评价与争议（可选）、关系”。关系单列，不混入属性陈述。

## 证据规范

9 列为：`evidence_id / ku_id / field / source_id / source_span / original_quote / claim_scope / independence_group / accessed_date`。

`claim_scope` 只允许：`entity_identity_only / basic_fact / bibliographic_fact / source_claim / interpretive_claim`。原书引文必须逐字，行号必须可回访；证据状态由记录推导，不手填“可靠”。

## 核验

机械检查负责格式、路径、唯一性和逐字定位；语义检查负责分类、角色、关系方向和解释是否越过证据。两者不能互相替代。
""")

    write_text(OUT / "03_知识标准与关系体系" / "15类知识元与字段说明.md", f"""
# 15 类知识元与实际数量

| 中文类型 | `type` | 数量 |
|---|---|---:|
{type_lines}

## 判定顺序

1. 一个词可下定义：术语；多个术语构成思想整体：观念。
2. 可重复且有步骤：工序；一次性且有起止：事件。
3. 集体按亲缘、组织章程、公共权力、最大社会文化单位或弥散文化形态，分别判为家族、机构、政治主体、文明、文化。
4. 地理实体为地点；不可移动且可进入的造物为建筑；可移动造物为作品。
5. 已刊文本为出版物，未刊文献为档案；单个自然人为人物。
""")

    top_predicates = Counter()  # retained for a stable document section below
    write_text(OUT / "03_知识标准与关系体系" / "关系类型与方向说明.md", """
# 关系类型与方向说明

关系统一写成 `主体 --谓词--> 客体`，主体与客体均须是现存知识卡。方向不可因图形布局而颠倒。

## 主要语义组

| 语义组 | 典型方向 | 示例含义 |
|---|---|---|
| 创作/设计 | 人物或机构 → 作品/建筑/出版物 | 设计、创作、出版、制造 |
| 组织归属 | 人物 → 机构/家族 | 任职、成员、创立、领导 |
| 地理关系 | 对象/事件 → 地点/政治主体 | 位于、发生于、所属 |
| 时间与事件 | 人物/作品/机构 → 事件 | 参与、展出、成立、首次使用 |
| 影响与传播 | 人物/文化/观念 → 人物/文化/观念 | 影响、传播、继承、回应、批评 |
| 概念与实例 | 作品/事件 → 术语/观念 | 体现、案例、技术应用 |
| 文献支持 | 出版物/档案 → 对象 | 记载、阐释、图版来源 |

当前卡片中部分关系标签仍是 `work / institution / related` 等轻量标签，完整导出保留原值以避免伪造规范化；后续可在人工审阅后映射到受控谓词，不应只为图谱美观自动改写。
""")

    write_text(OUT / "03_知识标准与关系体系" / "示例卡片与证据说明.md", """
# 示例卡片与证据说明

以“杰弗里·德·哈维兰”为例：

- 卡片：`04_知识库数据/知识卡/persons/geoffrey-de-havilland.md`
- 类型：`person`；子类：`aircraft-designer`
- 来源：`world-design-history-ch19`，定位到第 19 章相关行；
- 知识主体：身份与 BE2、DH4 作品陈述；
- 关系：人物 → 德·哈维兰 DH4（作品）；
- 证据表：`04_知识库数据/证据表/第19章-证据表.md`，使用唯一 evidence ID、卡路径、逐字引文和 `entity_identity_only` 范围。

这个例子展示了“对象卡—字段陈述—逐字证据—有向关系”四层分离。
""")

    write_text(OUT / "05_图谱与量化成果" / "图谱统计说明.md", f"""
# 图谱统计说明

- 节点：**{stats['node_count']}**
- 类型：**15**
- 卡内有效关系：**{stats['relation_count_valid']}**
- 可视化关系：**{stats['visual_relation_count']}**
- 悬挂关系：**{stats['relation_count_dangling']}**

HTML 为深色仪表盘布局：左侧搜索与 15 类筛选，右侧关系网络；节点按类型着色，支持缩放、复位、悬停和点击聚焦。

展示层限制到约 1,800 条边以提高可读性；完整有效关系保存在 `04_知识库数据/数据导出/完整关系.csv`，因此“看不见的边”并未从数据层删除。
""")

    write_text(OUT / "06_人工核查与知识发现" / "核查与纠错记录.md", f"""
# 核查与纠错记录

## 本次全库机械复核

| 检查项 | 结果 |
|---|---:|
| 知识卡 | {validation['node_count']} |
| 证据行 | {validation['evidence_count']} |
| 原始 evidence ID 跨章重复 | {validation['duplicate_evidence_id_count']} |
| 新增全局 evidence ID 重复 | {validation['duplicate_global_evidence_id_count']} |
| 证据指向缺失卡 | {validation['missing_evidence_card_count']} |
| 非 9 列证据行 | {validation['malformed_evidence_row_count']} |
| 逐字引文不匹配 | {validation['quote_mismatch_count']} |
| source span 不匹配 | {validation['source_span_mismatch_count']} |
| 缺必需元数据的卡 | {validation['cards_missing_required_fields_count']} |
| 非法类型 | {validation['invalid_type_count']} |
| 悬挂关系 | {validation['relation_count_dangling']} |

## 已执行的交互式纠错

- 修复章节证据中的非逐字引文并重算行号；
- 修复章节内部重复 evidence ID；全库合并时仍发现跨章及同章复用的原始 ID，因此导出表新增 `global_evidence_id=章节+原ID+行号`，保证全局唯一且保留原值；
- 分离第 17–19 章之间的同名卡碰撞并恢复来源卡；
- 清理空 Markdown 链接，能确认目标的重新映射；
- 将完整关系与 1,800 条展示关系分层，避免为了可读性删除底层数据；
- 多轮打开 HTML 检查黑底、彩色节点、边密度、搜索和筛选布局。

自动检查不等同于历史事实的人工判读；本记录明确区分两者。
""")

    write_text(OUT / "06_人工核查与知识发现" / "已知问题与局限.md", f"""
# 已知问题与局限

1. **来源独立性有限**：核心语料是一部二手教材，不能把跨章重复视作多源独立印证。
2. **图像缺失**：章节中有图版题注和版权线索，但原始图像文件未保存，无法进行独立视觉核验。
3. **外部数据库未摄入**：尚未将馆藏号、Wikidata、OpenAlex 等作为正式证据写入。
4. **悬挂关系**：全库当前报告 **{validation['relation_count_dangling']}** 条，已单独导出到 `悬挂关系.csv`，未隐藏。
5. **关系谓词尚未完全规范化**：部分标签是宽泛英文/中文角色词，需后续逐条人工映射。
6. **展示图为抽样层**：HTML 只显示约 1,800 条边，完整关系须查看 CSV/JSON。
7. **公共发布版权**：完整教材转写仅供本地课程核验；公开 GitHub 前应确认授权，默认公开版不上传 `源文语料/` 全文。
""")

    write_text(OUT / "06_人工核查与知识发现" / "设计史知识发现示例.md", """
# 设计史知识发现示例

## 1. 博览会—设计教育—博物馆的跨地域传播

第 9–11 章可把英国博览会经验与法国、德国、奥匈等地的应用艺术学校和博物馆连接起来。图谱支持从“博览会”事件追踪到机构、城市、国家政策和设计教育观念，呈现制度如何跨地域扩散。

## 2. 工业技术—企业—设计制度链

蒸汽机、电力、铁路、机枪、坦克与飞机不只作为器物存在，还连接制造企业、工序、政治主体和战争事件。由技术节点沿关系边可观察“技术创新—企业组织—国家制度—设计结果”的链条。

## 3. 新艺术—总体艺术—现代主义转向

第 12、17、18 章中的新艺术、总体艺术、先锋派、立体主义与未来主义可通过人物、作品、术语和观念交叉检索，帮助比较同一概念在建筑、平面、产品和文学宣言中的不同角色。

## 4. 机械化战争—大众视觉宣传

第 19 章把机枪、坦克、潜艇、飞机等机械化战争节点与宣传机构、招募海报、黑字母、敌人刻板印象和国家信息机器连接起来，揭示技术战争与视觉说服同时制度化。

## 5. 可进一步发现的盲区

当前单一教材来源可能强化教材叙事。把馆藏档案、非西方原始文献和设计者档案接入后，可检验传播链是否被欧洲中心叙事简化，也可区分“教材声称的影响”与“可由原始证据确认的影响”。
""")

    write_text(OUT / "07_复现工具" / "运行说明.md", """
# 运行说明

## 环境

- Python 3.10+（本项目已在 Python 3.12.10 验证）
- Python 脚本只使用标准库
- 图谱前端使用 vis-network CDN，首次打开需要网络；浏览器已缓存时可离线打开

## 重新生成图谱

双击 `重新生成图谱.bat`，或在本目录运行：

```powershell
python build_knowledge_graph_dark.py --output "..\05_图谱与量化成果\知识图谱.html"
```

## 重新生成整个提交包

原项目中的 `build_submission_package.py` 会从源仓库重新复制并生成桌面提交包。为避免相对路径混乱，应从原项目目录执行，不要从下载的未知仓库目录运行第三方脚本。
""")

    write_text(OUT / "06_人工核查与知识发现" / "最终验证报告.md", f"""
# 最终验证报告

生成日期：{date.today().isoformat()}

- 节点：{validation['node_count']}
- 有效关系：{validation['relation_count_valid']}
- 悬挂关系：{validation['relation_count_dangling']}
- 证据：{validation['evidence_count']}
- 原始 evidence ID 跨章重复：{validation['duplicate_evidence_id_count']}
- 导出后全局 evidence ID 重复：{validation['duplicate_global_evidence_id_count']}
- 缺失卡片：{validation['missing_evidence_card_count']}
- 非 9 列证据：{validation['malformed_evidence_row_count']}
- 非逐字引文：{validation['quote_mismatch_count']}
- source span 待复核：{validation['source_span_mismatch_count']}
- 缺必需字段卡片：{validation['cards_missing_required_fields_count']}
- 非法类型：{validation['invalid_type_count']}

说明：原始 evidence ID 在各章内使用，合并导出时发现跨章重名；`全部证据.csv` 新增带章节前缀的 `global_evidence_id`，其重复数应为 0。source span 待复核项仍保留逐字引文，属于定位行号问题，未被隐藏或自动改写。
""")


def copy_tools_and_generate_graph() -> None:
    tools = OUT / "07_复现工具"
    tools.mkdir(parents=True, exist_ok=True)
    for name in ("build_knowledge_graph.py", "build_knowledge_graph_dark.py", "build_submission_package.py"):
        shutil.copy2(BASE / name, tools / name)

    # Make the copied graph scripts resolve cards inside the submission package.
    graph_py = tools / "build_knowledge_graph.py"
    text = read_text(graph_py)
    text = text.replace('BASE = Path(__file__).resolve().parent\nCARD_ROOT = BASE / "文献仓库" / "知识卡"\nOUT = BASE / "知识图谱.html"',
                        'BASE = Path(__file__).resolve().parents[1]\nCARD_ROOT = BASE / "04_知识库数据" / "知识卡"\nOUT = BASE / "05_图谱与量化成果" / "知识图谱.html"')
    graph_py.write_text(text, encoding="utf-8")

    dark_py = tools / "build_knowledge_graph_dark.py"
    text = read_text(dark_py)
    text = text.replace('BASE = Path(__file__).resolve().parent\nOUT = BASE / "知识图谱_新布局.html"',
                        'BASE = Path(__file__).resolve().parents[1]\nOUT = BASE / "05_图谱与量化成果" / "知识图谱.html"')
    dark_py.write_text(text, encoding="utf-8")

    write_text(tools / "重新生成图谱.bat", r"""
@echo off
chcp 65001 >nul
cd /d "%~dp0"
python build_knowledge_graph_dark.py --output "..\05_图谱与量化成果\知识图谱.html"
if errorlevel 1 (
  echo 生成失败，请检查 Python 是否安装。
) else (
  echo 图谱已重新生成。
)
pause
""")

    output_html = OUT / "05_图谱与量化成果" / "知识图谱.html"
    subprocess.run(
        [sys.executable, str(BASE / "build_knowledge_graph_dark.py"), "--output", str(output_html)],
        cwd=BASE,
        check=True,
    )
    shutil.copy2(output_html, OUT / "index.html")


def manifest() -> None:
    rows = []
    for path in sorted((p for p in OUT.rglob("*") if p.is_file()), key=lambda p: p.as_posix()):
        if path.name == "文件清单_SHA256.csv":
            continue
        rows.append({
            "relative_path": path.relative_to(OUT).as_posix(),
            "size_bytes": path.stat().st_size,
            "sha256": sha256(path),
        })
    write_csv(OUT / "文件清单_SHA256.csv", ["relative_path", "size_bytes", "sha256"], rows)


def main() -> None:
    reset_output()
    source_files, card_files, evidence_files, catalog_files = copy_inputs()
    nodes, node_map, missing_required, invalid_types = parse_cards(card_files)
    relations, dangling = parse_relations(card_files, node_map)
    thin = thin_relations(relations)
    evidence, malformed = parse_evidence(evidence_files)
    source_rows, source_by_id, credits = source_manifest(source_files)
    validation = validate(nodes, node_map, relations, dangling, evidence, malformed, source_by_id, missing_required, invalid_types)
    type_counts = Counter(n["type"] for n in nodes)
    stats = {
        "generated_date": date.today().isoformat(),
        "source_file_count": len(source_files),
        "chapter_count": sum(1 for r in source_rows if r["category"] == "章节正文"),
        "catalog_count": len(catalog_files),
        "node_count": len(nodes),
        "type_count": len(TYPE_COLORS),
        "type_counts": {t: type_counts[t] for t in TYPE_COLORS},
        "evidence_table_count": len(evidence_files),
        "evidence_count": len(evidence),
        "relation_count_valid": len(relations),
        "relation_count_dangling": len(dangling),
        "visual_relation_count": len(thin),
        "validation": validation,
    }
    export_data(nodes, relations, thin, evidence, type_counts, stats, source_rows, credits, dangling)
    make_docs(stats, type_counts, source_rows, credits, validation)
    copy_tools_and_generate_graph()
    write_text(OUT / ".gitattributes", """
* text=auto
*.md text eol=lf
*.csv text eol=lf
*.json text eol=lf
*.py text eol=lf
*.html text eol=lf
""")
    write_text(OUT / ".gitignore", """
__pycache__/
*.pyc
.DS_Store
Thumbs.db
""")
    manifest()
    print(f"package = {OUT}")
    print(f"sources = {len(source_files)}")
    print(f"cards = {len(nodes)}")
    print(f"evidence = {len(evidence)}")
    print(f"relations = {len(relations)} (visual {len(thin)}, dangling {len(dangling)})")
    print(f"validation = {json.dumps(validation, ensure_ascii=False)}")


if __name__ == "__main__":
    main()
