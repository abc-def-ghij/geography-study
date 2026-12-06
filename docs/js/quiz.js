import {isDue} from './storage.js';

export const categories = {
  agriculture:'農業', livestock:'畜産', fisheries:'水産', forestry:'林業',
  mining:'鉱業', industry:'工業', energy:'エネルギー', population:'人口',
  society:'社会', economy:'経済', trade:'貿易', places:'国名・首都',
};
export const formats = {
  four:'四択', card:'フラッシュカード', 'map-name':'地図から国名',
  'name-map':'国名から地図', 'capital-map':'首都から地図',
  feature:'特徴から国名', gap:'ランキング穴埋め', order:'順位並べ替え',
};

export function shuffle(items, random = Math.random) {
  const result = [...items];
  for (let i = result.length - 1; i > 0; i--) {
    const j = Math.floor(random() * (i + 1));
    [result[i],result[j]] = [result[j],result[i]];
  }
  return result;
}

const answerKey = text => text.normalize('NFKC').toLowerCase().replace(/[\p{P}\s]/gu, '');
const signature = value => String(value).replace('+','');

export function buildQuestions(countries, rankings, features) {
  const mapped = new Set(features.map(feature => feature.id));
  const places = [...countries.values()].filter(country => mapped.has(country.countryId));
  const caps = places.filter(place => place.capitalQuiz && place.capitals?.length === 1);
  const capitalCount = new Map();
  for (const c of places) {
    for (const capital of c.capitals ?? []) {
      for (const name of new Set([capital.nameJa,capital.nameEn].filter(Boolean).map(answerKey))) {
        capitalCount.set(name,(capitalCount.get(name) ?? 0) + 1);
      }
    }
  }
  const questions = [];
  function placeQuestion(country, spec) {
    questions.push({countryId: country.countryId, region:country.regionId, category:'places', map:true, ...spec});
  }
  function alternatives(country, pool, name) {
    const correct = answerKey(name(country));
    const used = new Set([correct]);
    return [...pool.filter(p => p.regionId === country.regionId), ...pool]
      .map(name).filter(text => {
        const key = answerKey(text);
        if (used.has(key)) return false;
        used.add(key);
        return true;
      });
  }
  for (const country of places) {
    const id = country.countryId;
    const lesson=country.facts?.find(item=>item.quizClue);
    if (lesson) {
      placeQuestion(country,{
        knowledgeId:`feature:${lesson.factId}`, modes:['feature','four','card'],
        prompt:`${lesson.text} 色が付いている国・地域はどこですか？`,
        answer:country.nameJa,alternatives:alternatives(country,places,p=>p.nameJa),sourceIds:lesson.sourceIds,
      });
    }
    placeQuestion(country,{
      knowledgeId:`position:${id}`, modes:['four','card','map-name','name-map'],
      prompt:'色が付いている国・地域はどこですか？', answer:country.nameJa,
      alternatives:alternatives(country,places,p=>p.nameJa), sourceIds:[country.sourceId],
    });
  }
  for (const country of caps) {
    const capital = country.capitals[0];
    placeQuestion(country,{
      knowledgeId:`capital:${country.countryId}`, modes:[
        'four','card',...(capitalCount.get(answerKey(capital.nameJa))===1 &&
                         capitalCount.get(answerKey(capital.nameEn))===1 ? ['capital-map'] : []),
      ],
      prompt:`${country.nameJa}の首都はどこですか？`, answer:capital.nameJa,
      alternatives:alternatives(country,caps,p=>p.capitals[0].nameJa),
      capital:capital.nameJa, sourceIds:[capital.sourceId],
    });
  }
  for (const ranking of rankings) {
    if (!ranking.rankQuiz) continue;
    const {datasetId,itemNameJa,metric,category,sourceIds,year,entries,boundaryTie} = ranking;
    const scope = ranking.basis==='UN Comtrade annual' ? '、報告国を比較' : '';
    const heading = `${itemNameJa}・${metric}（${year}年${scope}）`;
    const unique = entries.filter(e => entries.filter(x=>x.rank===e.rank).length===1 &&
      !(boundaryTie && e.rank===entries.at(-1).rank));
    for (const entry of unique) {
      const country = countries.get(entry.countryId);
      const alternatives = entries.filter(e=>e.rank!==entry.rank).map(e=>String(e.rank));
      if (new Set(alternatives).size >= 3) {
        questions.push({
          knowledgeId:`stat:${datasetId}:${entry.countryId}:${year}:${entry.rank}:${signature(entry.value)}`,
          modes:['gap'], prompt:`${heading}で、${country.nameJa}は何位ですか？`,
          category, region:country.regionId, countryId:entry.countryId,
          answer:String(entry.rank), alternatives:[...new Set(alternatives)],
          ranking, entry, sourceIds,
        });
      }
    }
    const top = entries.slice(0,4);
    if (top.length===4 && top.every(e=>unique.includes(e))) {
      questions.push({
        knowledgeId:`stat:${datasetId}:${top.map(e=>e.countryId).join('.')}:${year}:${top.map(e=>signature(e.value)).join(':')}`,
        modes:['order'], prompt:`${heading}の上位4か国・地域を値の大きい順に並べてください。`,
        category, region:null, answer:top.map(e=>e.countryId), ranking, sourceIds,
      });
    }
    const first = unique.find(entry=>entry.rank===1);
    if (first && places.some(p=>p.countryId===first.countryId)) {
      const country = countries.get(first.countryId);
      questions.push({
        knowledgeId:`stat:${datasetId}:${first.countryId}:${year}:1:${signature(first.value)}`,
        modes:['feature'], prompt:`${heading}の1位は、色が付いているどの国・地域ですか？`,
        countryId:first.countryId, region:country.regionId, map:true, category, answer:country.nameJa,
        alternatives:alternatives(country,places,p=>p.nameJa), ranking, entry:first, sourceIds,
      });
    }
  }
  return questions;
}

export function candidates(questions, mode, region, category) {
  return questions.filter(q=>q.modes.includes(mode) && (!region || q.region===region) &&
    (!category || category===q.category));
}

export function prioritize(questions, records, policy, now = Date.now()) {
  const randomized = shuffle(questions);
  if (policy === 'random') return randomized;
  if (policy === 'unseen') return randomized.filter(q=>!records[q.knowledgeId]);
  if (policy === 'due') return randomized.filter(q=>isDue(records[q.knowledgeId],now))
    .sort((a,b)=>records[a.knowledgeId].dueAt.localeCompare(records[b.knowledgeId].dueAt));
  if (policy === 'wrong') return randomized.filter(q=>records[q.knowledgeId]?.needsReview);
  function score(q) {
    const record = records[q.knowledgeId];
    if (!record) return 1;
    return (isDue(record,now) ? 8 : 0) + (record.needsReview ? 4 : 0) + Math.min(2,record.wrong / record.answers);
  }
  return randomized.sort((a,b)=>score(b)-score(a));
}

export function createSession(questions, limit, mode) {
  const base = limit ? questions.slice(0,limit) : [...questions];
  const retries = [];
  let cursor = 0;
  let answered = 0;
  let current;
  return {
    size:base.length,
    next() {
      if (retries.length && (retries[0].after<=answered || cursor>=base.length)) {
        current={question:retries.shift().question,retry:true};
      } else if (cursor<base.length) {
        current={question:base[cursor++],retry:false};
      } else return null;
      return {...current, number:answered+1};
    },
    grade(correct) {
      answered++;
      if (!correct && !current.retry) retries.push({question:current.question, after:answered+3});
    },
    answered:()=>answered, mode,
  };
}
