import test from 'node:test'
import assert from 'node:assert/strict'
import { requestChatReply } from '../src/data/chatApi.js'

test('final NDJSON message without newline is accepted and key settings survive', async () => {
  let body
  const oldFetch = globalThis.fetch
  try {
    globalThis.fetch = async (_url, options) => {
      body = JSON.parse(options.body)
      return new Response(JSON.stringify({type:'heartbeat'})+'\n'+JSON.stringify({type:'done',reply:{text:'完成'}}))
    }
    const result = await requestChatReply({messages:[{role:'user',text:'解释实验',attachments:[]}],model:'general',subjectId:'middle-physics',token:'test'})
    assert.equal(result.text, '完成')
    assert.equal(body.model, 'general')
    assert.equal(body.thinking, true)
    assert.equal(body.subject_id, 'middle-physics')
  } finally { globalThis.fetch = oldFetch }
})

test('oversized and unsupported documents fail visibly before AI request', async () => {
  for (const attachment of [
    {name:'过大.pdf',file:{size:6*1024*1024}},
    {name:'实验.xlsx',file:{size:10}},
  ]) {
    await assert.rejects(requestChatReply({messages:[{role:'user',text:'分析',attachments:[attachment]}],token:'test'}), /5 MB|暂不支持分析/)
  }
})

test('restored image without original file must be reattached instead of silently omitted', async () => {
  await assert.rejects(requestChatReply({
    messages: [{ role: 'user', text: '分析图片', attachments: [{ image: true, name: '实验.png' }] }],
    token: 'test',
  }), /图片原文件不可用/)
})

test('document truncation is disclosed and every attachment gets a bounded excerpt', async () => {
  const oldFetch = globalThis.fetch
  const warnings = []
  let body
  try {
    globalThis.fetch = async (_url, options) => {
      body = JSON.parse(options.body)
      return new Response(JSON.stringify({type:'done',reply:{text:'完成'}}))
    }
    const attachments = ['a','b','c','d'].map(name=>({name:name+'.txt',file:{size:7000,text:async()=>name.repeat(7000)}}))
    await requestChatReply({messages:[{role:'user',text:'请分析',attachments}],token:'test',onEvent:e=>warnings.push(e)})
    const content=body.messages.at(-1).content
    assert.ok(content.length <= 24000)
    for (const name of ['a','b','c','d']) assert.ok(content.includes('附件文件名：'+name+'.txt'))
    assert.equal(warnings.length,4)
    assert.ok(content.includes('仅包含部分摘录'))
  } finally { globalThis.fetch=oldFetch }
})

test('validation errors are readable instead of [object Object]',async()=>{
  const oldFetch=globalThis.fetch
  try{
    globalThis.fetch=async()=>new Response(JSON.stringify({detail:[{msg:'too long'}]}),{status:422})
    await assert.rejects(requestChatReply({messages:[{role:'user',text:'分析'}],token:'test'}),/超过接口限制/)
  }finally{globalThis.fetch=oldFetch}
})
