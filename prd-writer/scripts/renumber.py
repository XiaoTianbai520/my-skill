#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PRD 标题编号重排器（prd-writer skill 配套）

在删除条目或中间插入条目后，按「同级从 1 连续」规则重排全部标题编号。
算法幂等：对编号已正确的文档跑一遍，输出与输入完全一致。

用法：
    python renumber.py <prd.md>                    # 打印重排结果与差异，不写文件
    python renumber.py <prd.md> --write            # 写回原文件（先备份为 <prd.md>.bak）
    python renumber.py <prd.md> --write --update-refs
                                                    # 同时把正文里的旧编号引用替换为新编号

安全说明：
    - 只改标题行的编号部分，标题文字、层级、正文一律不动
    - --update-refs 会替换正文中形如 2.1.3 的编号引用，按「长度降序 + 临时占位」避免连锁误替换；
      默认关闭，因为正文引用可能是巧合数字（如"响应时间 2.1 秒"）
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
NUM_TITLE_RE = re.compile(r"^(\d+(?:\.\d+)*)(\.)?(\s+)(.*)$")


def renumber(lines: list[str]):
    """返回 (新行列表, 编号映射 old->new)。

    计数按 (层级, 父编号) 持久化，pop 栈不会丢失已用掉的序号。
    """
    out: list[str] = []
    mapping: dict[str, str] = {}
    stack: list[tuple[int, str]] = []      # (level, num)，用于确定父编号
    counters: dict[tuple[int, str], int] = {}

    for text in lines:
        hm = HEADING_RE.match(text)
        if not hm or not text.lstrip().startswith("#"):
            out.append(text)
            continue

        hashes, body = hm.group(1), hm.group(2).strip()
        level = len(hashes)
        if level == 1:
            out.append(text)  # 文档大标题不带编号，原样保留
            continue

        nm = NUM_TITLE_RE.match(body)
        if not nm:
            out.append(text)
            continue

        old_num = nm.group(1)
        gap = nm.group(3)
        title = nm.group(4)

        while stack and stack[-1][0] >= level:
            stack.pop()
        prefix = stack[-1][1] if stack else ""
        key = (level, prefix)
        counters[key] = counters.get(key, 0) + 1
        new_num = f"{prefix}.{counters[key]}" if prefix else str(counters[key])
        stack.append((level, new_num))

        if new_num != old_num:
            mapping[old_num] = new_num
        dot = "." if level == 2 else ""
        out.append(f"{hashes} {new_num}{dot}{gap}{title}")

    return out, mapping


def update_refs(lines: list[str], mapping: dict[str, str], heading_lines: set[int]) -> list[str]:
    """把正文中的旧编号引用替换为新编号（标题行本身不动）。"""
    if not mapping:
        return lines
    ordered = sorted(mapping.items(), key=lambda kv: -len(kv[0]))
    placeholder = "\x00REF{}\x00"
    out = []
    for i, text in enumerate(lines, start=1):
        if i in heading_lines:
            out.append(text)
            continue
        staged = text
        for idx, (old, _new) in enumerate(ordered):
            staged = re.sub(rf"(?<![\d.]){re.escape(old)}(?![\d.])", placeholder.format(idx), staged)
        for idx, (old, new) in enumerate(ordered):
            staged = staged.replace(placeholder.format(idx), new)
        out.append(staged)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="PRD 标题编号重排器")
    ap.add_argument("path")
    ap.add_argument("--write", action="store_true", help="写回原文件，并生成 .bak 备份")
    ap.add_argument("--update-refs", action="store_true", help="同步替换正文中的编号引用")
    args = ap.parse_args()

    p = Path(args.path)
    if not p.is_file():
        print(f"文件不存在：{p}", file=sys.stderr)
        return 2
    original = p.read_text(encoding="utf-8").splitlines()

    new_lines, mapping = renumber(original)
    if args.update_refs:
        heading_lines = {i for i, t in enumerate(original, start=1)
                         if HEADING_RE.match(t) and t.lstrip().startswith("#")}
        new_lines = update_refs(new_lines, mapping, heading_lines)

    if not mapping:
        print(f"✓ 编号已连续，无需重排：{p}")
        return 0

    print(f"发现 {len(mapping)} 处编号需要重排：")
    for old, new in sorted(mapping.items(), key=lambda kv: (kv[0].count("."), kv[0])):
        print(f"  {old} → {new}")

    if args.write:
        p.with_suffix(p.suffix + ".bak").write_text("\n".join(original) + "\n", encoding="utf-8")
        p.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
        print(f"✓ 已写回 {p}（备份：{p}.bak）")
        if not args.update_refs:
            print("  提示：正文里如有编号引用（如「见 2.2.3」），请人工核对，或加 --update-refs 重跑。")
    else:
        print("\n--- 预览（未写文件，加 --write 生效）---")
        for i, (a, b) in enumerate(zip(original, new_lines), start=1):
            if a != b:
                print(f"L{i}:\n  - {a}\n  + {b}")
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(main())
