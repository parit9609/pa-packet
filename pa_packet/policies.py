"""Coverage policies, one per service (CPT code). Every change is a new numbered version: a draft until a person
approves it, then fixed. Claude is only served the newest approved version, and each draft packet records the
version it was judged under. The shipped policies in criteria/ become version 1. Standard library only.

Kept in the policy_versions table (db.py), one row a version; a version reads as
    {"version", "status", "authors", "created_at", "approved_by", ..., "policy"}
"""
import json
import re
import threading
from datetime import datetime, timezone
from pathlib import Path

from pa_packet import db
from pa_packet.packet import RuleError, parse_rule, rule_ids

ROOT = Path(__file__).resolve().parent.parent
SHIPPED = ROOT / "criteria"
CPT = re.compile(r"[0-9]{4}[0-9A-Z]")
CRITERION_ID = re.compile(r"[a-z][a-z0-9_]{1,39}")
LISTS = ("red_flags", "findings")  # red_flags: the lumbar policy's name, kept so the tested policy text is unchanged
LOCK = threading.Lock()
OPTIONAL = ("edited_at", "approved_by", "approved_at", "discarded_by", "discarded_at")


class PolicyError(ValueError):
    """A policy is incomplete or wrong; the message says what, in plain words."""


class PolicyConflict(PolicyError):
    """Someone else changed the policy first."""


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _text(obj, key, label, limit, required=True):
    value = obj.get(key) if isinstance(obj, dict) else None
    value = "" if value is None else str(value).strip()
    if required and not value:
        raise PolicyError(f"{label} is required.")
    if len(value) > limit:
        raise PolicyError(f"{label} is too long (at most {limit} characters).")
    if any(ord(ch) < 32 and ch not in "\n\t" for ch in value):
        raise PolicyError(f"{label} has characters that are not allowed.")
    return value


def validate(p):
    """A clean copy of policy p with only the known fields, or PolicyError."""
    if not isinstance(p, dict):
        raise PolicyError("Send a policy.")
    cpt = _text(p, "cpt", "CPT code", 5).upper()
    if not CPT.fullmatch(cpt):
        raise PolicyError("Procedure code: 5 characters, like 72148.")
    out = {"cpt": cpt, "service": _text(p, "service", "Service name", 160)}
    if note := _text(p, "note", "Note", 3000, required=False):
        out["note"] = note
    sources = p.get("sources")
    if not isinstance(sources, list) or not sources:
        raise PolicyError("Add at least one source: the insurer policy or guideline these rules come from.")
    if len(sources) > 10:
        raise PolicyError("At most 10 sources.")
    out["sources"] = []
    for s in sources:
        url = _text(s, "url", "Source link", 500)
        if not re.fullmatch(r"https?://[^\s]+", url):
            raise PolicyError(f"Source link must start with http:// or https://: {url[:60]}")
        out["sources"].append({"name": _text(s, "name", "Source name", 300), "url": url})
    rule = _text(p, "approve_if", "Approval rule", 1000)
    criteria = p.get("criteria")
    if not isinstance(criteria, list) or not 1 <= len(criteria) <= 12:
        raise PolicyError("A policy needs 1 to 12 questions.")
    out["approve_if"], out["criteria"] = rule, []
    for c in criteria:
        cid = _text(c, "id", "Criterion ID", 40)
        if not CRITERION_ID.fullmatch(cid) or cid.upper() in ("AND", "OR", "NOT"):
            raise PolicyError(f"Short name {cid!r}: 2 to 40 lowercase letters, digits and _, starting with a letter.")
        if any(x["id"] == cid for x in out["criteria"]):
            raise PolicyError(f"Two questions have the short name {cid}.")
        item = {"id": cid, "question": _text(c, "question", f"{cid}: question", 500)}
        if counts := _text(c, "counts", f"{cid}: what counts", 2000, required=False):
            item["counts"] = counts
        for key in LISTS:  # one list per criterion, under either name
            items = c.get(key) or []
            if not isinstance(items, list) or len(items) > 20:
                raise PolicyError(f"{cid}: the list takes at most 20 items.")
            if items := [i for i in (_text({"i": i}, "i", f"{cid}: list item", 300, required=False) for i in items) if i]:
                if any(k in item for k in LISTS):
                    raise PolicyError(f"{cid}: one list per question.")
                item[key] = items
        for key, label in (("met", "met"), ("not_met", "not met"), ("insufficient", "insufficient")):
            item[key] = _text(c, key, f"{cid}: when the answer is {label}", 2000)
        if quote := _text(c, "source_quote", f"{cid}: source quote", 1500, required=False):
            item["source_quote"] = quote
        out["criteria"].append(item)
    try:
        used = rule_ids(parse_rule(rule))
    except RuleError as err:
        raise PolicyError(f"Approval rule: {err}.") from None
    if unknown := used - {c["id"] for c in out["criteria"]}:
        raise PolicyError(f"The approval rule names questions that do not exist: {', '.join(sorted(unknown))}.")
    return out


def _version(row):
    v = {"version": row["version"], "status": row["status"], "authors": json.loads(row["authors"]),
         "created_at": row["created_at"]}
    return v | {k: row[k] for k in OPTIONAL if row[k] is not None} | {"policy": json.loads(row["policy"])}


def _insert(cpt, v):
    """Save version v of a service's policy; False when someone already saved that version number."""
    return bool(db.query(
        "INSERT INTO policy_versions (cpt, version, status, authors, created_at, edited_at, approved_by, approved_at, "
        "discarded_by, discarded_at, policy) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT (cpt, version) DO NOTHING RETURNING version",
        (cpt, v["version"], v["status"], json.dumps(v["authors"]), v["created_at"], *(v.get(k) for k in OPTIONAL),
         json.dumps(v["policy"]))))


_SEEDED: set[str] = set()  # the databases the shipped files were copied into by this process
_SEED_LOCK = threading.Lock()  # not LOCK: save_draft holds that while it reads versions


def _seed():
    # shortcut: a shipped file is read once; a later change to it must be entered in the app as a new version
    key = db.DATABASE_URL or str(db.DB)
    if key in _SEEDED:
        return
    with _SEED_LOCK:  # others wait until the rows are in, so no one finds a service with no policy
        if key in _SEEDED:
            return
        for f in sorted(SHIPPED.glob("*.json")):  # version 1 of a service that has none; versions are never deleted
            policy = validate(json.loads(f.read_text(encoding="utf-8")))
            _insert(policy["cpt"], {"version": 1, "status": "approved", "authors": [f"criteria/{f.name}"],
                                    "created_at": _now(), "approved_by": f"shipped file criteria/{f.name}",
                                    "approved_at": _now(), "policy": policy})
        _SEEDED.add(key)


def versions(cpt):
    """Every version of one service's policy, oldest first."""
    _seed()
    if not CPT.fullmatch(cpt or ""):
        return []
    return [_version(r) for r in db.query("SELECT * FROM policy_versions WHERE cpt = ? ORDER BY version", (cpt,))]


def services():
    """{cpt: versions} for every service that has a policy, approved or not."""
    _seed()
    found: dict[str, list] = {}
    for r in db.query("SELECT * FROM policy_versions ORDER BY cpt, version"):
        found.setdefault(r["cpt"], []).append(_version(r))
    return found


def get(cpt, version):
    return next((v for v in versions(cpt) if v["version"] == version), None)


def active(cpt):
    """The policy in force for a service, with its version number, or None when no version is approved."""
    v = next((v for v in reversed(versions(cpt)) if v["status"] == "approved"), None)
    return v["policy"] | {"version": v["version"]} if v else None


def save_draft(policy, username, base_version):
    """Save a draft and return it. base_version is the version the person started from (None for a new service):
    an open draft is overwritten only by someone who started from it, otherwise a new draft follows the newest."""
    policy = validate(policy)
    with LOCK:
        vs = versions(policy["cpt"])
        draft = next((v for v in vs if v["status"] == "draft"), None)
        if draft:
            if base_version != draft["version"]:
                raise PolicyConflict(f"Version {draft['version']} of this policy is already a draft. Edit that one.")
            draft |= {"policy": policy, "authors": sorted(set(draft["authors"]) | {username}), "edited_at": _now()}
            if not db.query("UPDATE policy_versions SET policy = ?, authors = ?, edited_at = ? WHERE cpt = ? AND "
                            "version = ? AND status = 'draft' RETURNING version",
                            (json.dumps(policy), json.dumps(draft["authors"]), draft["edited_at"], policy["cpt"],
                             draft["version"])):
                raise PolicyConflict("Someone approved or discarded this draft first. Reload the page.")
            return draft
        if base_version != (vs[-1]["version"] if vs else None):
            raise PolicyConflict("A policy for this CPT code already exists or changed. Reload and edit the newest version."
                                 if vs else "There is no policy for this CPT code yet. Reload the page.")
        draft = {"version": len(vs) + 1, "status": "draft", "authors": [username], "created_at": _now(), "policy": policy}
        if not _insert(policy["cpt"], draft):
            raise PolicyConflict("Someone else saved a new version first. Reload and edit the newest version.")
        return draft


def _close(cpt, version, **change):
    with LOCK:
        v = get(cpt, version)
        if v is None:
            raise PolicyError("No such policy version.")
        if v["status"] != "draft":
            raise PolicyConflict(f"Version {version} is {v['status']}, not a draft.")
        if change.get("approved_by") in v["authors"]:  # checked under the lock, so no edit can slip in between
            raise PolicyError("You wrote or edited this draft, so another admin must approve it.")
        sets = ", ".join(f"{k} = ?" for k in change)  # the keys are fixed below, never from a request
        if not db.query(f"UPDATE policy_versions SET {sets} WHERE cpt = ? AND version = ? AND status = 'draft' "
                        "AND authors = ? RETURNING version",  # nor from another process: no new author since the check
                        (*change.values(), cpt, version, json.dumps(v["authors"]))):
            raise PolicyConflict("Someone changed this draft first. Reload the page.")
        return v | change


def approve(cpt, version, username):
    """The draft becomes the version Claude is served. Refused when the approver wrote or edited the draft."""
    return _close(cpt, version, status="approved", approved_by=username, approved_at=_now())


def discard(cpt, version, username):
    return _close(cpt, version, status="discarded", discarded_by=username, discarded_at=_now())
