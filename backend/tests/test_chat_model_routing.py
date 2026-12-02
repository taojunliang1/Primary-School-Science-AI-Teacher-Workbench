import asyncio
import base64
from types import SimpleNamespace

import pytest

from backend.chat import ChatRequest, chat_events


@pytest.mark.parametrize("selected,with_image,expected", [
    ("science", False, "deepseek-flash"),
    ("general", False, "deepseek-v4-pro"),
    ("general", True, "deepseek-flash"),
])
def test_courseware_honors_model_selection_and_visual_compatibility(monkeypatch, selected, with_image, expected):
    requested_models = []

    async def provider(client, key, model, messages, **options):
        requested_models.append(model)
        return "第 1 页｜串联与并联"

    async def pipeline(complete, context, ppt, media, user, model, *args, **options):
        assert model == expected
        assert options["subject_id"] == "middle-physics"
        await complete("生成逐页蓝图", context)
        yield {"type": "done", "reply": {"model": model, "artifacts": []}}

    monkeypatch.setattr("backend.chat.collect_deepseek_text", provider)
    monkeypatch.setattr("backend.chat.courseware_events", pipeline)
    payload = ChatRequest(
        subject_id="middle-physics", model=selected,
        messages=[{"role": "user", "content": "制作6页九年级串并联电路PPT"}],
        images=[base64.b64encode(b"\xff\xd8\xff").decode()] if with_image else [],
    )

    async def run():
        return [e async for e in chat_events(payload, "test", SimpleNamespace(catalog_text=lambda: ""), None, None, 1)]

    assert asyncio.run(run())[-1]["reply"]["model"] == expected
    assert requested_models == [expected]
