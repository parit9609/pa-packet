"""Week 5 agent: Claude fills one packet using only the read-only pa-packet MCP tools.

It runs Claude Code (`claude -p`) on your Claude plan. No API key is used: one in the environment is removed.

    .venv/Scripts/python -m pa_packet.agent ServiceRequest/c01-mri
    .venv/Scripts/python -m pa_packet.agent ServiceRequest/c01-mri --model ollama:qwen2.5:7b

A model named ollama:<name> is the Phase 4 experiment: a local model served by Ollama (docker-compose.yml, profile
local-model) gets the same prompt, the same five MCP tools and nothing else, and its answers go through the same
re-check. Claude stays the reference; the app always uses Claude.
"""
import argparse
import asyncio
import hashlib
import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from pa_packet import db, mcp_server
from pa_packet.packet import decide, parse_reply

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODEL = "sonnet"  # uses less of the plan's usage limit than opus; --model opus to compare
OLLAMA = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
LOCAL_TURNS, LOCAL_MINUTES = 30, 20  # Claude needs about 12 turns and under a minute for one packet
LOCAL_OPTIONS = {"temperature": 0, "num_ctx": 32768}  # a whole chart listing must fit; Ollama's default is far less
PROMPT = (
    "Fill the prior-authorization criteria for {request_id} using only the pa-packet tools. "
    "Follow the server instructions. Reply with only a JSON object and no other text, with one entry for "
    "every criterion in the policy, shaped like: "
    '{{"{first}": {{"status": "met", "citations": ["Condition/abc"], "reason": "one sentence"}}}}. '
    "status is met, not_met or insufficient.")
POLICY_PROMPT = (
    "The text on standard input is an insurer's coverage policy or a clinical guideline. Turn its coverage rules for "
    "one service into a prior-authorization checklist. Use only what the text says: add no rule, number, time "
    "limit or exception that is not in it, and leave out what it does not cover. Count day limits back from the "
    "request date and write them as days. Reply with only a JSON object and no other text, shaped like: "
    '{"cpt": "73721", "service": "short name of the service (CPT code)", "note": "what the checklist leaves out", '
    '"approve_if": "first_id is met AND (second_id is met OR third_id is met)", "criteria": [{"id": "first_id", '
    '"question": "one yes/no question", "counts": "optional: what counts", "findings": ["optional list"], '
    '"met": "when the answer is met", "not_met": "when the records show it is not met", "insufficient": "when the '
    'records do not settle it", "source_quote": "one sentence copied word for word from the text"}]}. '
    "IDs use a-z, 0-9 and _. approve_if uses only criterion IDs, 'is met', AND, OR and brackets. Every criterion "
    "needs a source_quote that appears word for word in the text. Leave cpt empty if the text gives no CPT code.")


class AgentError(Exception):
    """Claude Code could not produce a reply (not installed, usage limit, timeout)."""


class ModelGaveUp(AgentError):
    """The local model used up its turns or time without a final reply: its own failure, counted wrong, while
    an AgentError (Ollama not running) stops the run."""


def claude_exe():
    path = os.environ.get("CLAUDE_BIN") or shutil.which("claude")
    if not path:
        raise AgentError("The drafting model is not installed on this server; see the README")
    if path.lower().endswith((".cmd", ".bat")):  # npm shim: run the real exe so cmd.exe never parses the prompt
        exe = Path(path).parent / "node_modules" / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe"
        if not exe.exists():
            raise AgentError(f"{path} is a batch file; set CLAUDE_BIN to the path of claude.exe")
        return str(exe)
    return path


def run_claude(args, model, stdin=None, minutes=15):
    cmd = [claude_exe(), "-p", *args, "--output-format", "json", "--model", model]
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}  # always the Claude plan
    try:
        proc = subprocess.run(cmd, cwd=ROOT, env=env, input=stdin, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=minutes * 60)
    except subprocess.TimeoutExpired as err:
        raise AgentError(f"The draft did not finish within {minutes} minutes") from err
    try:
        out = json.loads(proc.stdout)
    except json.JSONDecodeError:
        message = (proc.stderr or proc.stdout or f"claude exited with code {proc.returncode}").strip()[:500]
        raise AgentError(message) from None
    if out.get("is_error") or proc.returncode:
        raise AgentError(str(out.get("result") or out.get("subtype") or "claude failed")[:500])
    return out


def ask_claude(request_id, model, first_criterion):
    return run_claude([PROMPT.format(request_id=request_id, first=first_criterion),
                       "--mcp-config", str(ROOT / ".mcp.json"), "--strict-mcp-config",
                       "--tools", "",  # no file tools, so Claude cannot open the answer key in eval/
                       "--allowedTools", "mcp__pa-packet"], model)


def _ollama_chat(body, deadline):
    req = urllib.request.Request(f"{OLLAMA}/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=max(deadline - time.time(), 1)) as resp:
            return json.load(resp)  # the reply in "message", with its token counts
    except TimeoutError:
        raise ModelGaveUp(f"no final reply within {LOCAL_MINUTES} minutes") from None
    except urllib.error.HTTPError as err:
        raise AgentError(f"Ollama refused the request: {err.read().decode(errors='replace')[:300]}") from None
    except urllib.error.URLError as err:
        if isinstance(err.reason, TimeoutError):
            raise ModelGaveUp(f"no final reply within {LOCAL_MINUTES} minutes") from None
        raise AgentError(f"cannot reach Ollama at {OLLAMA} ({err.reason}); start it with: "
                         "docker compose --profile local-model up -d ollama") from None


async def _turns(client, request_id, name, first_criterion):
    deadline = time.time() + LOCAL_MINUTES * 60
    tools = [{"type": "function", "function": {"name": t.name, "description": t.description,
                                               "parameters": t.input_schema}}
             for t in (await client.list_tools()).tools]
    messages = [{"role": "system", "content": client.instructions or ""},
                {"role": "user", "content": PROMPT.format(request_id=request_id, first=first_criterion)}]
    usage = {"input_tokens": 0, "output_tokens": 0}
    for turn in range(1, LOCAL_TURNS + 1):
        body = {"model": name, "messages": messages, "tools": tools, "stream": False, "options": LOCAL_OPTIONS,
                "keep_alive": "30m"}
        out = await asyncio.to_thread(_ollama_chat, body, deadline)
        usage["input_tokens"] += out.get("prompt_eval_count") or 0
        usage["output_tokens"] += out.get("eval_count") or 0
        reply = out["message"]
        messages.append(reply)
        if not reply.get("tool_calls"):
            return {"result": reply.get("content") or "", "num_turns": turn, "usage": usage, "total_cost_usd": 0}
        for call in reply["tool_calls"]:
            fn = call.get("function") or {}
            args = fn.get("arguments") if isinstance(fn.get("arguments"), dict) else {}
            res = await client.call_tool(str(fn.get("name")), args)  # a wrong name or argument comes back as an error
            messages.append({"role": "tool", "tool_name": fn.get("name"),
                             "content": "\n".join(getattr(c, "text", "") for c in res.content)})
    raise ModelGaveUp(f"no final reply within {LOCAL_TURNS} turns")


async def _local_loop(request_id, name, first_criterion):
    from mcp import Client
    async with Client(mcp_server.server) as client:  # the MCP server in this process: the replies Claude gets
        try:
            return await _turns(client, request_id, name, first_criterion)
        except AgentError as err:  # raised after the client closes, or its task group wraps it in an ExceptionGroup
            failure = err
    raise failure


def ask_local(request_id, model, first_criterion):
    """ask_claude's job done by a local model through Ollama, with the same five MCP tools and nothing else."""
    return asyncio.run(_local_loop(request_id, model.removeprefix("ollama:"), first_criterion))


def draft_policy(text, model=DEFAULT_MODEL):
    """Claude's reading of pasted policy text as a checklist, not checked or saved: a person corrects it in the
    policy editor and an admin approves it. No tools and no MCP servers: Claude sees only the text."""
    out = run_claude([POLICY_PROMPT, "--strict-mcp-config", "--tools", ""], model, stdin=text, minutes=10)
    try:
        reply = parse_reply(out.get("result") or "")
    except ValueError as err:
        raise AgentError(f"The model's reply was not a JSON object ({err})") from err
    if not isinstance(reply, dict):
        raise AgentError("The model's reply was not a JSON object")
    return reply


def usage_of(out):
    """Tokens and cost of one run, from `claude -p --output-format json` or the local loop. Input counts the prompt
    cache too. cost_usd is what the run would cost at API prices, as Claude Code works it out: the plan is not billed
    per packet. A local model costs nothing."""
    u = out.get("usage") or {}
    return {"input_tokens": sum(u.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens",
                                                        "cache_creation_input_tokens")),
            "output_tokens": u.get("output_tokens") or 0, "cost_usd": out.get("total_cost_usd")}


def fill_packet(request_id, model=DEFAULT_MODEL):
    """Claude's answer to every policy criterion, each re-checked here, and the decision they lead to.
    An answer whose citations fail the check counts as insufficient in the decision."""
    started = time.time()
    policy = mcp_server.get_policy(request_id)
    result = {"request_id": request_id, "model": model, "policy": {"cpt": policy["cpt"], "version": policy["version"]},
              "created": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    try:
        out = (ask_local if model.startswith("ollama:") else ask_claude)(request_id, model, policy["criteria"][0]["id"])
    except ModelGaveUp as err:
        return result | {"error": f"The model gave no answer: {err}", "error_kind": "reply",
                         "seconds": round(time.time() - started)}
    if mcp_server.get_policy(request_id)["version"] != policy["version"]:
        raise AgentError("A new version of the policy was approved while this packet was being drafted. Draft it again.")
    result |= {"turns": out.get("num_turns"), "seconds": round(time.time() - started), "usage": usage_of(out)}
    try:
        reply = parse_reply(out.get("result") or "")
    except ValueError as err:
        return result | {"error": f"The model's reply was not a JSON object ({err})", "error_kind": "reply",
                         "reply": (out.get("result") or "")[:2000]}
    answers = {}
    for criterion in policy["criteria"]:
        cid = criterion["id"]
        a = reply.get(cid) if isinstance(reply, dict) and isinstance(reply.get(cid), dict) else None
        if a is None:
            answers[cid] = {"status": None, "citations": [], "reason": "", "problems": ["no answer"]}
            continue
        cites = [str(c) for c in a.get("citations") or []] if isinstance(a.get("citations"), list) else []
        status = a.get("status")
        answers[cid] = {"status": status, "citations": cites, "reason": str(a.get("reason") or "")[:1000],
                        "problems": mcp_server.check_answer(request_id, cid, str(status), cites)["problems"]}
    result["answers"] = answers
    result["decision"] = decide({c: a["status"] if not a["problems"] else "insufficient"
                                 for c, a in answers.items()}, policy["approve_if"])
    return result


def save(run, packet, text, saved_at=None, draft_id=None, replace=True):
    """Keep one agent result (its JSON text) as run's answer for a packet, in the drafts table. replace=False keeps
    an answer already there. True when the row was written."""
    r = json.loads(text)
    then = ("DO UPDATE SET id = excluded.id, model = excluded.model, decision = excluded.decision, "
            "error_kind = excluded.error_kind, saved_at = excluded.saved_at, result = excluded.result"
            if replace else "DO NOTHING")
    return bool(db.query(
        "INSERT INTO drafts (run, packet, id, model, decision, error_kind, saved_at, result) "
        f"VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (run, packet) {then} RETURNING packet",
        (run, packet, draft_id or hashlib.sha256(text.encode()).hexdigest()[:12], r.get("model"), r.get("decision"),
         r.get("error_kind"), saved_at or db.stamp(), text)))


def saved(run, packet):
    """The result saved as run's answer for a packet, or None."""
    rows = db.query("SELECT result FROM drafts WHERE run = ? AND packet = ?", (run, packet))
    return json.loads(rows[0]["result"]) if rows else None


def run_case(request_id, run, model=DEFAULT_MODEL):
    """fill_packet, saved as run's answer for the packet (save); a failed Claude run is saved as an error."""
    try:
        result = fill_packet(request_id, model)
    except (AgentError, mcp_server.ToolError) as err:
        result = {"request_id": request_id, "model": model, "error": str(err), "error_kind": "claude",
                  "created": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    save(run, request_id.split("/")[1], json.dumps(result))
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("request_id", help="e.g. ServiceRequest/c01-mri")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    args = ap.parse_args()
    print(json.dumps(fill_packet(args.request_id, args.model), indent=1))
