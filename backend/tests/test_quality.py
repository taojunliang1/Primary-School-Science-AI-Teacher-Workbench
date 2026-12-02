import asyncio
import json
from copy import deepcopy

import httpx
import pytest

from backend.tests.test_chat_artifacts import server
from backend.chat import ChatRequest, _stream_deepseek
from backend.streaming import with_heartbeats
from backend.visual_review import review_export, take_budget
from backend.skill_runtime.ppt_master import PptMasterService

DECK = {"title":"纸巾实验","slides":[
    {"layout":"content","title":"观察纸巾","bullets":["记录纸巾干湿"],"note":"请学生先预测再观察。"},
    {"layout":"quote","title":"解释证据","bullets":["比较预测与观察"],"note":"请学生说明证据。"}]}


def test_provider_thinking_payload():
    requests=[]
    def respond(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200,text='data: {"choices":[{"delta":{"content":"结果"}}]}\n\ndata: [DONE]\n\n')
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            return [x async for x in _stream_deepseek(client,"dummy","deepseek-v4-pro",
                [{"role":"user","content":"设计对照实验"}],None,thinking=True,effort="high",max_tokens=16384)]
    asyncio.run(run())
    assert requests[0]["thinking"] == {"type":"enabled"}
    assert requests[0]["reasoning_effort"] == "high" and requests[0]["max_tokens"] == 16384
    assert ChatRequest(messages=[{"role":"user","content":"问题"}]).model == "general"


def test_heartbeat_and_cancel_cleanup():
    cleaned=[]
    async def source():
        try:
            await asyncio.sleep(.025)
            yield {"type":"delta","text":"完成"}
        finally: cleaned.append(True)
    async def run():
        events=[e async for e in with_heartbeats(source(), interval=.005)]
        assert any(e["type"] == "heartbeat" for e in events)
        assert events[-1]["text"] == "完成"
        iterator=with_heartbeats(source(), interval=.005)
        assert (await anext(iterator))["type"] == "heartbeat"
        await iterator.aclose()
    asyncio.run(run())
    assert len(cleaned)==2


def test_visual_feedback_changes_only_target_and_rechecks(tmp_path, monkeypatch):
    service=PptMasterService(tmp_path)
    original=service.create(DECK, 1, expected_pages=2)
    original_bytes=original.path.read_bytes()
    calls=[]
    monkeypatch.setattr("backend.visual_review.render_pages", lambda path,pages:["data:image/png;base64,eA=="]*len(pages))
    async def complete(prompt,context,**options):
        calls.append(options)
        if options.get("model") == "deepseek-flash":
            # After repair, look again.
            text={"pages":[]} if len(calls)>1 else {"pages":[{"page":1,"severity":"major","issue":"字太密","fix":"缩短标题"}]}
        else:
            text={"replacements":[{"page":1,"slide":{"title":"观察证据"}}]}
        return json.dumps(text,ensure_ascii=False)
    result,record=asyncio.run(review_export(complete,deepcopy(DECK),original,service,1,"教师要求","计划",False))
    source=json.loads(result.path.with_suffix(".source.json").read_text(encoding="utf-8"))
    assert result.artifact_id != original.artifact_id
    assert source["slides"][0]["title"] == "观察证据"
    assert source["slides"][1]["title"] == "解释证据"
    assert original.path.read_bytes() == original_bytes
    assert record["status"] == "ok" and record["rounds"] == 2


def test_invalid_review_or_renderer_preserves_download(tmp_path, monkeypatch):
    service=PptMasterService(tmp_path); original=service.create(DECK,1,expected_pages=2)
    monkeypatch.setattr("backend.visual_review.render_pages",lambda path,pages:["image"])
    async def complete(*args,**kwargs):
        return '{"pages":[{"page":24,"severity":"major","issue":"问题","fix":"修复"}]}'
    result,record=asyncio.run(review_export(complete,deepcopy(DECK),original,service,1,"","",False))
    assert result == original and record["status"] == "warning" and original.path.is_file()
    def fail(*args): raise RuntimeError("browser absent")
    monkeypatch.setattr("backend.visual_review.render_pages",fail)
    result,record=asyncio.run(review_export(complete,deepcopy(DECK),original,service,1,"","",False))
    assert result == original and record["status"] == "warning"


def test_visual_daily_budget_is_shared(tmp_path):
    assert all(take_budget(tmp_path, 4) for _ in range(20))
    assert not take_budget(tmp_path, 4)
    assert take_budget(tmp_path, 5)


def test_thinking_tool_round_truncation_and_image_routing(server, monkeypatch):
    from backend.tests.test_chat_artifacts import login, API
    client,password,*_=server
    history=[]
    async def stream(_client,_key,model,messages,tools,**options):
        history.append((model,deepcopy(messages),options))
        if len(history)==1:
            yield {"choices":[{"delta":{"reasoning_content":"internal context","tool_calls":[
                {"index":0,"id":"test","function":{"name":"list_skills","arguments":"{}"}}]}}]}
        else:
            yield {"choices":[{"delta":{"content":"已取得技能结果"},"finish_reason":"length"}]}
    monkeypatch.setattr("backend.chat._stream_deepseek",stream)
    response=client.post(API+"/chat/completions",headers=login(client,password),json={
        "messages":[{"role":"user","content":"请列出可以使用的技能"}]})
    assert response.status_code==200, response.text
    assert "达到输出上限" in response.json()["text"]
    assert history[0][0]=="deepseek-v4-pro"
    assert history[0][2]["thinking"] and history[0][2]["max_tokens"]==16384
    assistant=next(m for m in history[1][1] if m["role"]=="assistant")
    assert assistant["reasoning_content"]=="internal context"
    assert "internal context" not in response.text
    history.clear()
    # Backend routes a photographed question without altering the user's selected model.
    response=client.post(API+"/chat/completions",headers=login(client,password),json={
        "model":"general","thinking":False,"images":["/9j/"],
        "messages":[{"role":"user","content":"识别器材"}]})
    assert response.status_code==200
    assert history[0][0]=="deepseek-flash" and not history[0][2]["thinking"]

def test_visual_sample_spans_long_deck_and_invalid_severity_is_not_downgraded():
    from backend.visual_review import sample_pages, parse_review
    deck = {"slides": [{"layout": "diagram"} for _ in range(30)]}
    sampled = sample_pages(deck)
    assert len(sampled) == 4 and sampled[0] == 1 and sampled[-1] >= 21
    with pytest.raises(ValueError):
        parse_review('{"pages":[{"page":1,"severity":"unknown","issue":"遮挡","fix":"外移"}]}', sampled)
    with pytest.raises(ValueError):
        parse_review('{"pages":[{"page":30,"severity":"major","issue":"遮挡","fix":"外移"}]}', [1,2,3,4])


def test_malformed_visual_result_retries_format_before_giving_up(tmp_path, monkeypatch):
    service=PptMasterService(tmp_path)
    original=service.create(DECK,1,expected_pages=2)
    monkeypatch.setattr("backend.visual_review.render_pages",lambda path,pages:["image"] * len(pages))
    attempts=[]
    async def complete(*args,**kwargs):
        attempts.append(args)
        return "bad json" if len(attempts)==1 else '```json\n{"pages":[]}\n```'
    result, record=asyncio.run(review_export(complete,deepcopy(DECK),original,service,1,"","",False))
    assert result == original and record["status"]=="ok" and len(attempts)==2


def test_visual_sample_prioritizes_diagrams_and_native_tables_across_deck():
    from backend.visual_review import sample_pages
    slides = [{"layout": "content"} for _ in range(20)]
    slides[6]["layout"] = "diagram"
    slides[8]["layout"] = "record"
    slides[15]["layout"] = "inquiry"
    assert sample_pages({"slides": slides}) == [1, 7, 9, 16]
