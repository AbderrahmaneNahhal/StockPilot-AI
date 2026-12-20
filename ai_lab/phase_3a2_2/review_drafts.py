"""Compare two local drafts without ingestion, evaluation data, or Docker."""

import argparse
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re
from statistics import median
from unicodedata import category, normalize

from draft2 import ROOT, REGISTERS

ANCHOR = re.compile(r"^## ([a-z0-9-]+) \| [^\n]{1,140}$", re.MULTILINE)
NUMBER = re.compile(r"(?<!\w)\d+(?!\w)")
BASE = ROOT / "ai_lab/datasets/synthetic"
TOKENIZER = ROOT / "ai_lab/models/phase_2b/e5/tokenizer.json"
LOCK = ROOT / "ai_lab/configs/phase_3a2_2/protocol-lock.json"


def digest(raw):
    return sha256(raw).hexdigest()


def load(folder):
    manifest = json.loads((folder / "manifest.json").read_bytes())
    review = json.loads((folder / "review.json").read_bytes())
    assert manifest["approval"]["state"] == "draft"
    family_groups = {family: split for split, families in review["groups_by_partition"].items() for family in families}
    assert len(family_groups) == 9 and set(Counter(family_groups.values()).values()) == {3}
    documents = []
    by_key = {}
    groups = defaultdict(set)
    for meta in manifest["documents"]:
        key = f"{meta['source']}@{meta['revision']}"
        raw = (folder / (key + ".md")).read_bytes()
        text = raw.decode("utf8").replace("\r\n", "\n").replace("\r", "\n")
        assert key not in by_key and len(raw) <= 65536 and len(text) <= 24000, key
        assert all(category(char) not in {"Cc","Cf"} or char in "\n\t" for char in text), key
        assert digest(raw) == meta["original_sha256"], key
        assert digest(text.encode()) == meta["canonical_sha256"], key
        assert digest(normalize("NFC",text).encode()) == meta["canonical_sha256"], key
        anchors = list(ANCHOR.finditer(text))
        sections = {anchor[1]: text[anchor.end():anchors[index+1].start() if index+1 < len(anchors) else None].strip()
                    for index, anchor in enumerate(anchors)}
        assert 1 <= len(sections) == len(anchors) <= 64 and all(sections.values()), key
        assert not text[:anchors[0].start()].strip(), key
        assert all(child != parent and child in sections and parent in sections
                   for child,parent in meta["exceptions"].items()), key
        assert len(set(meta["audience"])) == len(meta["audience"]), key
        assert len(set(meta["channels"])) == len(meta["channels"]), key
        assert not meta["valid_until"] or meta["valid_from"] < meta["valid_until"], key
        partition = family_groups[meta["family"]]
        doc = {**meta,"key":key,"sections":sections,"text":text,"partition":partition}
        documents.append(doc)
        by_key[key] = doc
        for dimension in ("lineage","translation_group"):
            groups[dimension,meta[dimension]].add(partition)
    assert all(len(splits) == 1 for splits in groups.values())
    assert {p.name for p in folder.glob("*.md")} == {key+".md" for key in by_key}
    return manifest, documents, family_groups


def length_stats(counts):
    return {
        "min": min(counts), "median": median(counts), "max": max(counts), "total": sum(counts),
        "by_band": {"1-120": sum(n <= 120 for n in counts),
                    "121-300": sum(120 < n <= 300 for n in counts),
                    "301-480": sum(300 < n <= 480 for n in counts),
                    "481-720": sum(480 < n <= 720 for n in counts),
                    "721+": sum(n > 720 for n in counts)},
    }


def summarize(documents, tokenizer):
    rows = []
    for doc in documents:
        words = len(doc["text"].split())
        tokens = len(tokenizer.encode("passage: "+doc["text"],add_special_tokens=True).ids) if tokenizer else None
        rows.append({"id":doc["key"],"kind":doc["kind"],"language":doc["language"],
                     "partition":doc["partition"],"words":words,"e5_tokens":tokens})
    report = {"documents":len(rows),"words":length_stats([r["words"] for r in rows]),
              "languages":dict(Counter(r["language"] for r in rows)), "rows":rows}
    if tokenizer:
        report["e5_tokens"] = length_stats([r["e5_tokens"] for r in rows])
        report["long_by_language"] = dict(Counter(r["language"] for r in rows if r["e5_tokens"] > 480))
        report["long_by_partition"] = dict(Counter(r["partition"] for r in rows if r["e5_tokens"] > 480))
        gaps = []
        for doc in documents:
            if doc["kind"] != "returns" or doc["revision"] != "r2":
                continue
            anchors = list(ANCHOR.finditer(doc["text"]))
            bounds = {item[1]: (item.end(), anchors[index+1].start() if index+1 < len(anchors) else len(doc["text"]))
                      for index,item in enumerate(anchors)}
            for child, parent in doc["exceptions"].items():
                left, right = sorted((bounds[parent], bounds[child]))
                intervening = doc["text"][left[1]:right[0]]
                gaps.append({"id":doc["key"],"intervening_e5_tokens":len(tokenizer.encode(
                    intervening,add_special_tokens=False).ids)})
        report["r2_clause_exception_gaps"] = {"rows":gaps,"over_240_tokens":sum(g["intervening_e5_tokens"] > 240 for g in gaps)}
    return report


def similarity(documents, *, policies_only):
    items = documents
    if policies_only:
        items = [d for d in documents if d["kind"] == "returns" and d["revision"] == "r2" and "-retours-" in d["source"]]
    examined = 0
    pairs = []
    for left,right in combinations(items, 2):
        if left["partition"] == right["partition"] or left["language"] != right["language"]:
            continue
        examined += 1
        # No normalization of numbers or metadata fingerprints in this comparison.
        def text(doc):
            return doc["text"].strip()
        match = SequenceMatcher(None,text(left),text(right),autojunk=False)
        if not policies_only and match.quick_ratio() < .85:
            continue
        score = match.ratio()
        if policies_only or score >= .85:
            pairs.append({"left":left["key"],"right":right["key"],"score":score,
                          "language":left["language"],"partitions":[left["partition"],right["partition"]]})
    pairs.sort(key=lambda row: (-row["score"], row["left"], row["right"]))
    return {"compared_pairs":examined,"ge_95":sum(pair["score"] >= .95 for pair in pairs),
            "ge_85":sum(pair["score"] >= .85 for pair in pairs),
            "top_12":pairs[:12],"flags":[pair for pair in pairs if pair["score"] >= .85]}


def relationships(documents):
    translations = revisions = same_register_exact = 0
    for a,b in combinations(documents,2):
        if a["translation_group"] == b["translation_group"] and a["revision"] == b["revision"]:
            translations += 1
            assert a["language"] != b["language"] and a["partition"] == b["partition"]
        if a["source"] == b["source"] and a["revision"] != b["revision"]:
            revisions += 1
            assert a["partition"] == b["partition"]
        if a["language"] == b["language"] and a["partition"] != b["partition"] and a["canonical_sha256"] == b["canonical_sha256"]:
            same_register_exact += 1
    return {"translation_pairs_within_partition":translations,"revision_pairs_within_partition":revisions,
            "exact_documents_cross_partition":same_register_exact}


def shared_passages(documents):
    seen = defaultdict(list)
    for doc in documents:
        for text in doc["sections"].values():
            for block in text.split("\n\n"):
                value = " ".join(block.casefold().split())
                if not block.startswith("|") and len(value.split()) >= 8:
                    seen[doc["language"],value].append(doc)
    return sorted([
        {"language":language,"text":value,"documents":sorted({doc["key"] for doc in docs}),
         "partitions":sorted({doc["partition"] for doc in docs})}
        for (language,value),docs in seen.items() if len({doc["partition"] for doc in docs}) > 1
    ], key=lambda row: (row["language"],row["text"]))


def cross_section_checks(docs):
    checked = {}
    authority = {}
    purpose = defaultdict(list)
    for doc in docs:
        purpose[doc["family"],doc["lineage"],doc["translation_group"],doc["revision"]].append(doc)
        if doc["kind"] in {"faq","notice","catalog"}:
            authority[doc["key"]] = doc["authoritative"]
        if doc["kind"] == "returns" and doc["revision"] == "r2":
            hit = NUMBER.findall(doc["sections"]["regle"])
            assert len(hit) == 1, (doc["key"],hit)
            checked.setdefault(doc["family"],{})[doc["language"]] = int(hit[0])
            assert doc["exceptions"] == {"exception":"regle"}
    assert not any(authority.values())
    assert all(set(days) == set(REGISTERS) and len(set(days.values())) == 1 for days in checked.values())
    blocked = []
    for (_,_,group,revision),members in purpose.items():
        assert len({row["language"] for row in members}) == len(members)
        assert len({(row["authority"],tuple(row["audience"]),tuple(row["channels"]),row["valid_from"],
                    row["valid_until"],row["lifecycle"]) for row in members}) == 1
        amount = sum(row["authoritative"] for row in members)
        if amount != 1:
            assert amount == 0 and all(row["kind"] in {"faq","notice","catalog"} for row in members)
            blocked.append({"group":group,"revision":revision,"kind":members[0]["kind"]})
    return {"r2_days_by_register":checked,"informative_documents_non_authoritative":len(authority),
            "translation_groups_refused_by_current_exactly_one_rule":blocked}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--without-tokenizer",action="store_true")
    args = parser.parse_args()
    tokenizer = None
    pin = None
    if not args.without_tokenizer:
        from tokenizers import Tokenizer, __version__
        sha = digest(TOKENIZER.read_bytes())
        assert sha == json.loads(LOCK.read_bytes())["checkpoint"]["tokenizer_sha256"]
        tokenizer = Tokenizer.from_file(str(TOKENIZER))
        tokenizer.no_truncation()
        tokenizer.no_padding()
        pin = {"implementation":"Tokenizers","version":__version__,"sha256":sha,"prefix":"passage: "}
    variants = {}
    for version, subdir in ((1,"phase-3a22-draft"),(2,"phase-3a22-draft-2")):
        folder = BASE / subdir
        manifest,docs,groups = load(folder)
        variants[version] = {**summarize(docs,tokenizer),"partition_assignment":groups,
                             "manifest_sha256":digest((folder/"manifest.json").read_bytes()),
                             "relationships":relationships(docs),
                             "same_language_cross_partition_r2_policies":similarity(docs,policies_only=True),
                             "same_language_cross_partition_all_documents":similarity(docs,policies_only=False),
                             "faq_authoritative":sum(d["kind"]=="faq" and d["authoritative"] for d in docs),
                             "shared_cross_partition_prose":shared_passages(docs)}
        if version == 2:
            variants[version]["authority_and_alignment"] = cross_section_checks(docs)
    assert variants[1]["partition_assignment"] == variants[2]["partition_assignment"]
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_bytes((json.dumps({"tokenizer":pin,"drafts":variants},ensure_ascii=False,indent=2)+"\n").encode())


if __name__ == "__main__":
    main()
