import assert from 'node:assert/strict';
import fs from 'node:fs';
import test from 'node:test';
import {buildQuestions,candidates,createSession,formats,prioritize} from '../docs/js/quiz.js';
import {DAY,emptyHistory,isDue,openHistory,parseBackup,recordAnswer} from '../docs/js/storage.js';
import {setupOffline} from '../docs/js/offline.js';

const read=path=>JSON.parse(fs.readFileSync(new URL('../docs/'+path,import.meta.url),'utf8'));
const countries=new Map(read('data/countries.json').countries.map(c=>[c.countryId,c]));
const rankings=read('data/rankings/catalog.json').rankings;
const features=read('maps/world.json').features;
const questions=buildQuestions(countries,rankings,features);
const now=Date.parse('2026-06-01T12:00:00.000Z');

test('全形式の設問と一意な選択肢',()=>{
  for (const format of Object.keys(formats)) assert(candidates(questions,format,'','').length, format);
  for (const question of questions) {
    if (question.modes.some(m=>['four','card','map-name','name-map','capital-map','feature'].includes(m))) {
      assert(question.map);
      assert(countries.has(question.countryId));
    }
    if (question.alternatives) {
      assert(question.alternatives.length>=3);
      assert(!question.alternatives.includes(question.answer));
      assert.equal(new Set(question.alternatives).size,question.alternatives.length);
    }
  }
});

test('すべての正解・出典・地図を収録データと照合',()=>{
  const shapes=new Set(features.map(f=>f.id));
  const sources=new Set(read('data/sources.json').sources.map(s=>s.sourceId));
  const qualified=new Set(rankings.filter(r=>r.rankQuiz).map(r=>r.datasetId));
  const modesById=new Set();
  for (const q of questions) {
    assert(q.sourceIds.length && q.sourceIds.every(id=>sources.has(id)),q.knowledgeId);
    for (const mode of q.modes) {
      const key=JSON.stringify([q.knowledgeId,mode]);
      assert(!modesById.has(key),key);
      modesById.add(key);
    }
    if (q.ranking) {
      assert(qualified.has(q.ranking.datasetId),q.knowledgeId);
      assert.deepEqual(q.sourceIds,q.ranking.sourceIds);
      const entries=q.ranking.entries;
      if (q.modes.includes('order')) {
        assert.deepEqual(q.answer,entries.slice(0,4).map(e=>e.countryId));
        assert.equal(new Set(entries.slice(0,4).map(e=>e.rank)).size,4);
        continue;
      }
      assert.deepEqual(q.entry,entries.find(e=>e.countryId===q.countryId));
      assert.equal(entries.filter(e=>e.rank===q.entry.rank).length,1);
      if (q.modes.includes('gap')) {
        assert.equal(q.answer,String(q.entry.rank));
        continue;
      }
      assert.equal(q.entry.rank,1);
    }
    const country=countries.get(q.countryId);
    assert(q.map && shapes.has(country.mapId),q.knowledgeId);
    if (q.knowledgeId.startsWith('capital:')) {
      assert(country.capitalQuiz && country.capitals.length===1);
      assert.equal(q.answer,country.capitals[0].nameJa);
      assert(q.sourceIds.includes(country.capitals[0].sourceId));
    } else {
      assert.equal(q.answer,country.nameJa);
      if (q.knowledgeId.startsWith('feature:')) {
        const fact=country.facts.find(f=>f.quizClue && f.factId===q.knowledgeId.slice(8));
        assert(fact && q.prompt.includes(fact.text));
      }
    }
  }
});

if (process.env.GEO_BASELINE_RANKINGS && process.env.GEO_BASELINE_COUNTRIES) {
  test('前回からの国・ランキング・知識IDを保持',()=>{
    const original=path=>JSON.parse(fs.readFileSync(path,'utf8'));
    const oldRankings=original(process.env.GEO_BASELINE_RANKINGS).rankings;
    const oldCountries=new Map(original(process.env.GEO_BASELINE_COUNTRIES).countries.map(c=>[c.countryId,c]));
    const oldKnowledge=new Set(buildQuestions(oldCountries,oldRankings,features).map(q=>q.knowledgeId));
    const active=new Set(questions.map(q=>q.knowledgeId));
    const current=new Map(rankings.map(r=>[r.datasetId,r]));
    assert.deepEqual([...countries.keys()],[...oldCountries.keys()]);
    for (const old of oldRankings) assert.deepEqual(current.get(old.datasetId),old,old.datasetId);
    for (const id of oldKnowledge) assert(active.has(id),id);
    console.log(`保持した系列 ${oldRankings.length}、保持した知識ID ${oldKnowledge.size}、現在の知識ID ${active.size}、出題レコード ${questions.length}`);
  });
}

test('順方向、逆方向、カードで首都知識IDを共有',()=>{
  const q=questions.find(i=>i.knowledgeId==='capital:JPN');
  assert.deepEqual(q.modes,['four','card','capital-map']);
  assert(questions.some(i=>i.knowledgeId==='position:JPN'));
  assert(!questions.some(i=>i.knowledgeId==='capital:ZAF'));
});

test('誤答の3問後に一度だけ再出題',()=>{
  const items=questions.slice(0,6);
  const session=createSession(items,6,'four');
  assert.equal(session.next().question,items[0]);
  session.grade(false);
  for (let i=1;i<=3;i++) {
    assert.equal(session.next().question,items[i]);
    session.grade(true);
  }
  assert.deepEqual(session.next(),{question:items[0],retry:true,number:5});
  session.grade(false);
  for (let i=4;i<=5;i++) {
    assert.equal(session.next().question,items[i]);
    session.grade(true);
  }
  assert.equal(session.next(),null);
});

test('セッション末尾の誤答も一度再出題',()=>{
  const session=createSession(questions.slice(0,1),1,'four');
  assert(!session.next().retry);
  session.grade(false);
  assert(session.next().retry);
  session.grade(false);
  assert.equal(session.next(),null);
});

test('翌日の復習と1/3/7/14/30日の階梯',()=>{
  const history=emptyHistory();
  const question=questions[0];
  const id=question.knowledgeId;
  recordAnswer(history,id,false,now);
  const retry=recordAnswer(history,id,true,now+1000);
  assert(retry.needsReview);
  assert.equal(Date.parse(retry.dueAt),now+DAY);
  assert(!isDue(retry,now+DAY-1));
  assert(isDue(retry,now+DAY));
  assert.equal(prioritize([question],history.records,'due',now+DAY).length,1);
  assert.equal(prioritize([question],history.records,'wrong',now).length,1);
  for (const [index,days] of [1,3,7,14,30,30].entries()) {
    const when=now+(index+1)*DAY;
    const record=recordAnswer(history,id,true,when);
    assert(!record.needsReview);
    assert.equal(Date.parse(record.dueAt),when+days*DAY);
  }
  assert.equal(prioritize([question],history.records,'wrong',now+DAY).length,0);
  assert.equal(parseBackup(JSON.stringify(history)).records[id].wrong,1);
});

test('破損・不正なバックアップと保存失敗',()=>{
  for (const input of ['[', '{}','{"schemaVersion":1,"records":[]}',
    '{"schemaVersion":1,"records":{"position:JPN":{"answers":-1}}}']) assert.throws(()=>parseBackup(input));
  let saved='broken';
  globalThis.localStorage={getItem:()=>saved,setItem:(_,value)=>{saved=value;}};
  const warnings=[];
  const store=openHistory(message=>warnings.push(message));
  recordAnswer(store.current(),'position:JPN',true,now);
  store.persist();
  assert.equal(saved,'broken');
  assert(warnings[0].includes('読み込めません'));
  store.replace(emptyHistory());
  assert.equal(warnings.at(-1),'');
  globalThis.localStorage.setItem=()=>{throw new Error('quota');};
  store.persist();
  assert(warnings.at(-1).includes('保存できません'));
  delete globalThis.localStorage;
});

test('Service Workerが制御を引き継いだ後で有効化されても保存完了を確かめる',async()=>{
  const active=new EventTarget();
  active.state='activating';
  let checks=0;
  active.postMessage=(_message,[port])=>{
    checks++;
    port.postMessage({kind:'status',done:20,total:20});
  };
  const serviceWorker=new EventTarget();
  serviceWorker.controller=active;
  serviceWorker.register=async()=>new EventTarget();
  const restore=Object.getOwnPropertyDescriptor(globalThis,'navigator');
  Object.defineProperty(globalThis,'navigator',{configurable:true,value:{serviceWorker}});
  globalThis.window=new EventTarget();
  let ready;
  const complete=new Promise(resolve=>{ready=resolve;});
  const label={dataset:{},set textContent(value) {
    if (value.startsWith('オフライン利用準備完了')) ready();
  }};
  const timer=new Promise((_,reject)=>{
    const timeout=setTimeout(()=>reject(new Error('ready status was not dispatched')),1000);
    complete.then(()=>clearTimeout(timeout));
  });
  try {
    setupOffline(label);
    serviceWorker.dispatchEvent(new Event('controllerchange'));
    await Promise.resolve();
    assert.equal(checks,0);
    active.state='activated';
    active.dispatchEvent(new Event('statechange'));
    await Promise.race([complete,timer]);
    assert.equal(label.dataset.ready,'true');
    assert.equal(checks,1);
  } finally {
    Object.defineProperty(globalThis,'navigator',restore);
    delete globalThis.window;
  }
});
