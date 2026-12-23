import test from 'node:test'
import assert from 'node:assert/strict'
import { deskRequest, describeDraftError, topicForQuery } from '../src/data/teachingDesk.js'

test('desk distinguishes local review, history and variants from explicit chat', () => {
  const query = '汇总上个星期三年级错题'
  assert.deepEqual(deskRequest(query), { tab: 'report', period: 'week', offset: -1, query })
  assert.equal(deskRequest('上个月错题分析').period, 'month')
  assert.equal(deskRequest('本周月相错题').period, 'week')
  assert.equal(deskRequest('全部错题的同类题库').tab, 'bank')
  assert.equal(deskRequest('学生小明的错题').tab, 'book')
  assert.equal(deskRequest('为下节课设计一个导入'), null)
  assert.equal(deskRequest(query, 'chat'), null)
  assert.equal(deskRequest('空气占据空间', 'mistakes').tab, 'book')
})

test('prefer the longest known science point, leaving manual choice for unknown labels', () => {
  const points = [{id:'air', label:'空气'}, {id:'volume', label:'空气占据空间'}]
  assert.equal(topicForQuery('《空气 占据空间》同类练习', points), 'volume')
  assert.equal(topicForQuery('浮力', points), '')
  assert.equal(points[0].id, 'air')
})

test('review keeps zero-based first choice and rejects missing or duplicate content', () => {
  const q = {prompt:'哪一种是气体？', options:['空气','水','冰','盐'], answerIndex:0, explanation:'空气是混合气体。'}
  assert.equal(describeDraftError([q]), '')
  assert.match(describeDraftError([{...q, answerIndex:null}]), /尚未选择/)
  assert.match(describeDraftError([q, q]), /重复/)
  assert.match(describeDraftError([{...q, options:['水','水 ','盐','冰']}]), /不同/)
})
