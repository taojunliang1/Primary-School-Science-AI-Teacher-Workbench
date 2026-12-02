import asyncio
from collections import Counter
import json
import re

import pytest
from fastapi import HTTPException

from backend import courseware
from backend.courseware import _draft_in_sections, _reconcile_section_slides, _review_in_sections, _heal_deck_for_export


def slide(n):
    return {'layout':'content','title':f'证据 {n}','bullets':[f'第{n}项独立观察'],
            'note':f'根据第{n}项观察记录追问，比较预测与实测并说明判断依据。'}


def test_failed_large_range_splits_without_regenerating_successful_ranges():
    calls=Counter()
    async def complete(prompt,context,**options):
        start,end=map(int,re.search(r'本次只制作第 (\d+)–(\d+) 页',prompt).groups())
        calls[start,end]+=1
        assert context[-1]['content']=='完整逐页计划'
        if start==6 and end==10:
            return '{"slides":['
        return json.dumps({'title':'探究','slides':[slide(n) for n in range(start,end+1)]})
    draft=asyncio.run(_draft_in_sections(complete,'总页数：14',[{'role':'user','content':'完整逐页计划'}],14,'探究'))
    assert [s['title'] for s in draft['slides']]==[f'证据 {n}' for n in range(1,15)]
    assert calls[1,5]==calls[11,14]==1
    assert calls[6,10]==2 and calls[6,7]==calls[8,10]==1


def test_missing_page_cannot_be_filled_by_generic_discussion():
    assert _reconcile_section_slides([slide(1)],2,True,True) is None
    assert _reconcile_section_slides([slide(1),slide(2),slide(3)],2,True,True) is None
    async def empty(*args,**kwargs): return '{"title":"探究","slides":[]}'
    with pytest.raises(HTTPException) as exc:
        asyncio.run(_draft_in_sections(empty,'',[],1,'探究'))
    assert '1–1' in exc.value.detail and '占位' in exc.value.detail


def test_long_deck_review_covers_every_original_page_and_scopes_replacements():
    reviewed=[]
    async def complete(prompt,context,**options):
        rows=json.loads(context[-1]['content'].split('本组待审页（使用原始页码）：\n')[1].split('\n版面及字段检查结果')[0])
        group=[row['page'] for row in rows]
        reviewed.extend(group)
        # A group must not rewrite a page in another group's remit.
        replacements=[{'page':group[0],'slide':{'note':'本组核对后的专用讲稿。'}}]
        if group[0]>1: replacements.append({'page':1,'slide':{'title':'越界改动'}})
        return json.dumps({'checks':[{'page':n,'issue':'观察任务与证据相符。'} for n in group], 'replacements':replacements})
    draft={'title':'探究','slides':[slide(n) for n in range(1,15)]}
    result,ok=asyncio.run(_review_in_sections(complete,draft,'需求','计划',False))
    assert ok and sorted(reviewed)==list(range(1,15))
    assert result['slides'][0]['title']=='证据 1'
    assert draft['slides'][0]['note']!=result['slides'][0]['note']


def test_structural_healing_keeps_overflow_and_does_not_invent_missing_notes():
    data={'title':'探究','slides':[slide(1),slide(2)]}
    data['slides'][0]['bullets']=[f'证据说明 {n}' for n in range(9)]
    data['slides'][1]['note']=''
    healed=_heal_deck_for_export(data,False)
    for n in range(6,9): assert f'证据说明 {n}' in healed['slides'][0]['note']
    assert healed['slides'][1]['note']==''


def test_incomplete_review_keeps_draft_and_reports_unverified_status():
    async def complete(prompt,context,**options):
        rows=json.loads(context[-1]['content'].split('本组待审页（使用原始页码）：\n')[1].split('\n版面及字段检查结果')[0])
        if rows[0]['page']==5:
            raise HTTPException(504,'模型本次响应超时')
        return json.dumps({'checks':[{'page':row['page'],'issue':'观察内容与证据相符。'} for row in rows], 'replacements':[]})
    draft={'title':'探究','slides':[slide(n) for n in range(1,15)]}
    result,verified=asyncio.run(_review_in_sections(complete,draft,'需求','计划',False))
    assert not verified
    assert result==draft


def test_invalid_credentials_do_not_fan_out_into_page_retries():
    calls=[]
    async def complete(*args,**options):
        calls.append(1)
        raise HTTPException(401,'密钥无效')
    with pytest.raises(HTTPException) as exc:
        asyncio.run(_draft_in_sections(complete,'总页数：5',[],5,'探究'))
    assert exc.value.status_code==401
    assert len(calls)==1


def test_draft_deadline_cancels_stream_and_names_only_missing_range(monkeypatch):
    monkeypatch.setattr(courseware,'MODEL_CALL_TIMEOUT_SECONDS',0.03)
    monkeypatch.setattr(courseware,'DRAFT_STAGE_TIMEOUT_SECONDS',0.05)
    calls=Counter()
    cancelled=[]
    async def complete(prompt,context,**options):
        start,end=map(int,re.search(r'本次只制作第 (\d+)–(\d+) 页',prompt).groups())
        calls[start,end]+=1
        if start==1:
            return json.dumps({'title':'探究','slides':[slide(n) for n in range(start,end+1)]})
        try:
            await asyncio.sleep(10)
        finally:
            cancelled.append((start,end))
    async def run():
        with pytest.raises(HTTPException) as exc:
            await _draft_in_sections(complete,'总页数：10',[],10,'探究')
        assert exc.value.status_code==504
        assert '6–10' in exc.value.detail and '1–5' not in exc.value.detail
        assert not [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]
    asyncio.run(run())
    assert calls[1,5]==1 and cancelled


def test_fatal_range_error_cancels_other_inflight_ranges(monkeypatch):
    cancelled=[]
    async def complete(prompt,context,**options):
        start=int(re.search(r'本次只制作第 (\d+)–',prompt)[1])
        if start==1:
            await asyncio.sleep(0.01)
            raise HTTPException(401,'密钥无效')
        try:
            await asyncio.sleep(10)
        finally:
            cancelled.append(start)
    async def run():
        with pytest.raises(HTTPException):
            await _draft_in_sections(complete,'总页数：10',[],10,'探究')
        assert cancelled==[6]
        assert not [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]
    asyncio.run(run())


def test_review_deadline_preserves_successful_revisions(monkeypatch):
    monkeypatch.setattr(courseware,'REVIEW_STAGE_TIMEOUT_SECONDS',0.03)
    async def complete(prompt,context,**options):
        rows=json.loads(context[-1]['content'].split('本组待审页（使用原始页码）：\n')[1].split('\n版面及字段检查结果')[0])
        if rows[0]['page']==1:
            return json.dumps({'checks':[{'page':row['page'],'issue':'观察任务与证据相符。'} for row in rows],
                'replacements':[{'page':1,'slide':{'note':'保留已经核对的具体教师讲稿。'}}]})
        await asyncio.sleep(10)
    draft={'title':'探究','slides':[slide(n) for n in range(1,9)]}
    result,verified=asyncio.run(_review_in_sections(complete,draft,'需求','计划',False))
    assert not verified
    assert result['slides'][0]['note']=='保留已经核对的具体教师讲稿。'
    assert result['slides'][4:]==draft['slides'][4:]


def test_planning_timeout_falls_back_to_direct_page_outline(monkeypatch):
    monkeypatch.setattr(courseware,'PLAN_TIMEOUT_SECONDS',0.01)
    calls=[]
    async def complete(prompt,context,**options):
        calls.append(options)
        if len(calls)==1:
            await asyncio.sleep(10)
        return '第1页：观察现象。第2页：依据证据归纳。'
    async def run():
        events=courseware.courseware_events(complete,[{'role':'user','content':'制作两页课件'}],
            None,None,1,'general',2,'探究',False)
        try:
            await events.__anext__()
            retry=await events.__anext__()
            assert '重新获取' in retry['label']
            ready=await events.__anext__()
            assert '编排课件内容' in ready['label']
        finally:
            await events.aclose()
    asyncio.run(run())
    assert len(calls)==2 and all(call['thinking'] is False for call in calls)


def test_incomplete_plan_retries_with_bounded_compact_budget():
    calls=[]
    async def complete(prompt,context,**options):
        calls.append(options)
        count=19 if len(calls)==1 else 20
        return '\n'.join(f'第{n}页：用第{n}项观察证据完成独立任务。' for n in range(1,count+1))
    async def run():
        events=courseware.courseware_events(complete,[{'role':'user','content':'制作20页课件'}],
            None,None,1,'general',20,'探究',False)
        try:
            await events.__anext__()
            assert '重新获取' in (await events.__anext__())['label']
            assert '编排课件内容' in (await events.__anext__())['label']
        finally:
            await events.aclose()
    asyncio.run(run())
    assert [call['max_tokens'] for call in calls]==[3000,1800]


def test_twice_incomplete_plan_never_starts_drafting():
    calls=[]
    async def complete(prompt,context,**options):
        calls.append(options)
        return '第1页：观察。\n第3页：迁移。'
    async def run():
        events=courseware.courseware_events(complete,[{'role':'user','content':'制作3页课件'}],
            None,None,1,'general',3,'探究',False)
        with pytest.raises(HTTPException) as exc:
            async for _ in events:
                pass
        assert '缺少第 2 页' in exc.value.detail
    asyncio.run(run())
    assert len(calls)==2 and not any(call.get('json_output') for call in calls)


def test_repair_retries_only_rejected_page_with_its_actual_layout_diagnostic():
    calls=[]
    async def complete(prompt,context,**options):
        rows=json.loads(context[-1]['content'].split('本次只修订以下原始页码：\n')[1])
        calls.append([row['page'] for row in rows])
        if len(calls)==1:
            return json.dumps({'replacements':[
                {'page':1,'slide':{'note':'已通过页面的具体讲稿，不应再次生成。'}},
                {'page':2,'slide':{'note':'第二页的完整具体讲稿。','bullets':['过长内容'*100]}},
            ]})
        assert rows[0]['lastRevisionProblem']
        return json.dumps({'replacements':[{'page':2,'slide':{'note':'第二页的完整具体讲稿。','bullets':['用观察证据解释现象。']}}]})
    draft={'title':'探究','slides':[slide(1),slide(2)]}
    for page in draft['slides']:
        page['note']=''
    issues=courseware._draft_issues(draft,False)
    revised=asyncio.run(courseware._repair_pages(complete,draft,issues,[],'需求','计划',False))
    assert calls==[[1,2],[2]]
    assert revised['slides'][0]['note']=='已通过页面的具体讲稿，不应再次生成。'
    assert not courseware._draft_issues(revised,False)


def test_empty_replacements_without_page_checks_cannot_claim_completed_review():
    calls=[]
    async def complete(*args,**options):
        calls.append(options)
        return '{"replacements":[]}'
    draft={'title':'探究','slides':[slide(n) for n in range(1,5)]}
    output,verified=asyncio.run(_review_in_sections(complete,draft,'需求','计划',False))
    assert output==draft and not verified
    assert [call['thinking'] for call in calls]==[True,False]


def test_review_retries_incomplete_checks_without_losing_original_pages():
    calls=[]
    async def complete(*args,**options):
        calls.append(options)
        pages=range(1,4 if len(calls)==1 else 5)
        return json.dumps({'checks':[{'page':n,'issue':'数据为情境示例，观察任务和图解一致。'} for n in pages],'replacements':[]})
    draft={'title':'探究','slides':[slide(n) for n in range(1,5)]}
    output,verified=asyncio.run(_review_in_sections(complete,draft,'需求','计划',False))
    assert output==draft and verified and len(calls)==2


def test_silkworm_larval_structure_never_uses_winged_adult_preset():
    draft={'title':'蚕的一生','slides':[{'layout':'diagram','title':'幼虫外形解析',
        'visualPreset':'insect-body','bullets':['观察胸足与腹足。'],'note':'从侧面观察幼虫足的数量和位置。'}]}
    output=courseware._prefer_lesson_diagrams(draft,'制作蚕幼虫结构课件')
    assert output['slides'][0]['visualPreset']=='silkworm-body'
    assert output['slides'][0]['bullets']==['观察胸足与腹足。']


def test_cover_rendered_facts_follow_actual_diagram_inheritance_and_image_priority():
    draft={'title':'探究','slides':[
        {'layout':'cover','title':'封面'},
        {'layout':'compare','title':'两种现象','diagram':{'labels':[]}},
        {'layout':'diagram','title':'幼虫外形解析','visualPreset':'silkworm-body'},
    ]}
    facts=courseware._rendered_facts(draft,1)
    assert facts['diagramReference']['page']==3
    assert facts['diagramReference']['visualPreset']=='silkworm-body'
    draft['slides'][0]['image']={'assetId':'0'*32}
    facts=courseware._rendered_facts(draft,1)
    assert facts['attachedImage'] and 'diagramReference' not in facts


def test_consistency_hints_target_imagined_visuals_and_unlabelled_observations():
    draft={'title':'蚕的一生','slides':[
        {'layout':'cover','title':'蚕的一生','note':'请学生看封面上的四张线稿，封面上的环形图暗示循环。'},
        {'layout':'compare','title':'两组蚕的变化','note':'展示同一天拍摄的两组蚕盒照片。',
         'items':[{'label':'第一组','detail':'蚕长3厘米。'},{'label':'第二组','detail':'蚕长1.5厘米。'}]},
        {'layout':'process','title':'四阶段','note':'本页用环形流程图展示四阶段。'},
        {'layout':'diagram','title':'幼虫外形解析','visualPreset':'silkworm-body'},
    ]}
    assert set(courseware._content_consistency_issues(draft))=={1,2,3}
    draft['slides'][0]['note']='先观察封面幼虫结构缩略图，再提问已有经验。'
    draft['slides'][1]['subtitle']='假设示例：具体长度需要用小组实测记录替换。'
    draft['slides'][1]['note']='用两组情境卡比较，提醒这些是示例而非实测资料。'
    draft['slides'][2]['note']='按线性阶段卡依次比较；教师另行在黑板上用环形图表示后代继续循环。'
    assert not courseware._content_consistency_issues(draft)
