"""Offline Phase 0 contract experiment. Only bundled synthetic fixtures are read."""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from uuid import UUID

FIXTURES = Path(__file__).resolve().parent / "fixtures"
DOMAINS = {f"D{i:02}" for i in range(1, 13)}
TYPES = {"idea", "question", "concept", "source", "research"}
STATEMENTS = {"unspecified", "question", "opinion", "hypothesis", "factual_claim"}
RELATIONS = {"related", "example_of", "contrasts_with", "extends"}
UTC_SECOND = "%Y-%m-%dT%H:%M:%SZ"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


def unique_strings(values):
    return (isinstance(values, list) and
            all(isinstance(value, str) and value.strip() for value in values) and
            len(values) == len(set(values)))


def check_uuid(value):
    require(isinstance(value, str), "ID type")
    parsed = UUID(value)
    require(parsed.version == 4 and str(parsed) == value, "invalid UUIDv4")


def check_note(meta):
    enums = {
        "type": TYPES,
        "source_kind": {"personal", "external", "mixed", "synthetic"},
        "verification": {"unverified", "supported", "disputed"},
        "understanding": {"not_assessed", "can_explain", "can_apply"},
        "ai_status": {"pending", "review", "approved", "deferred", "conflict"},
        "privacy": {"private", "public", "synthetic"},
    }
    required = set(enums) | {"schema_version", "id", "created", "domains", "topics"}
    optional = {"aliases", "source_ref", "statement_kind", "review_ref", "related"}
    require(required <= set(meta) <= required | optional, "note fields")
    kind = meta.get("statement_kind", "unspecified")
    require(isinstance(kind, str) and kind in STATEMENTS, "statement kind")
    require(type(meta["schema_version"]) is int and meta["schema_version"] == 1, "schema version")
    check_uuid(meta["id"])
    stamp = datetime.strptime(meta["created"], UTC_SECOND)
    require(stamp.strftime(UTC_SECOND) == meta["created"], "noncanonical timestamp")
    for field, options in enums.items():
        require(isinstance(meta[field], str) and meta[field] in options, field)
    for field in ("domains", "topics", "aliases", "related"):
        require(unique_strings(meta.get(field, [])), field)
    require(set(meta["domains"]) <= DOMAINS, "unknown domain")
    # The fixture dictionary contains no approved topics. New suggestions stay in review.
    require(meta["topics"] == [], "unregistered topic")
    if "source_ref" in meta:
        require(isinstance(meta["source_ref"], str) and meta["source_ref"].strip(), "source ref")
    if "review_ref" in meta:
        check_uuid(meta["review_ref"])
    for link in meta.get("related", []):
        require(link.startswith("[[") and link.endswith("]]"), "invalid related link")


@dataclass(frozen=True)
class Candidate:
    id: str
    title: str
    aliases: tuple
    domains: tuple
    revision: str


def read_fixture(path):
    # Only this authored YAML subset is parsed. Never point this at a user Vault.
    payload = path.read_bytes()
    lines = payload.decode("utf-8").splitlines()
    require(lines[0] == "---", "missing frontmatter")
    end = lines.index("---", 1)
    meta = {}
    for line in lines[1:end]:
        key, sep, value = line.partition(": ")
        require(sep and key not in meta, "duplicate or malformed key")
        meta[key] = json.loads(value) if value.startswith(("[", '"')) or value.isdigit() else value
    check_note(meta)
    require(lines[end + 1].startswith("# "), "missing title")
    return Candidate(meta["id"], lines[end + 1][2:], tuple(meta["aliases"]),
                     tuple(meta["domains"]), digest(payload))


def build_index(candidates):
    index = {}
    for item in candidates:
        require(item.id not in index, "duplicate candidate ID")
        index[item.id] = item
    return index


def retrieve(raw, index):
    scores = {}
    for item in index.values():
        matched = [term for term in (item.title, *item.aliases) if term in raw]
        if matched:
            scores[item.id] = sum(len(term) for term in matched)
    return sorted(scores, key=lambda note_id: (-scores[note_id], note_id))[:5]


def synthetic_response(raw, index, hits):
    return {
        "suggested_title": raw[:40], "type": "question" if "？" in raw else "idea",
        "domain_ids": sorted({domain for note_id in hits for domain in index[note_id].domains}),
        "topic_suggestions": [], "verification": "unverified", "statement_kind": "unspecified",
        "links": [{"target_id": note_id, "relation": "related",
                   "reason": "记录出现候选标题或别名，需要人工检查含义。"} for note_id in hits],
    }


def validate_response(response, candidates, index, source_id):
    fields = {"suggested_title", "type", "domain_ids", "topic_suggestions", "verification", "links", "statement_kind"}
    require(isinstance(response, dict) and set(response) == fields, "response fields")
    title = response["suggested_title"]
    require(isinstance(title, str) and title.strip() and len(title) <= 80, "title")
    require(isinstance(response["type"], str) and response["type"] in TYPES, "type")
    require(response["verification"] == "unverified", "verification")
    kind = response["statement_kind"]
    require(isinstance(kind, str) and kind in STATEMENTS, "statement kind")
    domains = response["domain_ids"]
    require(unique_strings(domains) and set(domains) <= DOMAINS, "domain IDs")
    topics = response["topic_suggestions"]
    require(unique_strings(topics) and len(topics) <= 3 and all(len(t) <= 40 for t in topics), "topic suggestions")
    links = response["links"]
    require(isinstance(links, list) and len(links) <= 5, "link count")
    seen = set()
    for link in links:
        require(isinstance(link, dict) and set(link) == {"target_id", "reason", "relation"}, "link fields")
        target = link["target_id"]
        require(isinstance(target, str) and target in candidates and target in index and target != source_id,
                "ineligible target")
        require(target not in seen and isinstance(link["relation"], str) and link["relation"] in RELATIONS,
                "duplicate or invalid relation")
        reason = link["reason"]
        require(isinstance(reason, str) and reason.strip() and len(reason) <= 160, "missing or oversized reason")
        seen.add(target)


def approval_decision(snapshot, current, origin, response, index, decisions):
    # Simulated human click. No file writer, cloud call, enqueue daemon or user data.
    require(snapshot == current, "capture revision changed")
    require(digest(current["raw"].encode("utf-8")) == origin["input_hash"], "input hash changed")
    require(digest(json.dumps(current, sort_keys=True).encode("utf-8")) == origin["source_revision"],
            "source revision mismatch")
    validate_response(response, origin["candidates"], index, current["id"])
    require(set(origin["candidates"]) <= set(index), "candidate snapshot contains a missing target")
    for target, revision in origin["candidates"].items():
        require(index[target].revision == revision, "candidate revision changed")
    for link in response["links"]:
        target = link["target_id"]
        require(index[target].revision == origin["candidates"][target], "candidate revision changed")
    key = (current["id"], origin["input_hash"], origin["source_revision"])
    signature = json.dumps(response, ensure_ascii=False, sort_keys=True)
    require(key not in decisions or decisions[key] == signature, "conflicting approval")
    decisions[key] = signature


def expect_rejection(operation):
    try:
        operation()
    except ValueError:
        return
    raise AssertionError("expected rejection")


def run():
    candidates = [read_fixture(path) for path in sorted((FIXTURES / "candidate_notes").glob("*.md"))]
    index = build_index(candidates)
    cases = [json.loads(line) for line in (FIXTURES / "capture_cases.jsonl").read_text(encoding="utf-8").splitlines()]
    require(len(cases) >= 20 and len(index) >= 20, "insufficient fixtures")
    require(len({case["id"] for case in cases}) == len(cases), "duplicate capture ID")
    decisions = {}
    domain_pass, link_pass, domain_misses, link_misses = 0, 0, [], []
    rejected = 0
    for seq, case in enumerate(cases, 1):
        check_uuid(case["id"])
        raw = case["raw"]
        snapshot = {"id": case["id"], "raw": raw, "privacy": "synthetic"}
        current = copy.deepcopy(snapshot)
        raw_bytes = raw.encode("utf-8")
        hits = retrieve(raw, index)
        origin = {
            "input_hash": digest(raw_bytes),
            "source_revision": digest(json.dumps(snapshot, sort_keys=True).encode("utf-8")),
            "candidates": {target: index[target].revision for target in hits},
        }
        response = synthetic_response(raw, index, hits)
        require(all(set(ds) <= DOMAINS for ds in case["acceptable_domains"]), "bad reference domain")
        require(set(case["expected_targets"]) <= index.keys(), "missing reference target")
        if response["domain_ids"] in [sorted(ds) for ds in case["acceptable_domains"]]:
            domain_pass += 1
        else:
            domain_misses.append(seq)
        if set(hits) == set(case["expected_targets"]):
            link_pass += 1
        else:
            link_misses.append(seq)
        approval_decision(snapshot, current, origin, response, index, decisions)
        before = dict(decisions)
        approval_decision(snapshot, current, origin, response, index, decisions)
        require(decisions == before and current["raw"].encode("utf-8") == raw_bytes, "repeat or raw mutation")
        for bad in (
            dict(response, domain_ids=["D99"]),
            dict(response, verification="supported"),
            dict(response, raw="replace original"),
            dict(response, links=[{"target_id": case["id"], "relation": "related", "reason": "self"}]),
            dict(response, links=[{"target_id": "invented", "relation": "related", "reason": "unknown"}]),
            dict(response, links=[{"target_id": next(t for t in index if t not in hits),
                                   "relation": "related", "reason": "not shortlisted"}]),
        ):
            # An empty ledger isolates schema/eligibility rejection from conflicts with a prior approval.
            expect_rejection(lambda: approval_decision(snapshot, current, origin, bad, index, {}))
            rejected += 1
        expect_rejection(lambda: approval_decision(snapshot, dict(current, raw=raw + "改"), origin, response, index, decisions))
        expect_rejection(lambda: approval_decision(snapshot, dict(current, privacy="private"), origin, response, index, decisions))
        expect_rejection(lambda: approval_decision(snapshot, current, origin, dict(response, suggested_title="第二份不同的审批"), index, decisions))
        rejected += 3
        if hits:
            missing = dict(index)
            del missing[hits[0]]
            expect_rejection(lambda: approval_decision(snapshot, current, origin, response, missing, decisions))
            changed = dict(origin, candidates=dict(origin["candidates"], **{hits[0]: "obsolete"}))
            expect_rejection(lambda: approval_decision(snapshot, current, changed, response, index, decisions))
            rejected += 2
        require(decisions == before, "failed approval modified state")
    require(len(decisions) == len(cases), "distinct captures coalesced")
    rebuilt = build_index(read_fixture(p) for p in reversed(sorted((FIXTURES / "candidate_notes").glob("*.md"))))
    require(rebuilt == index, "index rebuild changed data")
    require(all(retrieve(c["raw"], rebuilt) == retrieve(c["raw"], index) for c in cases), "unstable ranking")
    expect_rejection(lambda: build_index([*candidates, candidates[0]]))
    print(json.dumps({"status": "passed" if not domain_misses and not link_misses else "partial",
                      "cases": len(cases), "candidate_markdown_files": len(index),
                      "domain_set_matches": domain_pass, "domain_miss_rows": domain_misses,
                      "link_set_matches": link_pass, "link_miss_rows": link_misses,
                      "approval_rejections": rejected, "distinct_replayed_decisions": len(decisions),
                      "duplicate_id_rejected": True, "index_rebuild_equal": True}, indent=2))


if __name__ == "__main__":
    run()
