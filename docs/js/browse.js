import {createMap} from './map.js';
import {categories} from './quiz.js';
import {el,panel,field,select,button,countryLink,statsLink,citations,details,number,unknown,normalize,flags} from './ui.js';

const statuses = {member:'国連加盟国',observer:'国連オブザーバー',region:'学習対象地域'};
const collator = new Intl.Collator('ja');
const categoryList = Object.fromEntries(Object.entries(categories).filter(([key])=>key!=='places'));

function caption(model, id) {
  return citations([id],model.sources);
}

function datum(item, model, demographic = false) {
  const undatedShare = demographic && !item.year && /[%％]/u.test(item.name);
  return el('div',{},item.name,item.year && !String(item.name).includes(String(item.year)) ? `（${item.year}年）` : '',
    undatedShare ? el('small',{className:'muted'},'（割合の調査年は未確認）') : null,
    item.note ? el('p',{className:'muted'},item.note) : null,el('br'),citations(item.sourceIds,model.sources));
}

function countryCard(c,model) {
  const ranks = model.reverse.get(c.countryId) ?? [];
  const content = el('dl');
  function row(name,value) {
    content.append(el('dt',{},name),el('dd',{},value ?? unknown()));
  }
  row('別名',c.aliases.length ? c.aliases.join(' ／ ') : unknown());
  row('地域',`${model.regionNames[c.regionId] ?? c.regionId} · ${statuses[c.status]}`);
  if (c.politicalNote) row('地位・境界',el('p',{},c.politicalNote,' ',caption(model,c.capitalNoteSource ?? c.sourceId)));
  row('首都',c.capitals?.map(item=>el('div',{},item.nameJa,
    item.nameEn && item.nameEn!==item.nameJa && !item.role ? `（${item.nameEn}）` : '',
    item.role ? `（${item.role}）` : '',el('br'),caption(model,item.sourceId))));
  if (c.capitalNote) row('首都について',el('p',{},c.capitalNote,' ',caption(model,c.capitalNoteSource)));
  row('公用語・主要言語',c.languages?.map(item=>datum(item,model,true)));
  row('民族構成',c.ethnicGroups?.map(item=>datum(item,model,true)) ??
    (c.ethnicityGap ? datum(c.ethnicityGap,model) : null));
  if (c.ethnicityNote) row('民族について確認できた情報',datum(c.ethnicityNote,model));
  row('宗教構成',c.religions?.map(item=>datum(item,model,true)));
  for (const f of c.facts ?? []) row(f.category,datum({...f,name:f.text},model));
  const industry = c.industries?.map(i=>el('li',{},el('strong',{},i.category),datum(i,model)));
  const card = panel(el('h2',{tabIndex:-1},c.nameJa),el('p',{className:'muted'},c.nameEn,' · ',c.countryId,' ',caption(model,c.sourceId)),
    content, el('h3',{},'主要産業と貿易'),industry ? el('ul',{},industry) : unknown(),
    el('h3',{},'収録表で上位の統計'),
    ranks.length ? el('ul',{},ranks.map(({ranking,entry})=>el('li',{},
      statsLink(ranking),` · ${entry.rank}位 · ${number(entry.value)} ${ranking.unit}（${ranking.year}年）`)))
      : el('p',{className:'muted'},'収録ランキングに該当なし'));
  card.id='country-card';
  return card;
}

export function renderMap(target, model, id) {
  const search = el('input',{type:'search',placeholder:'国名・別名・首都',autocomplete:'off'});
  const region = select({'':'世界全体',...model.regionNames},model.countries.get(id)?.regionId ?? '');
  const results = el('div',{className:'results'});
  const mapContainer = el('div');
  const card = el('div');
  const geography = panel(el('div',{className:'filters'},field('国・首都を検索',search),field('表示地域',region)),
    mapContainer,details('国・地域の一覧',results),
    el('p',{className:'muted'},'自然地球（Natural Earth）の既定の実効支配境界を使用。係争地の地位や国境には複数の見解があります。'),
    caption(model,'ne'));
  const list = geography.querySelector('details');
  target.append(el('h1',{},'世界地図'),geography,card);
  let selected = model.countries.get(id)?.countryId;
  let map;

  function selectCountry(countryId, scroll = false) {
    const selectedCountry = model.countries.get(countryId);
    if (!selectedCountry) return;
    selected=countryId;
    history.replaceState(null,'',`#map/${countryId}`);
    map.select(countryId);
    map.focus(countryId);
    card.replaceChildren(countryCard(selectedCountry,model));
    if (scroll) {
      card.querySelector('h2').focus({preventScroll:true});
      card.scrollIntoView({block:'start',behavior:'instant'});
    }
  }

  function renderGeometry() {
    mapContainer.replaceChildren();
    map = createMap(mapContainer,model,{
      onSelect:countryID=>selectCountry(countryID,true),highlight:selected,region:region.value,
    });
  }

  function updateResults() {
    const words=normalize(search.value).split(/\s+/).filter(Boolean);
    const matches = [...model.countries.values()].filter(c=>{
      const found = normalize([c.nameJa,c.nameEn,c.countryId,...c.aliases,
        ...(c.capitals ?? []).flatMap(i=>[i.nameJa,i.nameEn])].join(' '));
      return words.every(word=>found.includes(word)) && (words.length || !region.value || c.regionId===region.value);
    }).sort((a,b)=>collator.compare(a.nameJa,b.nameJa));
    results.replaceChildren(...(matches.length ? matches.map(c=>button(
      `${c.nameJa}${words.length && c.capitals ? ` · ${c.capitals[0].nameJa}` : ''}`,()=>selectCountry(c.countryId,true)))
      : [el('p',{},'一致する国・地域がありません。')]));
  }
  search.addEventListener('input',()=>{
    if (search.value.trim()) list.open=true;
    updateResults();
  });
  region.addEventListener('change',()=>{
    selected=undefined;
    history.replaceState(null,'','#map');
    card.replaceChildren();
    renderGeometry();
    updateResults();
  });
  renderGeometry();
  updateResults();
  if (selected) card.replaceChildren(countryCard(model.countries.get(selected),model));
}

export function renderStats(target, model, id) {
  const byId = model.rankingsById;
  const current = byId.get(id);
  const search = el('input',{type:'search',placeholder:'例：豚、小麦、GDP、輸入'});
  const category = select({'':'全分野',...categoryList},current?.category ?? '');
  const item = select({});
  const metric = select({});
  const limit = select({'3':'上位3','5':'上位5','10':'上位10'},'10');
  const hideCountry = el('input',{type:'checkbox'});
  const hideValue = el('input',{type:'checkbox'});
  const output = el('div');
  const unavailable = el('div');
  const scope = panel(el('div',{className:'filters'},field('品目・指標検索',search),
    field('分野',category),field('品目',item),field('指標',metric)),
    el('div',{className:'controls'},field('表示順位',limit),el('label',{},hideCountry,' 国名を隠す'),
      el('label',{},hideValue,' 値を隠す')));
  target.append(el('h1',{},'統計ランキング'),scope,output,unavailable);

  function match(row) {
    const query = normalize(search.value);
    const text = normalize([categoryList[row.category],row.itemNameJa,row.metric,row.definition,row.unit].join(' '));
    return (!category.value || category.value===row.category) &&
      query.split(/\s+/).every(term=>text.includes(term));
  }

  function options(control, data, value) {
    control.replaceChildren(...data.map(([key,label])=>el('option',{value:key},label)));
    if (data.some(([key])=>key===value)) control.value=value;
    control.disabled=!data.length;
  }

  function group(row) {
    return row.itemId ?? `unavailable-${row.itemNameJa}`;
  }

  function refresh(preferredItem=item.value, preferredMetric=metric.value) {
    const groups=new Map();
    for (const row of model.coverage.indicators.filter(match)) {
      if (!groups.has(group(row))) groups.set(group(row),row.itemNameJa);
    }
    options(item,[...groups].sort((a,b)=>collator.compare(a[1],b[1])),preferredItem);
    refreshMetrics(preferredMetric);
  }

  function refreshMetrics(preferredMetric) {
    const selected = model.coverage.indicators.filter(row=>group(row)===item.value && match(row));
    const distinct = new Map();
    for (const row of selected) distinct.set(row.datasetId ?? `missing-${row.metric}`,row);
    const keys = [...distinct].sort(([,a],[,b])=>Number(b.status==='verified')-Number(a.status==='verified'));
    const label = row => `${row.metric ?? '指標調査'}${row.year ? `（${row.year}年${row.status==='partial'?'・一部':''}）` : '（未取得）'}`;
    options(metric,keys.map(([key,row])=>{
      const text=label(row);
      const dataset=byId.get(key);
      const duplicate=keys.filter(([,other])=>label(other)===text).length>1;
      const publisher=model.sources.get(dataset?.sourceIds[0])?.publisher;
      return [key,duplicate && dataset ? `${text} · ${publisher ?? dataset.unit}` : text];
    }),preferredMetric);
    const gaps=selected.filter(row=>row.status==='unavailable');
    unavailable.replaceChildren(...(gaps.length ? [panel(details('この品目の未収録指標',
      el('ul',{},gaps.map(row=>el('li',{},`${row.metric ?? row.itemNameJa} · ${row.reason}`)))))] : []));
    draw();
  }

  function draw() {
    const r = byId.get(metric.value);
    history.replaceState(null,'',r ? `#stats/${r.datasetId}` : '#stats');
    if (!r) {
      output.replaceChildren(panel(el('p',{},item.value ? 'この指標は未取得です。' : '一致する品目・指標がありません。')));
      return;
    }
    const rows = r.entries.slice(0,Number(limit.value));
    const ths = ['順位','国・地域',hideValue.checked ? '値' : `値（${r.unit}）`];
    if (r.worldTotal !== null) ths.push('世界シェア');
    const table = el('table',{},
      el('thead',{},el('tr',{},ths.map((text,index)=>el('th',{scope:'col',className:index>=2?'numeric':null},text)))),
      el('tbody',{},rows.map(e=>el('tr',{},el('td',{},String(e.rank)),
        el('td',{},hideCountry.checked ? '——' : countryLink(model.countries.get(e.countryId))),
        el('td',{className:'numeric'},hideValue.checked ? '——' : number(e.value),
          !hideValue.checked && flags[e.flag] && e.flag!=='A' ? el('small',{title:flags[e.flag]},` ${e.flag}`) : null),
        r.worldTotal !== null ? el('td',{className:'numeric'},hideValue.checked ? '——' : `${number(Math.round(e.share*100)/100)}%`) : null))));
    const limits = r.quizExclusionReason ?? (r.basis==='UN Comtrade annual' ? '原表に収録された報告国を比較。' : null);
    output.replaceChildren(panel(el('h2',{},`${r.itemNameJa} · ${r.metric}`),el('p',{},`${r.year}年 · ${r.unit}`),
      limits ? el('p',{className:'muted'},limits) : null,table,
      el('p',{},r.definition),el('p',{className:'muted'},r.coverageNote),
      r.worldTotal===null ? null : el('p',{className:'muted'},`原表の世界計 ${number(r.worldTotal)} ${r.unit}`),
      details('集計条件と出典',el('p',{},`${r.classificationVersion ?? r.basis} · ${r.tableOrIndicatorCode ?? r.datasetId}`),
        el('p',{},'A 公表値 ／ E 推計 ／ I 補完推計 ／ X 外部組織の数値 ／ F 予測'),
        citations(r.sourceIds,model.sources))));
  }
  search.addEventListener('input',()=>refresh());
  category.addEventListener('change',()=>refresh('',''));
  item.addEventListener('change',()=>refreshMetrics(''));
  for (const input of [metric,limit,hideCountry,hideValue]) input.addEventListener('change',draw);
  refresh(current?.itemId,current?.datasetId);
}
