"""Smarter managed agents (0.1.169): an expert's method (plan, research several sources, cross-check, cite), exact
numbers (calculate), thinking hard where it counts (effort "auto": high to plan and to check), a review of a
substantial answer against the task before it's given, and a project's context -- plus Gink Genie's calculate."""
import json, math, os, sys
sys.path.insert(0, os.path.dirname(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import pytest
from test_genie import SCRIPT, SEEN, call
from ginkassistant.services import safe_math as sm


# ---------------------------------------------------------------- exact numbers
def test_calculate_works_out_numbers_exactly():
    assert sm.tool_result("1250 * 1.075 ** 3") == f"1250 * 1.075 ** 3 = {1250 * 1.075 ** 3:.15g}"
    assert sm.tool_result("price = 4500; tax = price * 0.16; price + tax") == "price = 4500\ntax = 720\nprice + tax = 5220"
    assert sm.tool_result("15% of 80") == "(15/100)*80 = 12"
    assert sm.tool_result("80 * 15%").endswith("= 12") and sm.tool_result("10 % 3") == "10 % 3 = 1"
    assert sm.tool_result("2 ** 100") == f"2 ** 100 = {2 ** 100}"
    assert sm.tool_result("sqrt(2) / 2") == f"sqrt(2) / 2 = {math.sqrt(2) / 2:.15g}"
    assert sm.tool_result("mean([2, 4, 4, 4, 5, 5, 7, 9])").endswith("= 5")
    assert sm.tool_result("median(3, 1, 2)").endswith("= 2") and sm.tool_result("comb(52, 5)").endswith("= 2598960")
    assert sm.tool_result("3 × 4 ÷ 2").endswith("= 6") and sm.tool_result("2^10").endswith("= 1024")
    assert "e+" in sm.tool_result("factorial(100)") and "digits" in sm.tool_result("factorial(100)")


def test_calculate_refuses_anything_but_arithmetic():
    for bad, why in (("__import__('os').system('ls')", "functions here"), ("(1).__class__", "only arithmetic"),
                     ("open('x')", "functions here"), ("'a' * 9", "only numbers"), ("lambda: 1", "only arithmetic"),
                     ("x", "unknown name"), ("10 / 0", "division by zero"), ("9 ** 9 ** 9", "too big"),
                     ("factorial(5000)", "0 to 1000"), ("[i for i in range(9)]", "only arithmetic"), ("(-8) ** 0.5", "no real")):
        out = sm.tool_result(bad)
        assert out.startswith("Error:") and why in out, (bad, out)
    assert sm.tool_result("1 +" * 300).startswith("Error:")
    assert sm.tool_result("x" * (sm.MAX_CHARS + 1)).startswith("Error: that's too long")
    assert sm.tool_result("sqrt = 4").startswith("Error: sqrt is a built-in name")


# ---------------------------------------------------------------- the agent
@pytest.fixture
def api(genie_srv, monkeypatch):
    monkeypatch.delenv("GINK_CODE_SANDBOX", raising=False)
    b, c, h = genie_srv
    b._upsert_user("ib@example.com", "Ibrahim", None, "password")
    key = b._create_api_key("ib@example.com", "test")["key"]
    return b, c, {"Authorization": f"Bearer {key}"}


def test_the_agent_works_like_an_expert():
    from ginkassistant.services import backend_server as b
    s = b.AGENT_SYSTEM
    for want in ("update_plan FIRST", "two independent places", "Never invent facts", "calculate (never in your head)",
                 "leads with the result", "sources (links)"):
        assert want in s, want
    assert "APPROVED" in b.AGENT_REVIEW and "Re-read the task" in b.AGENT_REVIEW
    assert b._review_approved("APPROVED", "a long answer " * 10) and b._review_approved("", "x")
    assert b._review_approved("Looks good.", "The total is 5,220 after tax, from the price list. " * 3)
    assert not b._review_approved("The total is 5,220 -- I fixed the tax rate, which was 16% not 18%. " * 2, "The total is 5,310.")


def test_numbers_are_worked_out_and_a_substantial_answer_is_checked_first(api):
    b, c, k = api
    SEEN.clear()
    SCRIPT[:] = [{"content": "", "tool_calls": [call("calculate", expression="1250 * 1.075 ** 3"),
                                                call("calculate", expression="4500 * 0.16"),
                                                call("write_file", path="totals.md", content="# Totals\n1552.87\n720")]},
                 {"content": "Savings after three years: 1,552.87. Tax on 4,500: 720. Both are in totals.md."},
                 {"content": "APPROVED"}]
    it = c.post("/v1/interactions", headers=k, json={"input": "Work out my savings and the tax, and write totals.md"}).json()
    assert it["status"] == "completed", it
    assert it["output_text"] == "Savings after three years: 1,552.87. Tax on 4,500: 720. Both are in totals.md."
    assert [s["tool"] for s in it["steps"]] == ["calculate", "calculate", "write_file", "review"]
    assert it["steps"][-1]["result"] == "Checked the answer against the task"
    tools_said = [m["content"] for m in SEEN[1]["messages"] if m["role"] == "tool"]
    assert f"1250 * 1.075 ** 3 = {1250 * 1.075 ** 3:.15g}" in tools_said and "4500 * 0.16 = 720" in tools_said
    assert "calculate" in [t["function"]["name"] for t in SEEN[0]["tools"]]
    # thinking where it counts: high for the plan and the check, medium in between
    assert [x["reasoning_effort"] for x in SEEN] == ["high", "medium", "high"]
    assert SEEN[0]["max_tokens"] == 12000 and "max_tokens" not in SEEN[1]
    assert SEEN[2]["messages"][-1] == {"role": "user", "content": b.AGENT_REVIEW}
    # the conversation it keeps has the answer once, without the check
    got = c.get(f"/v1/interactions/{it['id']}", headers=k).json()
    assert got["output_text"] == it["output_text"]
    row = b._agent_get("ib@example.com", it["id"])                       # (id, email, key_id, env_id, status, input,
    kept = json.loads(row[8])                                               #  output_text, steps, messages, ...)
    assert not any(m.get("content") == b.AGENT_REVIEW for m in kept)
    assert [m["content"] for m in kept if m["role"] == "assistant" and m.get("content")][-1] == it["output_text"]


def test_the_review_improves_a_wrong_answer(api):
    b, c, k = api
    SEEN.clear()
    better = ("The tax is 720 (16% of 4,500, not 18% as I first wrote), so the total is 5,220. "
              "I corrected totals.md as well, and the savings figure of 1,552.87 stands.")
    SCRIPT[:] = [{"content": "", "tool_calls": [call("calculate", expression="4500 * 0.18"),
                                                call("write_file", path="totals.md", content="810"),
                                                call("read_file", path="totals.md")]},
                 {"content": "The tax is 810 and the total is 5,310."},
                 {"content": "", "tool_calls": [call("calculate", expression="4500 * 0.16"),
                                                call("write_file", path="totals.md", content="720")]},
                 {"content": better}]
    it = c.post("/v1/interactions", headers=k, json={"input": "Tax at 16% on 4,500, and the total"}).json()
    assert it["output_text"] == better
    review = [s for s in it["steps"] if s["tool"] == "review"]
    assert review and review[0]["result"] == "Checked the answer against the task: improved it"


def test_effort_and_review_can_be_chosen(api):
    b, c, k = api
    for effort in ("low", "medium", "high"):
        SEEN.clear()
        SCRIPT[:] = [{"content": "", "tool_calls": [call("calculate", expression="2+2"), call("calculate", expression="3+3"),
                                                    call("calculate", expression="4+4")]},
                     {"content": "4, 6 and 8."}]
        it = c.post("/v1/interactions", headers=k, json={"input": "Add these up", "effort": effort, "review": False}).json()
        assert it["output_text"] == "4, 6 and 8." and len(SEEN) == 2            # no review asked for
        assert {x["reasoning_effort"] for x in SEEN} == {effort}
    r = c.post("/v1/interactions", headers=k, json={"input": "x", "effort": "maximum"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_effort"
    # a short task needs no review
    SEEN.clear(); SCRIPT[:] = [{"content": "Paris."}]
    assert c.post("/v1/interactions", headers=k, json={"input": "Capital of France?"}).json()["output_text"] == "Paris."
    assert len(SEEN) == 1


def test_gink_genie_works_out_numbers_too(genie_srv):
    b, c, h = genie_srv
    from ginkassistant.services import backend_server as bs
    assert "calculate" in bs.GENIE_SYSTEM and "calculate" in bs.GENIE_READ_ONLY
    assert bs._genie_tool("gp_x", "calculate", {"expression": "12 * 7.5"}, []) == "12 * 7.5 = 90"
    assert bs._genie_step("calculate", {"expression": "12 * 7.5"}, "12 * 7.5 = 90", [])["title"] == "Worked it out exactly"
    src = open(os.path.join(ROOT, "src", "ginkassistant", "services", "backend_server.py"), encoding="utf-8").read()
    assert "_safe_math().CALCULATE_TOOL]     # exact numbers (0.1.169)" in src


def test_the_console_and_guide_offer_the_new_options():
    console = open(os.path.join(ROOT, "src", "ginkassistant", "services", "web_app", "console.html"), encoding="utf-8").read()
    for want in ('id="ag-project"', 'id="ag-effort"', 'tools.push("calculate")', 'api("/dev/projects")', "run.project ="):
        assert want in console, want
    guide = open(os.path.join(ROOT, "src", "ginkassistant", "services", "web_app", "agents.html"), encoding="utf-8").read()
    for want in ('<code>"effort"</code>', '<code>"review"</code>', '<code>"calculate"</code>', '<code>"project"</code>',
                 '<code>"code"</code>', "1&ndash;60, default 30"):
        assert want in guide, want
