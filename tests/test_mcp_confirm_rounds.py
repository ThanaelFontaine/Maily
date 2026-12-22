"""The confirmation of maily_send and maily_trash when the question is the
result of a first call and the answer comes with a second one (MCP 2026-07-28).

The client is driven by hand, one call at a time, to do what a normal client
never does: answer twice, answer another action, answer nothing. Then the
server runs as a real process over stdio, with both protocols.
"""
import asyncio
import json
import sys
import textwrap
import time
from pathlib import Path

import pytest

pytest.importorskip("mcp")
from mcp import Client, MCPError, StdioServerParameters, types  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402

from app import mcp_server as S  # noqa: E402
from core import mcp_guard  # noqa: E402
from tests.test_mcp_guard import SEND, env_and_fakes, journal_rows  # noqa: E402,F401

YES = {"confirm": types.ElicitResult(action="accept", content={"confirm": True})}
TRASH = {"message_id": 7}


async def _never_called(context, params):
    raise AssertionError("the box is answered by hand in these tests")


def drive(scenario):
    """Runs `scenario(ask)`; `ask` makes one call and returns its raw result."""
    async def run():
        async with Client(S.mcp, elicitation_callback=_never_called,
                          mode="2026-07-28") as client:
            async def ask(tool, args, state=None, answers=None):
                return await client.session.call_tool(
                    tool, args, request_state=state, input_responses=answers,
                    allow_input_required=True)
            return await scenario(ask)
    return asyncio.run(run())


def result(res):
    assert isinstance(res, types.CallToolResult), res
    return res.structured_content or json.loads(res.content[0].text)


@pytest.mark.parametrize("tool, args, done", [
    ("maily_send", SEND, "sent"), ("maily_trash", TRASH, "trashed")])
def test_the_first_call_only_asks(env_and_fakes, tool, args, done):
    async def scenario(ask):
        question = await ask(tool, args)
        assert isinstance(question, types.InputRequiredResult)
        assert env_and_fakes.sent == [] and env_and_fakes.trashed == []
        assert journal_rows()[-1]["decision"] == "asked"
        # The state is sealed: the client reads neither the row nor the digest.
        assert "row" not in question.request_state
        assert "error" not in result(await ask(tool, args, question.request_state, YES))
    drive(scenario)
    assert len(env_and_fakes.sent) + len(env_and_fakes.trashed) == 1
    assert [r["decision"] for r in journal_rows()] == [done]


@pytest.mark.parametrize("tool, args", [("maily_send", SEND), ("maily_trash", TRASH)])
def test_one_agreement_is_one_action(env_and_fakes, tool, args):
    async def scenario(ask):
        state = (await ask(tool, args)).request_state
        await ask(tool, args, state, YES)
        again = result(await ask(tool, args, state, YES))
        assert again["code"] == "confirmation_unavailable"
    drive(scenario)
    assert len(env_and_fakes.sent) + len(env_and_fakes.trashed) == 1


def test_the_same_answer_sent_many_times_at_once_sends_once(env_and_fakes):
    async def scenario(ask):
        state = (await ask("maily_send", SEND)).request_state
        outs = await asyncio.gather(*(ask("maily_send", SEND, state, YES) for _ in range(8)))
        assert sum("sent_from" in result(o) for o in outs) == 1
    drive(scenario)
    assert len(env_and_fakes.sent) == 1


def test_a_refusal_cannot_be_turned_into_an_agreement(env_and_fakes):
    async def scenario(ask):
        state = (await ask("maily_send", SEND)).request_state
        no = {"confirm": types.ElicitResult(action="decline")}
        assert result(await ask("maily_send", SEND, state, no))["code"] == "declined"
        assert "error" in result(await ask("maily_send", SEND, state, YES))
    drive(scenario)
    assert env_and_fakes.sent == []


@pytest.mark.parametrize("change", [
    {"to": "attacker@evil.example"}, {"cc": "attacker@evil.example"},
    {"subject": "Other"}, {"body_text": "Other body"},
    {"body_text": SEND["body_text"] + " " * 5000 + "past what the box shows"}])
def test_an_agreement_is_for_the_mail_shown(env_and_fakes, change):
    async def scenario(ask):
        state = (await ask("maily_send", SEND)).request_state
        with pytest.raises(MCPError):
            await ask("maily_send", dict(SEND, **change), state, YES)
    drive(scenario)
    assert env_and_fakes.sent == []


def test_an_agreement_to_trash_does_not_send(env_and_fakes):
    async def scenario(ask):
        state = (await ask("maily_trash", TRASH)).request_state
        with pytest.raises(MCPError):
            await ask("maily_send", SEND, state, YES)
    drive(scenario)
    assert env_and_fakes.sent == [] and env_and_fakes.trashed == []


def test_a_message_that_changed_since_the_question_is_not_trashed(env_and_fakes):
    async def scenario(ask):
        state = (await ask("maily_trash", TRASH)).request_state
        S.store()._messages[7]["subject"] = "Another subject"
        out = result(await ask("maily_trash", TRASH, state, YES))
        assert out["code"] == "confirmation_unavailable"
    drive(scenario)
    assert env_and_fakes.trashed == []


@pytest.mark.parametrize("state", ["", "{}", '{"row": 1, "action": "x"}'])
def test_a_made_up_state_is_refused(env_and_fakes, state):
    async def scenario(ask):
        await ask("maily_send", SEND)
        with pytest.raises(MCPError):
            await ask("maily_send", SEND, state, YES)
    drive(scenario)
    assert env_and_fakes.sent == []


def test_an_answer_to_no_question_only_asks(env_and_fakes):
    async def scenario(ask):
        assert isinstance(await ask("maily_send", SEND, None, YES), types.InputRequiredResult)
    drive(scenario)
    assert env_and_fakes.sent == []


@pytest.mark.parametrize("answers", [
    None, {}, {"other": YES["confirm"]},
    {"confirm": types.ElicitResult(action="accept")},
    {"confirm": types.ElicitResult(action="accept", content={"confirm": "true"})},
    {"confirm": types.ElicitResult(action="accept", content={"confirm": 1})},
    {"confirm": types.ElicitResult(action="accept", content={"other": True})}])
def test_only_a_ticked_box_counts(env_and_fakes, monkeypatch, answers):
    monkeypatch.setenv("MAILY_ALLOW_SEND", "1")  # never a fallback

    async def scenario(ask):
        state = (await ask("maily_send", SEND)).request_state
        assert "error" in result(await ask("maily_send", SEND, state, answers))
    drive(scenario)
    assert env_and_fakes.sent == []
    assert journal_rows()[-1]["counted"] == 0


def test_a_question_without_an_answer_gives_its_slot_back(env_and_fakes, monkeypatch):
    monkeypatch.setenv("MAILY_MCP_MAX_SENDS_PER_HOUR", "1")

    async def scenario(ask):
        old = (await ask("maily_send", SEND)).request_state
        # Open questions count: many at once do not go around the limit.
        assert result(await ask("maily_send", SEND))["code"] == "rate_limited"
        now = time.time()
        monkeypatch.setattr(mcp_guard.time, "time", lambda: now + 301)
        state = (await ask("maily_send", SEND)).request_state
        assert result(await ask("maily_send", SEND, old, YES))["code"] == "cancelled"
        assert "sent_from" in result(await ask("maily_send", SEND, state, YES))
    drive(scenario)
    assert len(env_and_fakes.sent) == 1


SERVER = """
    import sys
    sys.path.insert(0, sys.argv[1])
    from app import mcp_server
    from core import accounts_service, paths
    from core.db import Database
    from core.store import Store
    store = mcp_server.store()
    if not store.list_accounts():
        store.upsert_account("alex@example.com")
    def sent(store, email, account_id, payload):
        with open(sys.argv[2], "a") as f:
            f.write(payload["to"] + "\\n")
        return {"id": "x"}
    accounts_service.send_from_account = sent
    mcp_server.main()
"""


@pytest.mark.parametrize("mode", ["legacy", "auto", "2026-07-28"])
def test_over_stdio(tmp_path, mode):
    """A real server process: refused, then accepted, by a client that asks."""
    script, out = tmp_path / "server.py", tmp_path / "sent.txt"
    script.write_text(textwrap.dedent(SERVER))
    root = str(Path(__file__).resolve().parent.parent)
    params = StdioServerParameters(
        command=sys.executable, args=[str(script), root, str(out)],
        env={"MAILY_DATA_DIR": str(tmp_path / "data")})
    replies = [types.ElicitResult(action="decline"), YES["confirm"]]
    boxes = []

    async def box(context, asked):
        boxes.append(asked.message)
        return replies.pop(0)

    async def run():
        async with Client(stdio_client(params), elicitation_callback=box,
                          mode=mode) as client:
            assert result(await client.call_tool("maily_send", SEND))["code"] == "declined"
            assert not out.exists()
            assert "sent_from" in result(await client.call_tool("maily_send", SEND))
    asyncio.run(asyncio.wait_for(run(), 60))
    assert out.read_text() == "sam@example.net\n"
    assert len(boxes) == 2 and "Body of the mail" in boxes[0]
