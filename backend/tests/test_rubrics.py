from backend.tests.test_prep import LESSON, LESSONS, prep_server


def test_ai_rubric_is_private_grounded_and_confirmed_separately(prep_server, monkeypatch):
    client, _, teacher, other, *_ = prep_server
    lesson = client.post(LESSONS, headers=teacher, json=LESSON).json()
    route = f"{LESSONS}/{lesson['id']}"
    rubric = route + "/rubric"
    text = "记录纸巾干湿，用观察结果解释空气占据空间。"
    rows = [{"dimension": d, "meets": "记录清楚", "developing": "记录不完整", "followUp": "你观察到了什么？",
             "evidence": "记录纸巾干湿"} for d in ["预测", "观察记录", "依据证据解释"]]
    calls = []
    async def provider(key, model, messages, **kwargs):
        calls.append(messages)
        return {"criteria": rows}
    monkeypatch.setattr("backend.rubrics.request_deepseek_json", provider)
    assert client.post(rubric + "/draft", headers=teacher).status_code == 422
    client.patch(route, headers=teacher, json={"objectives":text})
    assert client.post(rubric + "/draft", headers=other).status_code == 404
    assert not calls
    draft = client.post(rubric + "/draft", headers=teacher).json()
    assert draft["criteria"] == rows and text in calls[0][-1]["content"]
    assert client.get(rubric, headers=teacher).json()["criteria"] == []
    payload = {**draft, "revision": 0}
    assert client.put(rubric, headers=other, json=payload).status_code == 404
    assert client.put(rubric, headers=teacher, json=payload).json()["revision"] == 1
    assert client.put(rubric, headers=teacher, json=payload).status_code == 409
    assert client.get(rubric, headers=other).status_code == 404
    payload["revision"] = 1
    payload["criteria"][0]["meets"] = "独立完成记录"
    assert client.put(rubric, headers=teacher, json=payload).json()["revision"] == 2
    client.patch(route, headers=teacher, json={"objectives":"观察空气泡"})
    saved = client.get(rubric, headers=teacher).json()
    assert saved["currentBasis"] != saved["basis"]
    assert client.put(rubric, headers=teacher, json={**payload,"revision":2}).status_code == 409
    assert client.post(rubric + "/draft", headers=teacher).status_code == 422
    assert client.get(rubric, headers=teacher).json()["revision"] == 2
