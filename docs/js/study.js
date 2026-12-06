import {createMap} from './map.js';
import {candidates,categories,createSession,formats,prioritize,shuffle} from './quiz.js';
import {isDue,recordAnswer} from './storage.js';
import {button,citations,countryLink,el,field,number,panel,select,statsLink} from './ui.js';

const policies = {
  priority:'苦手優先',unseen:'未学習',random:'ランダム',due:'復習期限到来',wrong:'間違いのみ',
};

export function renderStudy(target,model,historyStore,review=false) {
  const {questions}=model;
  const knowledge=new Set(questions.map(q=>q.knowledgeId));
  const records=historyStore.current().records;
  const region=select({'':'全世界',...model.regionNames},'');
  const category=select({'':'全分野',...categories},'');
  const mode=select(review?{all:'全形式',...formats}:formats,review?'all':'four');
  const limit=select({'10':'10問','20':'20問','50':'50問',all:'無制限'},'10');
  const priority=select(policies,review?'due':'priority');
  const available=el('p',{className:'muted','aria-live':'polite'});
  const summary=el('div');
  const sessionArea=el('div');
  const start=button('学習を始める',begin,{className:'primary'});
  const controls=panel(el('div',{className:'filters'},field('地域',region),field('分野',category),
    field('出題形式',mode),field('問題数',limit),field('優先度',priority)),available,start);
  target.append(el('h1',{},review?'復習':'暗記'),summary,controls,sessionArea);

  function updateSummary() {
    if (!review) return;
    const current=[...knowledge].map(id=>records[id]).filter(Boolean);
    const needed=current.filter(i=>i.needsReview).length;
    const due=current.filter(i=>isDue(i)).length;
    const mastered=current.filter(i=>i.streak>=4).length;
    const archived=Object.keys(records).filter(id=>!knowledge.has(id)).length;
    summary.replaceChildren(panel(el('dl',{className:'filters'},
      [['要復習',needed],['期限到来',due],['未学習',knowledge.size-current.length],['習得目安（4回連続正解）',mastered]]
        .map(([label,count])=>el('div',{},el('dt',{},label),el('dd',{},`${count}件`)))),
      archived ? el('p',{className:'muted'},`現在の資料にない知識の履歴 ${archived}件も保存されています。`) : null,
      el('div',{className:'controls'},
        button('期限到来を選ぶ',()=>pickPriority('due')),
        button('間違いのみを選ぶ',()=>pickPriority('wrong')))));
  }

  function pickPriority(value) {
    priority.value=value;
    updateAvailable();
    mode.focus();
  }

  function eligible() {
    const pool = mode.value==='all' ? [...new Map(questions
      .filter(q=>(!region.value || q.region===region.value) && (!category.value || q.category===category.value))
      .sort((a,b)=>Number(a.modes.includes('gap'))-Number(b.modes.includes('gap')))
      .map(q=>[q.knowledgeId,q])).values()] : candidates(questions,mode.value,region.value,category.value);
    return prioritize(pool,records,priority.value);
  }

  function updateAvailable() {
    const count=eligible().length;
    available.textContent=count ? `出題可能 ${count}問` : 'この条件に該当する問題がありません。';
    start.disabled=!count;
  }

  function begin() {
    const session=createSession(eligible(),Number(limit.value)||0,mode.value);
    if (!session.size) return;
    controls.hidden=true;
    summary.hidden=true;
    const status=el('p',{className:'muted'});
    const stop=button('学習を終了',end);
    const questionArea=el('div');
    sessionArea.replaceChildren(el('div',{className:'controls'},status,stop),questionArea);

    function end() {
      sessionArea.replaceChildren(el('p',{role:'status'},`${session.answered()}回回答しました。`));
      controls.hidden=false;
      summary.hidden=false;
      updateSummary();
      updateAvailable();
      priority.focus();
    }

    function advance() {
      const current=session.next();
      if (!current) {
        end();
        return;
      }
      status.textContent=current.retry ? `回答 ${current.number} · 再出題` : `回答 ${current.number} · 基本 ${session.size}問`;
      questionArea.replaceChildren();
      const format=session.mode==='all'
        ? current.question.modes.includes('four') ? 'four' : current.question.modes[0]
        : session.mode;
      showQuestion(questionArea,current.question,format,model,advance,correct=>{
        recordAnswer(historyStore.current(),current.question.knowledgeId,correct);
        historyStore.persist();
        session.grade(correct);
      });
    }
    advance();
  }

  for (const input of [mode,region,category,limit,priority]) input.addEventListener('change',updateAvailable);
  updateSummary();
  updateAvailable();
}

function rankingRecap(ranking, entry, model) {
  return el('p',{},entry ? `${entry.rank}位 · ${number(entry.value)} ${ranking.unit}（${ranking.year}年） ` :
    `${ranking.year}年 · ${ranking.unit} `,statsLink(ranking,'統計表を見る'));
}

function showQuestion(target,q,mode,model,next,save) {
  const mapMode = mode==='name-map' || mode==='capital-map';
  const country=model.countries.get(q.countryId);
  const prompt=mode==='name-map' ? `${country.nameJa}を地図から選んでください。`
    : mode==='capital-map' ? `首都が${q.capital}の国・地域を地図から選んでください。`
      : q.prompt;
  const heading=el('h2',{tabIndex:-1},prompt);
  const mapArea=el('div');
  const answerArea=el('div',{className:'answers'});
  const feedback=el('div',{className:'feedback','aria-live':'polite'});
  const hints=el('p',{className:'muted'},mapMode?'地図を拡大・移動して、国境内または補助マーカーを選択します。':'');
  target.append(panel(heading,mapArea,mapMode?hints:null,answerArea,feedback));
  heading.focus();
  let done=false;
  let map;
  if (q.map) {
    map=createMap(mapArea,model,{
      highlight:mapMode?undefined:q.countryId,
      region:mapMode?undefined:q.region,
      anonymous:true,
      onSelect:mapMode ? id=>grade(id===q.countryId) : undefined,
    });
  }

  function explanation() {
    const answer=Array.isArray(q.answer)
      ? q.answer.map(code=>model.countries.get(code).nameJa).join(' → ')
      : mapMode ? country.nameJa : mode==='gap' ? `${q.answer}位` : q.answer;
    const fact=country?.facts?.[0];
    return [el('p',{},el('strong',{},`正解 ${answer}`)),
      q.ranking ? rankingRecap(q.ranking,q.entry,model) : null,
      citations(q.sourceIds,model.sources),
      country && q.map ? el('p',{},countryLink(country,'国カードを見る'),fact ? ` · ${fact.category} ${fact.text}` : '',
        fact ? citations(fact.sourceIds,model.sources) : null) : null];
  }

  function grade(correct) {
    if (done) return;
    done=true;
    save(correct);
    if (mapMode) {
      map.select(q.countryId);
      map.focus(q.countryId);
    }
    answerArea.replaceChildren();
    const advance=button('次へ',next,{className:'primary'});
    feedback.replaceChildren(el('p',{},correct?'正解':'要復習'),...explanation().filter(Boolean),advance);
    advance.focus();
  }

  if (mapMode) {
    answerArea.append(button('わからない',()=>grade(false)));
    return;
  }
  if (mode==='card') {
    answerArea.append(button('カードをめくる',()=>{
      feedback.replaceChildren(...explanation().filter(Boolean));
      const remembered=button('覚えた',()=>grade(true),{className:'primary'});
      answerArea.replaceChildren(remembered,button('覚えていない',()=>grade(false)));
      remembered.focus();
    },{className:'primary'}));
    return;
  }
  if (mode==='order') {
    let order=shuffle(q.answer);
    if (order.every((item,index)=>item===q.answer[index])) order=[...order.slice(1),order[0]];
    const list=el('ol',{className:'order full'});
    answerArea.append(list,button('採点',()=>grade(order.every((item,index)=>item===q.answer[index])),
      {className:'primary'}));
    function swap(index,delta) {
      [order[index],order[index+delta]]=[order[index+delta],order[index]];
      refresh(list);
      const row=list.children[index+delta];
      const same=row.querySelector(delta===-1?'button:first-of-type':'button:last-of-type');
      (same.disabled ? row.querySelector('button:not(:disabled)') : same).focus();
    }
    function refresh(list) {
      list.replaceChildren(...order.map((id,index)=>{
        const name=model.countries.get(id).nameJa;
        return el('li',{},name,
          button('↑',()=>swap(index,-1),{'aria-label':`${name}を上へ`,disabled:index===0}),
          button('↓',()=>swap(index,1),{'aria-label':`${name}を下へ`,disabled:index===order.length-1}));
      }));
    }
    refresh(list);
    return;
  }
  if (mode==='gap') {
    const table=el('table',{},el('thead',{},el('tr',{},el('th',{scope:'col'},'順位'),
      el('th',{scope:'col'},'国・地域'),el('th',{scope:'col'},q.ranking.unit))),
    el('tbody',{},[...q.ranking.entries.filter(e=>e.rank<=5 && e.countryId!==q.countryId),q.entry].map(e=>
      el('tr',{},el('td',{},e.countryId===q.countryId?'？':String(e.rank)),
        el('td',{},model.countries.get(e.countryId).nameJa),
        el('td',{},e.countryId===q.countryId?'——':number(e.value))))));
    mapArea.append(table);
  }
  const regionOptions=q.alternatives.slice(0,12);
  const choices=shuffle([q.answer,...shuffle(regionOptions).slice(0,3)]);
  for (const choice of choices) {
    answerArea.append(button(mode==='gap'?`${choice}位`:choice,()=>grade(choice===q.answer)));
  }
}
