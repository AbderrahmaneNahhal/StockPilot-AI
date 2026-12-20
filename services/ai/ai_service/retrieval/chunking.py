"""Canonical spans for the four fixed retrieval projections."""

from dataclasses import dataclass
from typing import Literal
import re

from packages.interservice.delegation import fingerprint
from ai_service.retrieval.corpus import lexical

Strategy = Literal["structural", "sliding", "parent-child", "contextual"]
STRATEGIES = ("structural", "sliding", "parent-child", "contextual")
TABLE = re.compile(r"(?:^\|[^\n]*\|[ \t]*(?:\n|$)){2,}", re.MULTILINE)
BOUNDARY = re.compile(r"\n[ \t]*\n|[.!?؟؛](?=\s|$)")


@dataclass(frozen=True)
class Fragment:
    id: str
    source_key: str
    anchor: str
    start: int
    end: int
    excerpt: str
    rendered: str
    normalized: str
    tokens: int
    strategy: Strategy
    parent: str | None = None


def sections_of_blocks(text):
    previous = 0
    for table in TABLE.finditer(text):
        if table.start() > previous:
            yield previous, table.start(), ""
        rows = table[0].splitlines()
        has_divider = bool(re.fullmatch(r"[|:\s-]+", rows[1]))
        header = "\n".join(rows[:2 if has_divider else 1])
        yield table.start(), table.end(), header
        previous = table.end()
    if previous < len(text):
        yield previous, len(text), ""


def project(document, tokenizer):
    fragments = {}

    def emit(section, start, end, strategy, rendered, tokens, parent):
        excerpt = document.canonical[start:end]
        key = fingerprint({"revision": document.meta.key, "strategy": strategy,
                           "start": start, "end": end, "parent": parent})
        item = Fragment(key, document.meta.key, section.anchor, start, end, excerpt,
                        rendered, lexical(rendered), tokens, strategy, parent)
        fragments[key] = item
        return item

    def cut(section, start, end, strategy, target, ceiling, overlap, title, header, parent=None):
        whole = document.canonical
        text = whole[start:end]
        offsets = tokenizer.offsets(text)
        if not offsets:
            return
        boundary_pattern = re.compile(r"\n|$") if header else BOUNDARY
        boundaries = sorted({match.end() for match in boundary_pattern.finditer(text)} | {len(text)})
        preamble = " ".join(filter(None, (document.meta.key, section.anchor, title))) + "\n"
        begin = 0
        while begin < len(offsets):
            previous = begin
            low = offsets[begin][0]
            if header:
                low = text.rfind("\n", 0, low) + 1
            stop = min(len(offsets), begin + ceiling)
            while stop > begin:
                high = offsets[stop - 1][1] if stop < len(offsets) else len(text)
                legal = [b for b in boundaries if low < b <= high]
                if header:
                    if not legal:
                        break
                    high = legal[-1]
                    if low == 0 and text.startswith(header) and high < len(header):
                        break
                elif strategy in ("structural", "contextual", "parent-child") and parent is None and stop < len(offsets):
                    preferred = offsets[min(stop - 1, begin + target - 1)][1]
                    near = [b for b in legal if b >= preferred // 2 + low // 2]
                    if near:
                        high = min(near, key=lambda b: (abs(b - preferred), -b))
                raw = text[low:high]
                excerpt = raw.strip()
                render = preamble + (header + "\n" if header and not excerpt.startswith(header) else "") + excerpt
                tokens = tokenizer.count(render)
                if excerpt and tokens <= ceiling:
                    left = start + low + len(raw) - len(raw.lstrip())
                    right = start + low + len(raw.rstrip())
                    yield emit(section, left, right, strategy, render, tokens, parent)
                    consumed = sum(1 for a, _ in offsets if a < high)
                    if consumed >= len(offsets):
                        return
                    advance = max(begin + 1, consumed - overlap)
                    while advance < len(offsets) and (
                        offsets[advance][0] <= low or header and text.rfind("\n", 0, offsets[advance][0]) + 1 <= low
                    ):
                        advance += 1
                    begin = advance
                    break
                stop -= max(1, tokens - ceiling)
            else:
                raise ValueError("Fragment documentaire hors budget.")
            # A structural unit that cannot be emitted must fail instead of clipping the source.
            if begin == previous:
                raise ValueError("Impossible de conserver une unité documentaire entière.")

    for section in document.sections:
        spans = tokenizer.offsets(section.title)
        contextual = section.title[:spans[39][1]] if len(spans) >= 40 else section.title
        for first, last, header in sections_of_blocks(document.canonical[section.start:section.end]):
            start, end = section.start + first, section.start + last
            list(cut(section, start, end, "structural", 200, 300, 0, "", header))
            list(cut(section, start, end, "sliding", 240, 240, 40, "", header))
            list(cut(section, start, end, "contextual", 200, 300, 0, contextual, header))
            parents = tuple(cut(section, start, end, "parent-child", 200, 300, 0, "", header))
            for parent in parents:
                list(cut(section, parent.start, parent.end, "parent-child", 120, 120, 20, "", header, parent.id))
    return tuple(fragments.values())
