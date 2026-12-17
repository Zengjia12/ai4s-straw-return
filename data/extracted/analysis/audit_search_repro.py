# -*- coding: utf-8 -*-
"""
独立、只读复核 Manuscript_EN_v13_20261130.md 的检索/筛选计数。

输入：原始题录导出、20261129 三层清单、稿件；OLE2 的 xlsx 副本由
convert_ole2_to_xlsx.ps1 生成。所有输出只写本脚本所在目录。

确定性去重：库内按规范化题名；跨库按规范化题名或非空规范化 DOI 的并查集。
模糊题名仅输出人工核对候选，绝不参与计数。
"""
from __future__ import annotations

from pathlib import Path
from collections import Counter, defaultdict
import csv
import difflib
import hashlib
import html
import json
import re
import unicodedata

import openpyxl
from lxml import etree, html as lxml_html

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
RAW = ROOT / "02_正式检索" / "原始题录导出"
CONV = OUT / "converted_xlsx"
BOOK = ROOT / "04_数据提取与质量评价" / "文献三层清单_检索筛选纳入_20261129.xlsx"
MANUSCRIPT = ROOT / "论文初稿" / "Manuscript_EN_v13_20261130.md"

RERUN_24 = "CNKI-20261129235516387.xls"
RERUN_19 = "CNKI-20261130000002725.xls"
SUPPLEMENTARY = {
    "CNKI-20261123215722447.xls",  # 500
    "CNKI-20261123215817461.xls",  # 344
    "CNKI-20261124150419535.xls",  # 20
}
TERMS = [
    "紫色土", "紫色砂页岩", "紫色土性", "紫色土区",
    "坡耕地", "坡地", "坡旱地", "丘陵旱地", "顺坡", "坡面",
    "秸秆还田", "秸秆覆盖", "秸秆翻埋", "秸秆粉碎", "高留茬", "秸秆腐解",
    "玉米", "玉米地", "春玉米", "夏玉米",
]


def s(v) -> str:
    return "" if v is None else str(v).strip()


def nt(title) -> str:
    """NFKC → casefold → 仅保留 ASCII 字母/数字及 CJK U+4E00–U+9FFF。"""
    text = unicodedata.normalize("NFKC", html.unescape(s(title))).casefold()
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", text)


def nd(doi) -> str:
    """NFKC/小写/去空白；去 doi: 或 DOI URL 前缀及末尾句点。"""
    d = unicodedata.normalize("NFKC", s(doi)).casefold()
    d = re.sub(r"\s+", "", d)
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", d)
    d = re.sub(r"^doi:\s*", "", d).rstrip(".")
    # VIP 学位/专利等分节若无 DOI 不得把页数、日期当 DOI。
    return d if re.match(r"^10\.\d{4,9}/\S+$", d) else ""


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def make_rec(db, file, row, title, doi="", **extra):
    d = {"db": db, "file": file, "row": row, "title": s(title), "doi": s(doi)}
    d.update(extra)
    return d


def parse_cnki_net(path: Path):
    text = path.read_bytes().decode("utf-8", errors="replace")
    out = []
    for block in text.split("{Reference Type}")[1:]:
        fields = {}
        for line in block.splitlines():
            m = re.match(r"^\{([^}]+)\}:\s*(.*)$", line.strip())
            if m:
                fields[m.group(1)] = m.group(2).strip()
        if fields.get("Title"):
            out.append(make_rec(
                "CNKI", path.name, len(out) + 1, fields["Title"], fields.get("DOI", ""),
                source=fields.get("Journal", ""), year=fields.get("Year", ""),
                abstract=fields.get("Abstract", ""), keywords=fields.get("Keywords", ""),
                doc_type=fields.get("Reference Type", ""), source_db="",
            ))
    return out


def parse_cnki_html(path: Path):
    """lxml 容错解析真实 HTML；跨页重复表头不是题录，逐次跳过。"""
    parser = etree.HTMLParser(recover=True, encoding="utf-8")
    doc = lxml_html.fromstring(path.read_bytes(), parser=parser)
    records = []
    head = None
    repeated_headers = 0
    malformed_rows = []
    rows = doc.xpath("//tr")
    for rno, tr in enumerate(rows, start=1):
        cells = [" ".join("".join(td.itertext()).replace("\u3000", " ").split())
                 for td in tr.xpath("./th|./td")]
        if not cells:
            continue
        is_header = bool(cells and cells[0] == "SrcDatabase-来源库" and any(c.startswith("Title-") for c in cells))
        if is_header:
            # 科技成果为7列（作者在前、题名在后），图书为8列（Title-书名）。
            head = [("题名" if c.startswith("Title-") else c.split("-")[-1].strip()) for c in cells]
            repeated_headers += 1 if records or repeated_headers else 0
            continue
        if head is None:
            continue
        if len(cells) != len(head):
            malformed_rows.append({"html_tr_index": rno, "columns": len(cells), "first_cells": cells[:3]})
            continue
        d = dict(zip(head, cells))
        if d.get("题名"):
            records.append(make_rec(
                "CNKI", path.name, len(records) + 1, d["题名"], d.get("DOI", ""),
                source=d.get("文献来源", ""), year=d.get("年", ""),
                abstract=d.get("摘要", ""), keywords=d.get("关键词", ""),
                doc_type=d.get("文献类型", ""), source_db=d.get("来源库", ""),
                authors=d.get("作者", ""), html_tr_index=rno,
            ))
    if head is None:
        raise ValueError(f"CNKI 未找到 Title 表头: {path}")
    # 把解析诊断挂在返回值外会复杂化；这里以模块级字典保留，供清单输出。
    CNKI_PARSE_DIAGNOSTICS[path.name] = {
        "html_tr_elements": len(rows), "records": len(records),
        "repeated_headers_skipped": repeated_headers, "malformed_rows_skipped": malformed_rows,
    }
    return records


CNKI_PARSE_DIAGNOSTICS = {}


def xlsx_rows(path: Path, sheet=None):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb[sheet] if sheet else wb[wb.sheetnames[0]]
        return [[s(v) for v in row] for row in ws.iter_rows(values_only=True)]
    finally:
        wb.close()


def find_header(rows, key, max_rows=10):
    for i, row in enumerate(rows[:max_rows]):
        if key in row:
            return i, row
    raise ValueError(f"未找到表头 {key!r}; 前几行={rows[:max_rows]!r}")


def records_after_header(rows, db, filename, header_key="题名", title_key="题名", doi_keys=("DOI", "doi", "digitalObjectIdentifier")):
    i, head = find_header(rows, header_key)
    ti = head.index(title_key)
    di = next((head.index(k) for k in doi_keys if k in head), None)
    def col(row, name):
        return row[head.index(name)] if name in head and head.index(name) < len(row) else ""
    out = []
    for rno, row in enumerate(rows[i + 1:], start=i + 2):
        if ti < len(row) and row[ti] and row[ti] != title_key:
            out.append(make_rec(
                db, filename, rno, row[ti], row[di] if di is not None and di < len(row) else "",
                source=col(row, "Source Title") or col(row, "SO") or col(row, "pubtitle") or col(row, "刊名") or col(row, "来源"),
                year=col(row, "Publication Year") or col(row, "YR") or col(row, "year") or col(row, "年"),
                abstract=col(row, "Abstract") or col(row, "AB") or col(row, "摘要"),
                keywords=col(row, "Author Keywords") or col(row, "关键词"),
                doc_type=col(row, "Document Type") or col(row, "PT") or col(row, "documentType"),
                source_db=col(row, "来源库"), authors=col(row, "Authors") or col(row, "作者"),
                unique_id=col(row, "UT (Unique WOS ID)") or col(row, "UT (Unique ID)") or col(row, "UI") or col(row, "StoreId"),
            ))
    return out


def unique_by_title(records):
    seen = {}
    for r in records:
        key = nt(r["title"])
        if key and key not in seen:
            seen[key] = r
    return list(seen.values())


class UnionFind:
    def __init__(self, n):
        self.p = list(range(n))
    def find(self, a):
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]
            a = self.p[a]
        return a
    def union(self, a, b):
        a, b = self.find(a), self.find(b)
        if a != b:
            self.p[b] = a
    def components(self):
        out = defaultdict(list)
        for i in range(len(self.p)):
            out[self.find(i)].append(i)
        return list(out.values())


def exact_components(records):
    """相同规范化题名 OR 相同非空规范化 DOI；允许传递闭包。"""
    uf = UnionFind(len(records))
    keys = defaultdict(list)
    for i, r in enumerate(records):
        if nt(r["title"]):
            keys["T:" + nt(r["title"])].append(i)
        if nd(r.get("doi", "")):
            keys["D:" + nd(r.get("doi", ""))].append(i)
    for idxs in keys.values():
        for j in idxs[1:]:
            uf.union(idxs[0], j)
    return uf.components(), keys


def component_summary(records, components, keys):
    groups = []
    for no, comp in enumerate(sorted(components, key=lambda c: min(c)), start=1):
        if len(comp) < 2:
            continue
        member_set = set(comp)
        shared = sorted(k for k, idxs in keys.items() if len(member_set.intersection(idxs)) > 1)
        groups.append({
            "group": no,
            "size": len(comp),
            "removed": len(comp) - 1,
            "databases": sorted({records[i]["db"] for i in comp}),
            "shared_keys": shared,
            "members": [{k: records[i].get(k, "") for k in
                         ("db", "file", "row", "title", "doi", "source", "year", "unique_id")}
                        for i in comp],
        })
    return groups


def brief_record(r):
    return {k: r.get(k, "") for k in ("db", "file", "row", "title", "doi", "source", "year", "doc_type", "source_db")}


def fuzzy_candidates(unmatched, pool, prefix):
    """仅为人工核对列 Top-3；不参与任何 exact/PRISMA 计数。"""
    reps = unique_by_title(pool)
    norm_pool = [(r, nt(r["title"])) for r in reps]
    rows = []
    for r in unmatched:
        a = nt(r["title"])
        scored = sorted(((difflib.SequenceMatcher(None, a, b).ratio(), q)
                         for q, b in norm_pool if a and b), key=lambda x: x[0], reverse=True)[:3]
        for rank, (score, q) in enumerate(scored, start=1):
            rows.append({
                "source_db": prefix, "source_file": r["file"], "source_row": r["row"],
                "source_title": r["title"], "candidate_rank": rank,
                "similarity_sequence_matcher": round(score, 6),
                "candidate_db": q["db"], "candidate_title": q["title"],
                "status": "仅供人工核对；未用于确定重复或任何计数",
            })
    return rows


def write_csv(name, rows, fieldnames=None):
    path = OUT / name
    if not rows:
        path.write_text("", encoding="utf-8-sig")
        return
    if fieldnames is None:
        fieldnames = list(rows[0].keys())
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def worksheet_dump(wb, name):
    ws = wb[name]
    return [[s(v) for v in row] for row in ws.iter_rows(values_only=True)]


def main():
    required = [CONV / n for n in [
        "savedrecs.xlsx", "savedrecs (2).xlsx", "savedrecs (3).xlsx", "savedrecs (4).xlsx",
        "savedrecs (5).xlsx", "savedrecs (6).xlsx", "OVID_CAB_20261129.xlsx",
        "ProQuestDocuments-2026-11-29.xlsx",
    ]]
    missing = [str(p) for p in required if not p.exists()]
    if missing:
        raise FileNotFoundError("先运行 convert_ole2_to_xlsx.ps1；缺少 " + repr(missing))

    # 1. 原始导出解析
    cnki_paths = sorted((RAW / "CNKI").glob("*.net")) + sorted((RAW / "CNKI").glob("*.xls"))
    cnki_by_file = {}
    for p in cnki_paths:
        cnki_by_file[p.name] = parse_cnki_net(p) if p.suffix.lower() == ".net" else parse_cnki_html(p)
    main_names = sorted(n for n in cnki_by_file if n not in {RERUN_24, RERUN_19})
    cnki_main = [r for n in main_names for r in cnki_by_file[n]]
    rerun24 = cnki_by_file[RERUN_24]
    rerun19 = cnki_by_file[RERUN_19]
    supplementary = [r for n in main_names if n in SUPPLEMENTARY for r in cnki_by_file[n]]

    wos_by_file = {}
    for p in sorted((RAW / "WoS").glob("*.xls")):
        converted = CONV / (p.stem + ".xlsx")
        wos_by_file[p.name] = records_after_header(xlsx_rows(converted), "WoS", p.name, "Article Title", "Article Title")
    wos = [r for rs in wos_by_file.values() for r in rs]

    wf_by_file = {}
    for p in sorted((RAW / "万方").glob("*.xlsx")):
        wf_by_file[p.name] = records_after_header(xlsx_rows(p), "Wanfang", p.name)
    wf_all = [r for rs in wf_by_file.values() for r in rs]
    wf_first = next(iter(wf_by_file.values()))

    cab_name = "OVID_CAB_20261129.xls"
    cab = records_after_header(xlsx_rows(CONV / "OVID_CAB_20261129.xlsx", "citations"), "CAB", cab_name, "TI", "TI", ("DO",))

    vip_name = "CQVIP-20261122115755.xlsx"
    vip_rows = xlsx_rows(RAW / "维普" / vip_name)
    vip = []
    vip_head = None
    vip_section = ""
    for rno, row in enumerate(vip_rows, start=1):
        if row and row[0]:
            vip_section = row[0]
        if "题名" in row:
            vip_head = row  # 每个文献类型分节独立更新表头
            continue
        if vip_head is None or len(row) < 2 or not re.fullmatch(r"\d+(?:\.0)?", row[1]):
            continue
        d = dict(zip(vip_head, row))
        if d.get("题名"):
            vip.append(make_rec("VIP", vip_name, rno, d["题名"], d.get("doi", ""),
                                source=d.get("来源", "") or d.get("学校", ""),
                                abstract=d.get("摘要", ""), keywords=d.get("关键词", ""),
                                authors=d.get("作者", ""), doc_type=vip_section))

    pq_name = "ProQuestDocuments-2026-11-29.xls"
    pq = records_after_header(xlsx_rows(CONV / "ProQuestDocuments-2026-11-29.xlsx"), "ProQuest", pq_name, "Title", "Title")

    # 2. 三层清单与判定数据（只读）
    wb = openpyxl.load_workbook(BOOK, read_only=True, data_only=True)
    sheet_cnki = []
    for rno, row in enumerate(wb["2_检索_CNKI"].iter_rows(min_row=3, values_only=True), start=3):
        if row[1]:
            sheet_cnki.append(make_rec("CNKI", BOOK.name, rno, row[1], "", authors=s(row[2]), source=s(row[3]), keywords=s(row[4])))
    sheet_wf = []
    for rno, row in enumerate(wb["3_检索_万方"].iter_rows(min_row=3, values_only=True), start=3):
        if row[2]:
            sheet_wf.append(make_rec("Wanfang", BOOK.name, rno, row[2], row[5] if len(row) > 5 else "",
                                     authors=s(row[1]), source=s(row[3]), year=s(row[4])))
    sheet_2b = []
    for rno, row in enumerate(wb["2b_CNKI摘要筛查"].iter_rows(min_row=5, values_only=True), start=5):
        if isinstance(row[0], (int, float)):
            sheet_2b.append({"row": rno, "no": row[0], "title": s(row[1]), "source": s(row[2]),
                             "code": s(row[4]), "note": s(row[5]), "in_fulltext_list": s(row[7])})
    fulltext = []
    for rno, row in enumerate(wb["4_全文筛选判定"].iter_rows(min_row=3, values_only=True), start=3):
        if row[3]:
            fulltext.append({"row": rno, "original_no": s(row[0]), "first_author": s(row[1]), "year": s(row[2]),
                             "title": s(row[3]), "source": s(row[4]), "platform": s(row[5]), "role": s(row[6]),
                             "category": s(row[7]), "original_disposition": s(row[8]), "note": s(row[9])})
    included_sheet = worksheet_dump(wb, "5_纳入研究")
    relevant_dumps = {name: worksheet_dump(wb, name) for name in ["0_总览", "7_跨库去重", "8_Renshou补充报告", "9_检索_ProQuest"]}
    wb.close()

    # 3. 每文件/每库计数
    file_rows = []
    for db, mapping in [("CNKI", cnki_by_file), ("WoS", wos_by_file), ("Wanfang", wf_by_file)]:
        for name, records in mapping.items():
            diag = CNKI_PARSE_DIAGNOSTICS.get(name, {}) if db == "CNKI" else {}
            file_rows.append({"db": db, "file": name, "raw_records": len(records),
                              "unique_normalized_titles_within_file": len(unique_by_title(records)),
                              "repeated_headers_skipped": diag.get("repeated_headers", ""),
                              "malformed_rows_skipped": len(diag.get("malformed_rows_skipped", [])) if diag else "",
                              "role": "主计数25份" if db == "CNKI" and name in main_names else
                                      ("11-29精确复跑_不计主计数" if name == RERUN_24 else
                                       ("11-30包含复跑_不计主计数" if name == RERUN_19 else
                                        ("越界增补三份之一" if name in SUPPLEMENTARY else "原始导出")))})
    cab_vip_pq_files = [("CAB", cab_name, cab), ("VIP", vip_name, vip), ("ProQuest", pq_name, pq)]
    for db, name, records in cab_vip_pq_files:
        file_rows.append({"db": db, "file": name, "raw_records": len(records),
                          "unique_normalized_titles_within_file": len(unique_by_title(records)), "role": "原始导出"})
    write_csv("export_file_counts.csv", file_rows)

    cnki_main_u = unique_by_title(cnki_main)
    wos_u = unique_by_title(wos)
    wf_u = unique_by_title(wf_first)
    cab_u = unique_by_title(cab)
    vip_u = unique_by_title(vip)
    pq_u = unique_by_title(pq)
    library_counts = {
        "WoS": {"export_files": len(wos_by_file), "raw": len(wos), "unique": len(wos_u), "duplicates": len(wos) - len(wos_u)},
        "CNKI_main25": {"export_files": len(main_names), "raw": len(cnki_main), "unique": len(cnki_main_u), "duplicates": len(cnki_main) - len(cnki_main_u)},
        "Wanfang_counted_once": {"export_files_archived": len(wf_by_file), "raw_counted": len(wf_first), "raw_physical_sum": len(wf_all),
                                 "unique": len(wf_u), "duplicates_under_count_once_rule": len(wf_first) - len(wf_u)},
        "CAB": {"export_files": 1, "raw": len(cab), "unique": len(cab_u), "duplicates": len(cab) - len(cab_u)},
        "VIP": {"export_files": 1, "raw": len(vip), "unique": len(vip_u), "duplicates": len(vip) - len(vip_u)},
        "ProQuest": {"export_files": 1, "raw": len(pq), "unique": len(pq_u), "duplicates": len(pq) - len(pq_u)},
    }
    wf_sets = [{nt(r["title"]) for r in rs} for rs in wf_by_file.values()]
    wanfang_equal = len(wf_sets) == 2 and wf_sets[0] == wf_sets[1]
    wanfang_row_audit = []
    wanfang_diagnostics = {}
    for p in sorted((RAW / "万方").glob("*.xlsx")):
        rows = xlsx_rows(p)
        current_head = None
        current_title_col = None
        section = ""
        for rno, row in enumerate(rows, start=1):
            if row and row[0]:
                section = row[0]
            if "题名" in row:
                current_head = row
                current_title_col = row.index("题名")
                wanfang_row_audit.append({"file": p.name, "row": rno, "section": section, "sequence": row[1] if len(row) > 1 else "",
                                          "title_or_marker": "题名", "row_type": "重复表头/分节表头"})
                continue
            seq = row[1] if len(row) > 1 else ""
            if re.fullmatch(r"\d+(?:\.0)?", seq):
                title = row[current_title_col] if current_title_col is not None and current_title_col < len(row) else ""
                wanfang_row_audit.append({"file": p.name, "row": rno, "section": section, "sequence": seq,
                                          "title_or_marker": title, "row_type": "有题名记录" if title else "空题名编号行"})
        wanfang_diagnostics[p.name] = {
            "worksheet_rows": len(rows), "titled_records": len(wf_by_file[p.name]),
            "numbered_rows": sum(r["row_type"] in {"有题名记录", "空题名编号行"} for r in wanfang_row_audit if r["file"] == p.name),
            "blank_title_numbered_rows": sum(r["row_type"] == "空题名编号行" for r in wanfang_row_audit if r["file"] == p.name),
            "header_rows": sum(r["row_type"] == "重复表头/分节表头" for r in wanfang_row_audit if r["file"] == p.name),
        }
    write_csv("wanfang_all_numbered_and_header_rows.csv", wanfang_row_audit)
    sheet_wf_u = unique_by_title(sheet_wf)
    raw_wf_title_set = {nt(r["title"]) for r in wf_u}
    wanfang_workbook_artifact = {
        "workbook_rows": len(sheet_wf), "workbook_unique_titles": len(sheet_wf_u),
        "workbook_titles_absent_from_raw": [r["title"] for r in sheet_wf_u if nt(r["title"]) not in raw_wf_title_set],
        "raw_titles_absent_from_workbook": [r["title"] for r in wf_u if nt(r["title"]) not in {nt(q["title"]) for q in sheet_wf_u}],
        "diagnostics": wanfang_diagnostics,
    }

    # 4. CNKI 复跑、术语、越界增补
    main_title_set = {nt(r["title"]) for r in cnki_main_u}
    screen_title_set = {nt(r["title"]) for r in sheet_cnki}
    # 条件性清洗：只修复能由原始终端字段直接证明的错位；表头伪行不进入清洗池。
    sheet_cnki_cleaned = []
    cnki_screen_repairs = []
    for r in sheet_cnki:
        if r["title"] == "Author-作者" and r.get("authors") == "Title-题名":
            cnki_screen_repairs.append({"workbook_row": r["row"], "original_title": r["title"],
                                        "corrected_title": "", "action": "删除确定的重复表头伪记录", "raw_title_verified": False})
            continue
        if r["title"] in {"周子军", "朱波", "岳自慧", "米勇", "何丙辉"} and nt(r.get("authors", "")) in main_title_set:
            corrected = r["authors"]
            cnki_screen_repairs.append({"workbook_row": r["row"], "original_title": r["title"],
                                        "corrected_title": corrected, "action": "科技成果7列错位：以原作者列恢复题名", "raw_title_verified": True})
            r = dict(r, title=corrected)
        sheet_cnki_cleaned.append(r)
    write_csv("cnki_screening_row_repairs_conditional.csv", cnki_screen_repairs)
    cleaned_screen_title_set = {nt(r["title"]) for r in sheet_cnki_cleaned}
    rerun_audit = {}
    for label, records in [("rerun_24", rerun24), ("rerun_19", rerun19)]:
        missing_main = [r for r in records if nt(r["title"]) not in main_title_set]
        missing_screen = [r for r in records if nt(r["title"]) not in screen_title_set]
        rerun_audit[label] = {
            "raw": len(records), "unique": len(unique_by_title(records)),
            "in_main25_raw_unique": len(records) - len(missing_main),
            "in_1711_screening": len(records) - len(missing_screen),
            "source_db_counts": Counter(r.get("source_db", "") for r in records),
            "missing_main_titles": [r["title"] for r in missing_main],
            "missing_screen_titles": [r["title"] for r in missing_screen],
        }
        write_csv(label + "_membership.csv", [{
            **brief_record(r), "in_main25": nt(r["title"]) in main_title_set,
            "in_1711": nt(r["title"]) in screen_title_set,
        } for r in records])
    term_counts = {}
    for term in TERMS:
        hits = [r for r in rerun19 if term in (r["title"] + "\n" + r.get("keywords", "") + "\n" + r.get("abstract", ""))]
        term_counts[term] = len(hits)
    supp_u = unique_by_title(supplementary)
    supp_in_screen = [r for r in supp_u if nt(r["title"]) in screen_title_set]
    supp_not_screen = [r for r in supp_u if nt(r["title"]) not in screen_title_set]
    main_not_screen = [r for r in cnki_main_u if nt(r["title"]) not in screen_title_set]
    supp_not_screen_set = {nt(r["title"]) for r in supp_not_screen}
    main_not_screen_set = {nt(r["title"]) for r in main_not_screen}
    supplementary_audit = {
        "files": sorted(SUPPLEMENTARY), "raw": len(supplementary), "unique": len(supp_u),
        "unique_in_1711": len(supp_in_screen), "unique_not_in_1711_database_excluded": len(supp_not_screen),
        "unique_in_conditionally_cleaned_screen": sum(nt(r["title"]) in cleaned_screen_title_set for r in supp_u),
        "unique_not_in_conditionally_cleaned_screen": sum(nt(r["title"]) not in cleaned_screen_title_set for r in supp_u),
        "all_main_unique_not_in_1711": len(main_not_screen),
        "all_main_unique_not_in_conditionally_cleaned_screen": sum(nt(r["title"]) not in cleaned_screen_title_set for r in cnki_main_u),
        "excluded_set_exactly_equals_main_minus_screen": supp_not_screen_set == main_not_screen_set,
        "excluded_set_only_difference_counts": {
            "supp_excluded_not_in_main_minus_screen": len(supp_not_screen_set - main_not_screen_set),
            "main_minus_screen_not_in_supp_excluded": len(main_not_screen_set - supp_not_screen_set),
        },
        "six_retained_titles": [r["title"] for r in supp_in_screen],
    }
    write_csv("supplementary_actual_disposition.csv", [{
        **brief_record(r), "in_1711": nt(r["title"]) in screen_title_set,
        "database_stage_excluded_under_workbook_mapping": nt(r["title"]) not in screen_title_set,
    } for r in supp_u])

    # 5. 四库精确去重、VIP/PQ 边际。分三种明确情景，绝不混用：
    # (a) 原始清洗后50条万方 + 历史VIP仅题名；(b) 工作簿误含“题名”的51条；
    # (c) 所有可用DOI（含从CNKI原始导出回填、VIP DOI列）的确定性敏感性复核。
    four = wos_u + sheet_cnki + wf_u + cab_u
    comp4, keys4 = exact_components(four)
    groups4 = component_summary(four, comp4, keys4)
    unique4, dup4 = len(comp4), len(four) - len(comp4)

    four_clean = wos_u + sheet_cnki_cleaned + wf_u + cab_u
    comp4_clean, keys4_clean = exact_components(four_clean)
    groups4_clean = component_summary(four_clean, comp4_clean, keys4_clean)

    four_artifact = wos_u + sheet_cnki + sheet_wf_u + cab_u
    comp4_artifact, keys4_artifact = exact_components(four_artifact)
    unique4_artifact, dup4_artifact = len(comp4_artifact), len(four_artifact) - len(comp4_artifact)

    cnki_doi_by_title = {}
    for r in cnki_main_u:
        if nd(r.get("doi", "")) and nt(r["title"]) not in cnki_doi_by_title:
            cnki_doi_by_title[nt(r["title"])] = r["doi"]
    sheet_cnki_enriched = [dict(r, doi=cnki_doi_by_title.get(nt(r["title"]), "")) for r in sheet_cnki]
    four_all_doi = wos_u + sheet_cnki_enriched + wf_u + cab_u
    comp4_all_doi, keys4_all_doi = exact_components(four_all_doi)
    groups4_all_doi = component_summary(four_all_doi, comp4_all_doi, keys4_all_doi)

    vip_title_only = [dict(r, doi="") for r in vip_u]
    five_title_only = four + vip_title_only
    comp5_title_only, _ = exact_components(five_title_only)
    six_title_only = five_title_only + pq_u
    comp6_title_only, _ = exact_components(six_title_only)
    vip_new_title_only = len(comp5_title_only) - len(comp4)
    pq_new_after_title_only_vip = len(comp6_title_only) - len(comp5_title_only)

    five_clean_title_only = four_clean + vip_title_only
    comp5_clean_title_only, _ = exact_components(five_clean_title_only)
    six_clean_title_only = five_clean_title_only + pq_u
    comp6_clean_title_only, _ = exact_components(six_clean_title_only)
    vip_new_clean_title_only = len(comp5_clean_title_only) - len(comp4_clean)
    pq_net_clean_title_only = len(comp6_clean_title_only) - len(comp5_clean_title_only)

    five_doi = four + vip_u
    comp5_doi, _ = exact_components(five_doi)
    six_doi = five_doi + pq_u
    comp6_doi, _ = exact_components(six_doi)
    vip_new_with_doi = len(comp5_doi) - len(comp4)
    pq_new_after_doi_vip = len(comp6_doi) - len(comp5_doi)

    five_all_doi = four_all_doi + vip_u
    comp5_all_doi, _ = exact_components(five_all_doi)
    six_all_doi = five_all_doi + pq_u
    comp6_all_doi, _ = exact_components(six_all_doi)
    vip_new_all_doi = len(comp5_all_doi) - len(comp4_all_doi)
    pq_new_all_doi = len(comp6_all_doi) - len(comp5_all_doi)

    # 历史稿件组合：51条工作簿万方（含伪记录）+ VIP仅题名 + PQ题名/DOI。
    five_artifact_title_only = four_artifact + vip_title_only
    comp5_artifact_title_only, _ = exact_components(five_artifact_title_only)
    six_artifact_title_only = five_artifact_title_only + pq_u
    comp6_artifact_title_only, _ = exact_components(six_artifact_title_only)
    vip_new_artifact = len(comp5_artifact_title_only) - len(comp4_artifact)
    pq_new_artifact = len(comp6_artifact_title_only) - len(comp5_artifact_title_only)

    def key_index(records):
        idx = defaultdict(list)
        for i, r in enumerate(records):
            if nt(r["title"]): idx["T:" + nt(r["title"])].append(i)
            if nd(r.get("doi", "")): idx["D:" + nd(r.get("doi", ""))].append(i)
        return idx

    def direct_hits(r, pool, idx):
        hits = []
        rkeys = (["T:" + nt(r["title"])] if nt(r["title"]) else []) + (["D:" + nd(r.get("doi", ""))] if nd(r.get("doi", "")) else [])
        for key in rkeys:
            hits.extend((key, pool[i]) for i in idx.get(key, []))
        return hits

    def component_new_flags(records, components, base_n):
        """新库记录是否处于没有任何 base 成员的连通分量；处理传递DOI连接。"""
        flags = {}
        members = {}
        for comp in components:
            new_members = [i for i in comp if i >= base_n]
            if not new_members:
                continue
            is_new = not any(i < base_n for i in comp)
            base_members = [records[i] for i in comp if i < base_n]
            for i in new_members:
                flags[i] = is_new
                members[i] = base_members
        return flags, members

    base4_idx = key_index(four)
    vip_flags_title, vip_members_title = component_new_flags(five_title_only, comp5_title_only, len(four))
    vip_flags_doi, vip_members_doi = component_new_flags(five_doi, comp5_doi, len(four))
    vip_rows_out = []
    for j, r in enumerate(vip_u):
        i = len(four) + j
        hits = direct_hits(r, four, base4_idx)
        title_hits = direct_hits(vip_title_only[j], four, base4_idx)
        component_members = vip_members_doi.get(i, [])
        vip_rows_out.append({
            **brief_record(r),
            "direct_title_hit": bool(title_hits),
            "direct_title_or_doi_hit": bool(hits),
            "is_new_record_TITLE_ONLY": vip_flags_title.get(i, True),
            "is_new_record_TITLE_OR_DOI": vip_flags_doi.get(i, True),
            "direct_match_keys": "; ".join(sorted({k for k, _ in hits})),
            "direct_matched_db": "; ".join(sorted({q["db"] for _, q in hits})),
            "direct_matched_titles": " || ".join(dict.fromkeys(q["title"] for _, q in hits)),
            "existing_component_members_title_or_doi": " || ".join(dict.fromkeys(q["db"] + ": " + q["title"] for q in component_members)),
        })
    write_csv("vip_94_exact_margin.csv", vip_rows_out)

    base5_title_idx = key_index(five_title_only)
    base5_doi_idx = key_index(five_doi)
    pq_flags_title, pq_members_title = component_new_flags(six_title_only, comp6_title_only, len(five_title_only))
    pq_flags_doi, pq_members_doi = component_new_flags(six_doi, comp6_doi, len(five_doi))
    pq_flags_all, _ = component_new_flags(six_all_doi, comp6_all_doi, len(five_all_doi))
    pq_flags_clean, _ = component_new_flags(six_clean_title_only, comp6_clean_title_only, len(five_clean_title_only))
    pq_rows_out = []
    for j, r in enumerate(pq_u):
        i_title, i_doi = len(five_title_only) + j, len(five_doi) + j
        hits_title_pool = direct_hits(r, five_title_only, base5_title_idx)
        hits_doi_pool = direct_hits(r, five_doi, base5_doi_idx)
        pq_rows_out.append({
            **brief_record(r),
            "is_new_record_AFTER_VIP_TITLE_ONLY": pq_flags_title.get(i_title, True),
            "is_new_record_AFTER_VIP_TITLE_OR_DOI": pq_flags_doi.get(i_doi, True),
            "is_new_record_CONDITIONAL_CLEANED_CNKI": pq_flags_clean.get(len(five_clean_title_only) + j, True),
            "is_new_record_ALL_AVAILABLE_DOI": pq_flags_all.get(len(five_all_doi) + j, True),
            "direct_hit_after_vip_title_only": bool(hits_title_pool),
            "direct_hit_after_vip_title_or_doi": bool(hits_doi_pool),
            "direct_match_keys_after_vip_title_or_doi": "; ".join(sorted({k for k, _ in hits_doi_pool})),
            "direct_matched_db_after_vip_title_or_doi": "; ".join(sorted({q["db"] for _, q in hits_doi_pool})),
            "direct_matched_titles_after_vip_title_or_doi": " || ".join(dict.fromkeys(q["title"] for _, q in hits_doi_pool)),
            "existing_component_members_title_or_doi": " || ".join(dict.fromkeys(q["db"] + ": " + q["title"] for q in pq_members_doi.get(i_doi, []))),
        })
    write_csv("proquest_26_exact_margin.csv", pq_rows_out)

    vip_unmatched_title = [r for j, r in enumerate(vip_u) if vip_flags_title.get(len(four) + j, True)]
    vip_unmatched_doi = [r for j, r in enumerate(vip_u) if vip_flags_doi.get(len(four) + j, True)]
    pq_unmatched_title = [r for j, r in enumerate(pq_u) if pq_flags_title.get(len(five_title_only) + j, True)]
    pq_unmatched_doi = [r for j, r in enumerate(pq_u) if pq_flags_doi.get(len(five_doi) + j, True)]
    pq_unmatched_all = [r for j, r in enumerate(pq_u) if pq_flags_all.get(len(five_all_doi) + j, True)]
    pq_unmatched_clean = [r for j, r in enumerate(pq_u) if pq_flags_clean.get(len(five_clean_title_only) + j, True)]
    fuzzy = (fuzzy_candidates(vip_unmatched_title, four, "VIP_TITLE_ONLY_new19") +
             fuzzy_candidates(pq_unmatched_title, five_title_only, "PQ_AFTER_VIP_TITLE_ONLY_net6_records8") +
             fuzzy_candidates(vip_unmatched_doi, four, "VIP_TITLE_OR_DOI_sensitivity") +
             fuzzy_candidates(pq_unmatched_doi, five_doi, "PQ_AFTER_VIP_TITLE_OR_DOI_sensitivity"))
    write_csv("fuzzy_title_candidates_MANUAL_REVIEW_ONLY.csv", fuzzy)
    (OUT / "exact_duplicate_groups_four_pool.json").write_text(json.dumps({
        "scenario": "清洗后万方50条；CNKI 1711按工作簿题名（不带DOI）；WoS/万方/CAB题名+DOI",
        "rule": "NFKC/casefold/仅留0-9a-z与CJK的题名相同，或规范化非空DOI相同；并查集传递闭包；无模糊匹配",
        "input_records": len(four), "unique_components": unique4, "removed_records": dup4,
        "duplicate_groups": len(groups4), "groups": groups4,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "exact_duplicate_groups_all_available_doi.json").write_text(json.dumps({
        "scenario": "敏感性：CNKI原始DOI回填至1711；万方50条；所有库题名+可用DOI",
        "input_records": len(four_all_doi), "unique_components": len(comp4_all_doi),
        "removed_records": len(four_all_doi) - len(comp4_all_doi),
        "duplicate_groups": len(groups4_all_doi), "groups": groups4_all_doi,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    # 6. 筛选/全文/纳入计数
    code_counts = Counter(r["code"] for r in sheet_2b)
    # 两条定向学位论文实际仍是 B4，以备注“学位论文定向核查补入”识别；B6 不是学位论文代码。
    targeted_theses = [r for r in sheet_2b if r["code"] == "B4" and "学位论文定向核查补入" in r["note"]]
    exclusion_codes = {"E1", "E2", "E3", "E4", "E5", "E6", "B0", "B4", "B6", "B7"}
    eligible_codes = {"A1", "A2"}
    manual_codes = {"B1", "B2"}
    fulltext_codes = {"F", "D"}
    cnki_dispositions = {
        "rows": len(sheet_2b), "code_counts": dict(sorted(code_counts.items())),
        "eligible_A1_A2": sum(code_counts[c] for c in eligible_codes),
        "already_fulltext_F_D_plus_2_targeted_B4": sum(code_counts[c] for c in fulltext_codes) + len(targeted_theses),
        "F_plus_D_only": sum(code_counts[c] for c in fulltext_codes),
        "targeted_theses_B4_titles": [r["title"] for r in targeted_theses],
        "B6_actual_titles_not_targeted_theses": [r["title"] for r in sheet_2b if r["code"] == "B6"],
        "manual_B1_B2": sum(code_counts[c] for c in manual_codes),
        "excluded_reason_codes": sum(code_counts[c] for c in exclusion_codes) - len(targeted_theses),
        "unclassified_codes": sorted(set(code_counts) - exclusion_codes - eligible_codes - manual_codes - fulltext_codes),
    }
    category_counts = Counter(r["category"] for r in fulltext)
    role_counts = Counter(r["role"] for r in fulltext)
    nonbiblio = [r for r in fulltext if "非文献文件" in r["category"] or "重复副本" in r["category"]]
    waiting = [r for r in fulltext if r["category"] == "待核"]
    retained_sheet4 = [r for r in fulltext if r["category"] in {"纳入主池（入 A）", "敏感性分析（B）"}]
    # C41 = 稿件39条资格不符 + 2条无秸秆臂；另加季别7、衍生31，总79。
    c_rows = [r for r in fulltext if r["category"] == "排除（C）"]
    no_straw = [r for r in c_rows if r["role"] == "无关（干预非秸秆）"]
    fulltext_exclusion_mapping = {
        "39_eligibility": [r for r in c_rows if r not in no_straw],
        "7_non_maize_season_or_design": [r for r in fulltext if r["category"] == "不入（季别/设计不符）"],
        "31_derivative": [r for r in fulltext if r["category"] == "同平台衍生（不重复计数）"],
        "2_no_straw_arm": no_straw,
    }
    fulltext_excluded_count = sum(len(v) for v in fulltext_exclusion_mapping.values())
    write_csv("fulltext_dispositions_readonly.csv", fulltext)

    manuscript_lines = MANUSCRIPT.read_text(encoding="utf-8").splitlines()
    appendix_labels = []
    for line in manuscript_lines:
        m = re.match(r"- (S\d+b?)\.", line)
        if m:
            appendix_labels.append(m.group(1))
    appendix_norm = nt("\n".join(line for line in manuscript_lines if re.match(r"- S\d+b?\.", line)))
    appendix_matched_sheet4 = [r for r in retained_sheet4 if nt(r["title"]) in appendix_norm]
    supporting_sheet4 = [r for r in retained_sheet4 if nt(r["title"]) not in appendix_norm]
    included_platform_rows = [row for row in included_sheet[2:] if row and re.match(r"^S\d", s(row[3] if len(row) > 3 else ""))]
    platform_count = len(included_platform_rows)
    def positive_number(v):
        try: return float(s(v)) > 0
        except ValueError: return False
    yield_platforms = [row for row in included_platform_rows if positive_number(row[6])]
    soc_platforms = [row for row in included_platform_rows if s(row[7]).startswith("是")]
    both_platforms = [row for row in included_platform_rows if positive_number(row[6]) and s(row[7]).startswith("是")]

    # 7. 稿件链条与证据边界
    identified = len(wos) + len(cnki_main) + len(wf_first) + len(cab) + len(vip) + len(pq)
    within_unique = len(wos_u) + len(cnki_main_u) + len(wf_u) + len(cab_u) + len(vip_u) + len(pq_u)
    within_dups = identified - within_unique
    after_852 = within_unique - len(supp_not_screen)
    bibliographic_108 = len(fulltext) - len(nonbiblio)
    assessed_109 = bibliographic_108 + 1  # S1b 在 8_Renshou补充报告 单独留痕
    retained_19 = len(retained_sheet4) + 1
    flow = {
        "raw_cleaned_title_only_vip": {
            "identified": identified, "within_database_duplicates": within_dups,
            "after_within_dedup": within_unique, "database_excluded": len(supp_not_screen),
            "after_database_exclusion": after_852, "four_pool_input": len(four),
            "four_pool_exact_duplicates": dup4, "four_pool_unique": unique4,
            "vip_duplicates_title_only": len(vip_u) - vip_new_title_only, "vip_new_title_only": vip_new_title_only,
            "pq_duplicate_records_after_vip": len(pq_u) - len(pq_unmatched_title),
            "pq_new_records_after_vip": len(pq_unmatched_title),
            "pq_net_additional_components": pq_new_after_title_only_vip,
            "pq_existing_components_bridged": len(pq_unmatched_title) - pq_new_after_title_only_vip,
            "screening_pool": len(comp6_title_only),
            "title_abstract_excluded_by_subtraction_not_bottom_up": len(comp6_title_only) - assessed_109,
        },
        "conditional_remove_cnki_header_and_repair_5_titles": {
            "cnki_screen_rows": len(sheet_cnki_cleaned), "four_pool_input": len(four_clean),
            "four_pool_exact_duplicates": len(four_clean) - len(comp4_clean), "four_pool_unique": len(comp4_clean),
            "vip_new_title_only": vip_new_clean_title_only,
            "pq_duplicate_records_after_vip": len(pq_u) - len(pq_unmatched_clean),
            "pq_new_records_after_vip": len(pq_unmatched_clean),
            "pq_net_additional_components": pq_net_clean_title_only,
            "pq_existing_components_bridged": len(pq_unmatched_clean) - pq_net_clean_title_only,
            "screening_pool": len(comp6_clean_title_only),
            "title_abstract_excluded_by_subtraction_not_bottom_up": len(comp6_clean_title_only) - assessed_109,
            "status": "仅条件性敏感性计算；确定伪行可删除，但必须同步复核判定底表，不能直接当作正式筛选结论",
        },
        "manuscript_reconstruction_with_wanfang_header_artifact": {
            "identified": identified + 1 + (3283 - len(cnki_main)), "within_database_duplicates": within_dups + (3283 - len(cnki_main)),
            "after_within_dedup": within_unique + 1, "database_excluded": len(supp_not_screen),
            "after_database_exclusion": after_852 + 1, "four_pool_input": len(four_artifact),
            "four_pool_exact_duplicates": dup4_artifact, "four_pool_unique": unique4_artifact,
            "vip_duplicates_title_only": len(vip_u) - vip_new_artifact, "vip_new_title_only": vip_new_artifact,
            "pq_duplicate_records_after_vip": len(pq_u) - len(pq_unmatched_title),
            "pq_new_records_after_vip": len(pq_unmatched_title),
            "pq_net_additional_components": pq_new_artifact,
            "pq_existing_components_bridged": len(pq_unmatched_title) - pq_new_artifact,
            "screening_pool": len(comp6_artifact_title_only),
            "title_abstract_excluded_by_subtraction_not_bottom_up": len(comp6_artifact_title_only) - assessed_109,
            "artifact": "万方工作簿含1条题名为‘题名’的重复表头，原始两份均只有50条实记录",
        },
        "all_available_doi_deterministic_sensitivity": {
            "four_pool_input": len(four_all_doi), "four_pool_exact_duplicates": len(four_all_doi) - len(comp4_all_doi),
            "four_pool_unique": len(comp4_all_doi),
            "vip_net_additional_components": vip_new_all_doi,
            "pq_duplicate_records_after_vip": len(pq_u) - len(pq_unmatched_all),
            "pq_new_records_after_vip": len(pq_unmatched_all),
            "pq_net_additional_components": pq_new_all_doi,
            "pq_existing_components_bridged": len(pq_unmatched_all) - pq_new_all_doi,
            "screening_pool": len(comp6_all_doi),
            "note": "只使用相同规范题名/相同DOI，不用模糊匹配；与历史脚本不同，回填CNKI DOI并启用VIP DOI",
        },
        "fulltext_sheet4_rows": len(fulltext), "nonbibliographic": len(nonbiblio),
        "bibliographic_documents": bibliographic_108, "s1b_separate_report": 1,
        "fulltext_assessed": assessed_109, "fulltext_excluded": fulltext_excluded_count,
        "waiting": len(waiting), "retained_sheet4_plus_s1b": retained_19,
        "retained_by_arithmetic": assessed_109 - fulltext_excluded_count - len(waiting),
        "appendix_B_report_labels": len(appendix_labels), "appendix_B_labels": appendix_labels,
        "remaining_supporting_by_arithmetic": retained_19 - len(appendix_labels),
        "appendix_identity_mapping_note": "Appendix B的13个标签可确认；19-13=6可确认。A/B类别与Appendix B并非一一同名映射，不用简单题名包含法强行指定6条身份。",
        "independent_platforms": platform_count, "yield_platforms": len(yield_platforms),
        "soc_platforms": len(soc_platforms), "both_platforms": len(both_platforms),
        "bottom_up_screened_pool_disposition_table_available": False,
        "bottom_up_limitation": "工作簿仅对CNKI 1711条有完整2b判定；WoS/万方/CAB/VIP/ProQuest未提供覆盖去重后筛选池、含簇ID与最终题名摘要判定的统一底表。1991（或纠错后的1990）只能由筛选池减109复算，不能独立逐条汇总。",
    }

    # 源文件清单及可审计文本
    source_paths = [p for p in sorted(RAW.rglob("*")) if p.is_file()] + [BOOK, MANUSCRIPT]
    manifest = []
    for p in source_paths:
        magic = p.read_bytes()[:16].hex()
        manifest.append({"path": str(p.relative_to(ROOT)), "bytes": p.stat().st_size, "sha256": sha256(p), "magic_hex": magic})
    write_csv("source_manifest_sha256.csv", manifest)

    results = {
        "method": {
            "title_normalization": "HTML实体解码；Unicode NFKC；casefold；删除除ASCII 0-9/a-z和CJK U+4E00–U+9FFF外的所有字符（空白、标点、连字符、括号均删除）",
            "doi_normalization": "Unicode NFKC；小写；删除全部空白；去http(s)://(dx.)doi.org/或doi:前缀；去末尾句点；仅接受10.<4–9位>/<非空后缀>；空值/页数/日期不参与匹配",
            "within_database": "每库按规范化题名去重；万方两次相同导出只计一次，另报物理原始行100；空白编号和重复表头不是题录",
            "cross_database_exact": "规范化题名相同 OR 非空规范化DOI相同，并查集形成传递闭包；重复删除数=记录数-连通分量数，不把重复组数当删除记录数",
            "fuzzy": "仅对精确匹配后新增项输出SequenceMatcher Top-3候选；不参与任何计数",
            "cnki_screen_source": "CNKI进入四库池的1711条取自20261129工作簿2_检索_CNKI，并与25份原始导出规范化题名集合逐项核对",
            "write_scope": "仅02_正式检索/复核_20261130；所有输入只读",
        },
        "library_counts": library_counts,
        "wanfang_two_title_sets_identical": wanfang_equal,
        "wanfang_workbook_artifact": wanfang_workbook_artifact,
        "cnki_parse_diagnostics": CNKI_PARSE_DIAGNOSTICS,
        "cnki_export_conventions": {
            "main25_raw": len(cnki_main), "main25_unique": len(cnki_main_u),
            "archived_bibliographic_exports_including_both_reruns": len(cnki_by_file),
            "archived_raw_including_both_reruns": sum(len(v) for v in cnki_by_file.values()),
            "main25_plus_1130_only_files": len(main_names) + 1,
            "main25_plus_1130_only_raw": len(cnki_main) + len(rerun19),
            "all_exports_unique_after_title_dedup": len(unique_by_title([r for rs in cnki_by_file.values() for r in rs])),
        },
        "rerun_audit": rerun_audit,
        "rerun19_term_record_hits": term_counts,
        "rerun19_zero_hit_terms": [k for k, v in term_counts.items() if v == 0],
        "supplementary": supplementary_audit,
        "cnki_1711_workbook_audit": {
            "rows_2_sheet": len(sheet_cnki), "rows_2b_sheet": len(sheet_2b),
            "unique_normalized_titles": len({nt(r["title"]) for r in sheet_cnki}),
            "titles_found_in_main25_raw": sum(nt(r["title"]) in main_title_set for r in sheet_cnki),
            "titles_missing_from_main25_raw": [r["title"] for r in sheet_cnki if nt(r["title"]) not in main_title_set],
            "conditional_cleaned_rows": len(sheet_cnki_cleaned),
            "conditional_cleaned_titles_found_in_main25_raw": sum(nt(r["title"]) in main_title_set for r in sheet_cnki_cleaned),
            "conditional_cleaned_unique_titles": len({nt(r["title"]) for r in sheet_cnki_cleaned}),
            "conditional_repairs": cnki_screen_repairs,
            "cnki_2563_minus_1711": len(cnki_main_u) - len(sheet_cnki),
            "cnki_2563_minus_conditional_cleaned": len(cnki_main_u) - len(sheet_cnki_cleaned),
        },
        "four_pool": {
            "input": len(four), "unique": unique4, "removed": dup4, "duplicate_groups": len(groups4),
            "group_size_distribution": dict(Counter(g["size"] for g in groups4)),
            "database_combinations": dict(Counter("+".join(g["databases"]) for g in groups4)),
            "groups_with_members_all_from_one_database": sum(len(g["databases"]) == 1 for g in groups4),
            "conditional_cleaned_cnki": {"input": len(four_clean), "unique": len(comp4_clean),
                                           "removed": len(four_clean) - len(comp4_clean),
                                           "duplicate_groups": len(groups4_clean)},
            "with_wanfang_header_artifact": {"input": len(four_artifact), "unique": unique4_artifact,
                                               "removed": dup4_artifact},
            "all_available_doi_sensitivity": {"input": len(four_all_doi), "unique": len(comp4_all_doi),
                                                "removed": len(four_all_doi) - len(comp4_all_doi),
                                                "duplicate_groups": len(groups4_all_doi)},
        },
        "vip": {"unique": len(vip_u),
                "title_only_duplicate_records": len(vip_u) - len(vip_unmatched_title),
                "title_only_new_records": len(vip_unmatched_title),
                "title_only_net_additional_components": vip_new_title_only,
                "title_only_existing_components_bridged": len(vip_unmatched_title) - vip_new_title_only,
                "title_only_new_titles": [r["title"] for r in vip_unmatched_title],
                "title_or_doi_duplicate_records": len(vip_u) - len(vip_unmatched_doi),
                "title_or_doi_new_records": len(vip_unmatched_doi),
                "title_or_doi_net_additional_components": vip_new_with_doi,
                "title_or_doi_existing_components_bridged": len(vip_unmatched_doi) - vip_new_with_doi,
                "title_or_doi_new_titles": [r["title"] for r in vip_unmatched_doi],
                "all_available_doi_net_additional_components": vip_new_all_doi},
        "proquest": {"unique": len(pq_u),
                     "after_title_only_vip_duplicate_records": len(pq_u) - len(pq_unmatched_title),
                     "after_title_only_vip_new_records": len(pq_unmatched_title),
                     "after_title_only_vip_net_additional_components": pq_new_after_title_only_vip,
                     "after_title_only_vip_existing_components_bridged": len(pq_unmatched_title) - pq_new_after_title_only_vip,
                     "after_title_only_vip_new_titles": [r["title"] for r in pq_unmatched_title],
                     "after_doi_vip_duplicate_records": len(pq_u) - len(pq_unmatched_doi),
                     "after_doi_vip_new_records": len(pq_unmatched_doi),
                     "after_doi_vip_net_additional_components": pq_new_after_doi_vip,
                     "after_doi_vip_existing_components_bridged": len(pq_unmatched_doi) - pq_new_after_doi_vip,
                     "after_doi_vip_new_titles": [r["title"] for r in pq_unmatched_doi],
                     "all_available_doi_duplicate_records": len(pq_u) - len(pq_unmatched_all),
                     "all_available_doi_new_records": len(pq_unmatched_all),
                     "all_available_doi_net_additional_components": pq_new_all_doi,
                     "all_available_doi_new_titles": [r["title"] for r in pq_unmatched_all]},
        "cnki_dispositions": cnki_dispositions,
        "fulltext": {"category_counts": dict(category_counts), "role_counts": dict(role_counts),
                     "exclusion_group_counts": {k: len(v) for k, v in fulltext_exclusion_mapping.items()},
                     "nonbibliographic_titles": [r["title"] for r in nonbiblio],
                     "waiting_titles": [r["title"] for r in waiting],
                     "retained_sheet4_titles": [r["title"] for r in retained_sheet4],
                     "no_straw_arm_titles": [r["title"] for r in no_straw]},
        "flow": flow,
        "manuscript_excerpt_lines": {str(n): manuscript_lines[n - 1] for n in [33, 35, 270, 272, 274]},
        "relevant_workbook_dumps": relevant_dumps,
        "included_sheet_dump": included_sheet,
    }
    (OUT / "audit_results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2, default=lambda x: dict(x)), encoding="utf-8")

    summary = {
        "library_counts": library_counts,
        "wanfang_two_title_sets_identical": wanfang_equal,
        "wanfang_workbook_artifact": wanfang_workbook_artifact,
        "cnki_export_conventions": results["cnki_export_conventions"],
        "rerun_audit": rerun_audit,
        "supplementary": {k: v for k, v in supplementary_audit.items() if k != "six_retained_titles"},
        "cnki_1711": {k: v for k, v in results["cnki_1711_workbook_audit"].items() if k != "titles_missing_from_main25_raw"},
        "four_pool": results["four_pool"], "vip": {k: v for k, v in results["vip"].items() if k != "new_titles"},
        "proquest": {k: v for k, v in results["proquest"].items() if k != "new_titles_after_vip"},
        "cnki_dispositions": cnki_dispositions, "fulltext": results["fulltext"], "flow": flow,
    }
    (OUT / "audit_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
