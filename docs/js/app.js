import {renderMap,renderStats} from './browse.js';
import {setupOffline} from './offline.js';
import {buildQuestions} from './quiz.js';
import {emptyHistory,openHistory,parseBackup} from './storage.js';
import {renderStudy} from './study.js';
import {details,el,panel} from './ui.js';

const target=document.querySelector('#screen');
const warning=document.querySelector('#storage-warning');
const dialog=document.querySelector('#settings');
const settingsStatus=document.querySelector('#settings-status');
const state=openHistory(message=>{
  warning.textContent=message;
  warning.hidden=!message;
});
const offline=setupOffline(document.querySelector('#offline'));
let model;

async function json(path) {
  const response=await fetch(path);
  if (!response.ok) throw new Error(`HTTP ${response.status} ${path}`);
  const value=await response.json();
  if (value.schemaVersion!==1) throw new Error(`未対応のデータ形式 ${path}`);
  return value;
}

function route() {
  if (!model) return;
  const [desired,id]=location.hash.slice(1).split('/');
  const page=['map','stats','study','review'].includes(desired)?desired:'map';
  for (const link of document.querySelectorAll('#tabs a')) {
    if (link.hash===`#${page}`) link.setAttribute('aria-current','page');
    else link.removeAttribute('aria-current');
  }
  target.replaceChildren();
  if (page==='map') renderMap(target,model,id);
  if (page==='stats') renderStats(target,model,id);
  if (page==='study' || page==='review') renderStudy(target,model,state,page==='review');
  window.scrollTo(0,0);
}

async function init() {
  const [countriesFile,statistics,coverage,sourcesFile,map]=await Promise.all([
    json('./data/countries.json'),json('./data/rankings/catalog.json'),json('./data/coverage.json'),
    json('./data/sources.json'),json('./maps/world.json'),
  ]);
  const countries=new Map(countriesFile.countries.map(value=>[value.countryId,value]));
  const sources=new Map(sourcesFile.sources.map(value=>[value.sourceId,value]));
  const rankings=statistics.rankings;
  const rankingsById=new Map(rankings.map(value=>[value.datasetId,value]));
  const reverse=new Map();
  for (const ranking of rankings) {
    for (const entry of ranking.entries) {
      if (!reverse.has(entry.countryId)) reverse.set(entry.countryId,[]);
      reverse.get(entry.countryId).push({ranking,entry});
    }
  }
  model={countries,sources,rankings,rankingsById,coverage,regionNames:countriesFile.regions,
    regions:map.regions,features:map.features,reverse,questions:buildQuestions(countries,rankings,map.features)};
  const missing=coverage.indicators.filter(item=>item.status!=='verified').length;
  dialog.append(details('資料の収録状況',el('p',{},`国・地域 ${countries.size}件、統計 ${rankings.length}系列、未収録指標 ${missing}件。`),
    el('p',{},`首都 ${coverage.countryFields.capitals}件、言語 ${coverage.countryFields.languages}件、民族 ${coverage.countryFields.ethnicGroups}件、宗教 ${coverage.countryFields.religions}件。`),
    el('p',{},'各項目の出典は国カード・統計表に表示します。一部の国別資料は原資料の英語表記です。')));
  route();
}
window.addEventListener('hashchange',route);
document.querySelector('#settings-open').onclick=()=>{
  settingsStatus.textContent='';
  dialog.showModal();
};
document.querySelector('#retry-cache').onclick=()=>offline();
document.querySelector('#backup').onclick=()=>{
  const url=URL.createObjectURL(new Blob([JSON.stringify(state.current(),null,2)],{type:'application/json'}));
  const link=el('a',{href:url,download:`geography-history-${new Date().toISOString().slice(0,10)}.json`});
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
};
document.querySelector('#restore').addEventListener('change',async event=>{
  const input=event.currentTarget;
  const file=input.files[0];
  input.value='';
  if (!file) return;
  try {
    const next=parseBackup(await file.text());
    if (!window.confirm(`履歴${Object.keys(next.records).length}件で現在の履歴を上書きしますか？`)) return;
    state.replace(next);
    settingsStatus.textContent='学習履歴を復元しました。';
    route();
  } catch (error) {
    settingsStatus.textContent=`復元できませんでした。 ${error.message}`;
  }
});
document.querySelector('#reset-history').onclick=()=>{
  if (!window.confirm('この端末の学習履歴を削除しますか？')) return;
  try {
    state.replace(emptyHistory());
    settingsStatus.textContent='学習履歴を初期化しました。';
    route();
  } catch {
    settingsStatus.textContent='学習履歴の初期化に失敗しました。';
  }
};
init().catch(error=>{
  target.replaceChildren(panel(el('h1',{},'資料を読み込めません'),
    el('p',{},error.message),el('button',{onclick:()=>location.reload()},'再読み込み')));
});
