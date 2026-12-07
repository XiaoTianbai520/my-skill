#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
轻量四段式 PRD 格式校验器（prd-writer skill 配套）

检查对象：SKILL.md 与 references/format-spec.md 中定义的全部格式约束。
退出码：0 = 无 error（warning 不影响退出码）；1 = 存在 error；2 = 文件无法读取。

用法：
    python check_prd.py <prd.md>
    python check_prd.py <prd.md> --json          # 输出 JSON，便于程序处理
    python check_prd.py <prd.md> --max-warn 0    # 把 warning 也视为失败
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

# ---------------------------------------------------------------- 常量定义

FIXED_CHAPTERS = ["项目概述", "产品功能需求", "产品原型设计", "用户体验需求"]

FIELDS_CH1_USERS = {"主要用户", "次要用户", "使用场景"}
FIELDS_CH2 = {
    "用户故事", "功能描述", "验收标准", "适用场景",
    "前置条件",
}
# 第 2 章禁用字段：内容应并入验收标准或功能描述，详见 references/format-spec.md §3.2.1
BANNED_CH2 = {"优先级", "业务规则", "异常处理"}
BANNED_HINT = {
    "优先级": "优先级属于排期决策，应放在任务系统而非 PRD，请直接删除",
    "业务规则": "业务规则内容应并入「验收标准」（可验证的约束）或「功能描述」（范围说明）",
    "异常处理": "边界与失败情况也是需求的一部分，应写成「验收标准」子项，句式为「当 X 时，系统应 Y」",
}
FIELDS_CH3 = {"布局", "元素", "交互"}

REQUIRED_CH3 = ["布局", "元素", "交互"]

H1_RE = re.compile(r"^#\s+(.+?)\s*$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
NUM_TITLE_RE = re.compile(r"^(\d+(?:\.\d+)*)(\.)?( +)(.*)$")
FIELD_RE = re.compile(r"^(\s*)-\s+\*\*([^*]+)\*\*\s*([:：])\s?(.*)$")
SUBLIST_RE = re.compile(r"^(\s*)-\s+(.*)$")
ORDERED_RE = re.compile(r"^\s*\d+[.)]\s+\S")
TABLE_RE = re.compile(r"^\s*\|")
FENCE_RE = re.compile(r"^\s*(```|~~~)")
INLINE_CODE_RE = re.compile(r"`[^`]+`")
HR_RE = re.compile(r"^\s*-{3,}\s*$")
# 只匹配彩色 emoji 主体区（U+1F000 以上）与变体选择符。
# 刻意不包含箭头（U+2190-21FF）、技术符号（U+2300-23FF）、带圈数字（U+2460-24FF）：
# 这些是正常的中文写作符号（如 →、①），不是 emoji。
EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF\uFE0F]")
PLACEHOLDER_RE = re.compile(r"\[(待确认|待补充|TODO|todo)[^\]]*\]")
DIGIT_RE = re.compile(r"\d")
MERMAID_RE = re.compile(r"^\s*(graph|flowchart|sequenceDiagram|erDiagram|stateDiagram)")


# ---------------------------------------------------------------- 数据结构

class Issue:
    __slots__ = ("code", "level", "line", "msg")

    def __init__(self, code: str, level: str, line: int, msg: str):
        self.code = code
        self.level = level
        self.line = line
        self.msg = msg

    def to_dict(self) -> dict:
        return {"code": self.code, "level": self.level, "line": self.line, "message": self.msg}


class Heading:
    __slots__ = ("line", "level", "raw", "num", "has_trailing_dot", "gap", "title", "own_body", "fields")

    def __init__(self, line: int, level: int, raw: str):
        self.line = line
        self.level = level
        self.raw = raw
        self.num = None
        self.has_trailing_dot = False
        self.gap = ""
        self.title = raw
        self.own_body: list[tuple[int, str]] = []
        self.fields: list[dict] = []

    @property
    def segments(self) -> int:
        return len(self.num.split(".")) if self.num else 0

    def field(self, name: str):
        for f in self.fields:
            if f["name"] == name:
                return f
        return None

    def field_names(self) -> list[str]:
        return [f["name"] for f in self.fields]

    def own_body_nonblank(self) -> bool:
        return any(t.strip() for _, t in self.own_body)


# ---------------------------------------------------------------- 解析

def parse_heading(line_no: int, raw: str) -> Heading:
    hashes = len(raw) - len(raw.lstrip("#"))
    body = raw[hashes:].strip()
    h = Heading(line_no, hashes, body)
    m = NUM_TITLE_RE.match(h.title)
    if m:
        h.num = m.group(1)
        h.has_trailing_dot = bool(m.group(2))
        h.gap = m.group(3)
        h.title = m.group(4)
    return h


def collect_fields(body: list[tuple[int, str]]) -> list[dict]:
    fields: list[dict] = []
    cur = None
    for line_no, text in body:
        fm = FIELD_RE.match(text)
        if fm:
            cur = {
                "name": fm.group(2).strip(),
                "colon": fm.group(3),
                "value": fm.group(4).strip(),
                "subs": [],
                "line": line_no,
            }
            fields.append(cur)
            continue
        sm = SUBLIST_RE.match(text)
        if sm and len(sm.group(1)) > 0 and cur is not None:
            cur["subs"].append({"text": sm.group(2).strip(), "indent": len(sm.group(1)), "line": line_no})
            continue
        if text.strip() == "":
            continue
        cur = None
    return fields


def parse(lines: list[str]):
    h1 = None
    headings: list[Heading] = []
    for i, text in enumerate(lines, start=1):
        if text.startswith("# ") and h1 is None and not headings:
            m = H1_RE.match(text)
            h1 = {"line": i, "text": m.group(1) if m else text[2:].strip()}
            continue
        hm = HEADING_RE.match(text)
        if hm and text.lstrip().startswith("#"):
            headings.append(parse_heading(i, text))

    for idx, h in enumerate(headings):
        end = len(lines)
        for nxt in headings[idx + 1:]:
            end = nxt.line - 1
            break
        h.own_body = [(n, lines[n - 1]) for n in range(h.line + 1, end + 1)]
        h.fields = collect_fields(h.own_body)
    return h1, headings


# ---------------------------------------------------------------- 校验

class Checker:
    def __init__(self, lines: list[str]):
        self.lines = lines
        self.issues: list[Issue] = []
        self.h1, self.headings = parse(lines)

    def add(self, code: str, level: str, line: int, msg: str):
        self.issues.append(Issue(code, level, line, msg))

    # -- 逐行扫描：禁止元素 / 缩进 / 分隔线
    def scan_lines(self):
        in_fence = False
        for i, text in enumerate(self.lines, start=1):
            stripped = text.strip()

            if FENCE_RE.match(text):
                in_fence = not in_fence
                self.add("E012", "error", i, "禁止使用代码块围栏（``` 或 ~~~）")
                continue
            if in_fence:
                continue

            if TABLE_RE.match(text):
                self.add("E012", "error", i, "禁止使用表格（行首为 |）")
            if ORDERED_RE.match(text):
                self.add("E012", "error", i, "禁止使用有序列表，编号已由标题承担")
            if INLINE_CODE_RE.search(text) and not stripped.startswith("#"):
                self.add("E012", "error", i, "禁止使用行内代码（`）")
            if MERMAID_RE.match(text):
                self.add("E012", "error", i, "禁止使用 Mermaid 图表语法")
            if EMOJI_RE.search(text):
                self.add("E012", "error", i, "禁止使用 emoji")

            sm = SUBLIST_RE.match(text)
            if sm:
                indent = len(sm.group(1))
                if indent % 2 != 0:
                    self.add("E016", "error", i, f"列表缩进 {indent} 空格，应为 2 的倍数")

            if HR_RE.match(text):
                nxt = ""
                for j in range(i, len(self.lines)):
                    if self.lines[j].strip():
                        nxt = self.lines[j]
                        break
                if not nxt.startswith("## "):
                    self.add("E013", "error", i, "分隔线 --- 只能出现在一级章节之间（其后必须紧跟 ## 标题）")

            fm = FIELD_RE.match(text)
            if fm:
                if fm.group(3) == "：":
                    self.add("W008", "warn", i, f"字段「{fm.group(2).strip()}」使用了全角冒号，应为半角 :")
                if PLACEHOLDER_RE.search(fm.group(4)):
                    self.add("W004", "warn", i, f"字段「{fm.group(2).strip()}」含占位符，待用户补充")

            if PLACEHOLDER_RE.search(text) and not fm:
                self.add("W004", "warn", i, "含 [待确认]/[TODO] 占位符，待用户补充")

    # -- 标题结构
    def check_headings(self):
        if self.h1 is None:
            self.add("E001", "error", 1, "缺少一级标题 # {产品名称}产品需求文档 (PRD)")
        elif not re.match(r"^.+产品需求文档 \(PRD\)$", self.h1["text"]):
            self.add("E002", "error", self.h1["line"],
                     f"H1 应为「{{产品名称}}产品需求文档 (PRD)」，当前为「{self.h1['text']}」")

        if not self.headings:
            self.add("E003", "error", 1, "缺少任何章节标题")
            return

        prev_level = 1
        for h in self.headings:
            if h.level > 5:
                self.add("E008", "error", h.line, "标题层级超过 #####，请拆成平级兄弟节点")
            if h.num is None:
                self.add("E005", "error", h.line, f"标题「{h.title}」缺少编号")
                prev_level = h.level
                continue
            if h.level - prev_level > 1:
                self.add("E004", "error", h.line, f"标题层级跳级：从 {prev_level} 级直接到 {h.level} 级")
            prev_level = h.level

            if h.gap != " ":
                self.add("E009", "error", h.line, f"编号与标题文字之间必须恰好一个空格，当前为 {len(h.gap)} 个")
            if h.segments > 4:
                self.add("E008", "error", h.line, f"编号 {h.num} 超过 4 段，请拆成平级兄弟节点")
            if h.segments != h.level - 1:
                self.add("E005", "error", h.line,
                         f"编号 {h.num}（{h.segments} 段）与标题层级 {h.level} 不匹配，应为 {h.level - 1} 段")
            if h.level > 2 and h.has_trailing_dot:
                self.add("E005", "error", h.line, f"只有一级章节编号带尾点，{h.num}. 应写作 {h.num}")

        self.check_chapters()
        self.check_numbering()

    def check_chapters(self):
        chapters = [h for h in self.headings if h.level == 2]
        if not chapters:
            self.add("E003", "error", 1, "缺少一级章节 ## 1. 项目概述 等")
            return
        nums = [c.num for c in chapters]
        titles = [c.title for c in chapters]
        if nums != ["1", "2", "3", "4"]:
            self.add("E003", "error", chapters[0].line,
                     f"一级章节编号必须依次为 1/2/3/4，当前为 {nums}")
        for c in chapters:
            idx = int(c.num) - 1 if c.num and c.num.isdigit() else -1
            expected = FIXED_CHAPTERS[idx] if 0 <= idx < len(FIXED_CHAPTERS) else None
            if expected and c.title != expected:
                self.add("E003", "error", c.line,
                         f"第 {c.num} 章标题必须为「{expected}」，当前为「{c.title}」")

    def check_numbering(self):
        counters: dict[tuple[int, str], int] = {}
        for h in self.headings:
            if h.num is None:
                continue
            parent = self.parent_of(h)
            parent_num = parent.num if parent else ""
            key = (h.level, parent_num)
            counters[key] = counters.get(key, 0) + 1
            expected = f"{parent_num}.{counters[key]}" if parent_num else str(counters[key])
            if h.num != expected:
                self.add("E006", "error", h.line,
                         f"编号应为 {expected}（同级连续），当前为 {h.num}")
            elif parent and not h.num.startswith(parent.num + "."):
                self.add("E007", "error", h.line,
                         f"子级编号 {h.num} 的前缀应与父级 {parent.num} 一致")

    def parent_of(self, h: Heading):
        idx = self.headings.index(h)
        for prev in reversed(self.headings[:idx]):
            if prev.level < h.level:
                return prev
        return None

    def children_of(self, h: Heading):
        idx = self.headings.index(h)
        out = []
        for nxt in self.headings[idx + 1:]:
            if nxt.level <= h.level:
                break
            if nxt.level == h.level + 1:
                out.append(nxt)
        return out

    # -- 字段与必填项
    def check_fields(self):
        for h in self.headings:
            chapter = self.chapter_of(h)
            if h.level == 2:
                continue
            self.validate_field_names(h, chapter)
            self.check_required(h, chapter)
            self.check_field_quality(h, chapter)

    def chapter_of(self, h: Heading):
        idx = self.headings.index(h)
        for prev in reversed(self.headings[:idx + 1]):
            if prev.level == 2:
                return prev.num
        return None

    def section_of(self, h: Heading):
        idx = self.headings.index(h)
        for prev in reversed(self.headings[:idx + 1]):
            if prev.level == 3:
                return prev.num
        return None

    def validate_field_names(self, h: Heading, chapter):
        if chapter == "1":
            sec = self.section_of(h)
            if sec == "1.2":
                return  # 产品目标是加粗短语列表，不受字段词典约束
            if sec == "1.3":
                allowed, ctx = FIELDS_CH1_USERS, "1.3 目标用户"
            else:
                return
        elif chapter == "2":
            allowed, ctx = FIELDS_CH2, "第 2 章功能需求"
        elif chapter == "3":
            allowed, ctx = FIELDS_CH3, "第 3 章原型设计"
        else:
            return  # 第 4 章字段名可按维度自定

        for f in h.fields:
            if chapter == "2" and f["name"] in BANNED_CH2:
                self.add("E011", "error", f["line"],
                         f"第 2 章禁用字段「{f['name']}」：{BANNED_HINT[f['name']]}")
                continue
            if f["name"] not in allowed:
                self.add("E011", "error", f["line"],
                         f"{ctx} 中出现词典外字段「{f['name']}」，允许：{'/'.join(sorted(allowed))}")

    def check_required(self, h: Heading, chapter):
        names = h.field_names()
        kids = self.children_of(h)

        if h.level == 2 and not kids and not h.own_body_nonblank():
            self.add("E015", "error", h.line, f"章节「{h.title}」为空")
        if h.level >= 3 and not kids and not h.own_body_nonblank():
            self.add("E015", "error", h.line, f"章节「{h.title}」为空")

        if chapter == "1":
            sec = self.section_of(h)
            if sec == "1.1" and h.level == 3:
                if not any(not SUBLIST_RE.match(t) and t.strip() for _, t in h.own_body):
                    self.add("E014", "error", h.line, "1.1 产品背景应为自由段落（2-4 句），当前缺少正文")
            if sec == "1.2" and h.level == 3:
                items = [t for _, t in h.own_body if SUBLIST_RE.match(t)]
                if len(items) < 3:
                    self.add("W005", "warn", h.line, f"1.2 产品目标建议 3-5 条，当前 {len(items)} 条")
            if sec == "1.3" and h.level == 3:
                for req in ("主要用户", "使用场景"):
                    if req not in names:
                        self.add("E014", "error", h.line, f"1.3 目标用户缺少必填字段「{req}」")

        if chapter == "2":
            if h.level == 4:
                for req in ("用户故事", "功能描述"):
                    if req not in names:
                        self.add("E014", "error", h.line, f"功能点「{h.title}」缺少必填字段「{req}」")
                if not kids and "验收标准" not in names:
                    self.add("E014", "error", h.line,
                             f"功能点「{h.title}」缺少必填字段「验收标准」（有子功能时由子功能承担）")
            if h.level == 5:
                if "功能描述" not in names:
                    self.add("E014", "error", h.line, f"子功能「{h.title}」缺少必填字段「功能描述」")
                if "用户故事" in names:
                    self.add("W007", "warn", h.line,
                             f"子功能「{h.title}」不应写用户故事，父级已交代角色与收益")

        if chapter == "3" and h.level == 3:
            for req in REQUIRED_CH3:
                if req not in names:
                    self.add("E014", "error", h.line, f"界面「{h.title}」缺少必填字段「{req}」")

        if chapter == "4" and h.level == 3:
            pass

    def check_field_quality(self, h: Heading, chapter):
        for f in h.fields:
            if not f["value"] and not f["subs"]:
                self.add("W001", "warn", f["line"], f"字段「{f['name']}」为空")
            if f["name"] == "验收标准":
                if not f["subs"]:
                    self.add("W002", "warn", f["line"], "验收标准建议写成 2-4 条子列表")
                elif not any(DIGIT_RE.search(s["text"]) for s in f["subs"]):
                    self.add("W003", "warn", f["line"],
                             "验收标准中没有任何可量化项（数字/比例/时间/条数）")

    def check_chapter4_shape(self):
        ch4 = [h for h in self.headings if h.level == 2 and h.num == "4"]
        if not ch4:
            return
        subs = self.children_of(ch4[0])
        if len(subs) < 3:
            self.add("W006", "warn", ch4[0].line,
                     f"第 4 章建议至少 3 个二级标题（易用性/响应性/可访问性），当前 {len(subs)} 个")

    def run(self):
        self.scan_lines()
        self.check_headings()
        if self.headings:
            self.check_fields()
            self.check_chapter4_shape()
        return self.issues


def heading_nonblank(h: Heading) -> bool:
    return any(t.strip() for _, t in h.own_body)


# ---------------------------------------------------------------- 报告

def format_text(issues: list[Issue], path: str) -> str:
    errors = [i for i in issues if i.level == "error"]
    warns = [i for i in issues if i.level == "warn"]
    out = [f"PRD 格式校验：{path}", ""]
    if errors:
        out.append(f"✗ Error（{len(errors)}）")
        for i in sorted(errors, key=lambda x: x.line):
            out.append(f"  [{i.code}] L{i.line}: {i.msg}")
        out.append("")
    if warns:
        out.append(f"! Warning（{len(warns)}）")
        for i in sorted(warns, key=lambda x: x.line):
            out.append(f"  [{i.code}] L{i.line}: {i.msg}")
        out.append("")
    if not issues:
        out.append("✓ 格式校验全部通过，未发现问题。")
    elif not errors:
        out.append("✓ 无格式错误（存在 warning，请逐条确认是否为刻意为之）。")
    else:
        out.append(f"✗ 共 {len(errors)} 处格式错误，请修复后重跑。")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description="轻量四段式 PRD 格式校验器")
    ap.add_argument("path", help="PRD markdown 文件路径")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--max-warn", type=int, default=-1,
                    help="允许的 warning 数量上限，超过则退出码为 1（默认不限制）")
    args = ap.parse_args()

    p = Path(args.path)
    if not p.is_file():
        print(f"文件不存在：{p}", file=sys.stderr)
        return 2
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except UnicodeDecodeError:
        lines = p.read_text(encoding="utf-8-sig").splitlines()

    issues = Checker(lines).run()
    errors = [i for i in issues if i.level == "error"]
    warns = [i for i in issues if i.level == "warn"]

    if args.json:
        print(json.dumps({
            "path": str(p),
            "passed": not errors,
            "error_count": len(errors),
            "warning_count": len(warns),
            "issues": [i.to_dict() for i in issues],
        }, ensure_ascii=False, indent=2))
    else:
        print(format_text(issues, str(p)))

    if errors:
        return 1
    if args.max_warn >= 0 and len(warns) > args.max_warn:
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(main())
