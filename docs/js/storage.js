const KEY = 'geography-study.history';
export const DAY = 86400000;
const SCHEMA = 1;
export const emptyHistory = () => ({schemaVersion: SCHEMA, records: Object.create(null)});

function date(value) {
  return typeof value === 'string' && Number.isFinite(Date.parse(value)) &&
    new Date(value).toISOString() === value;
}

export function parseBackup(json) {
  const history = JSON.parse(json);
  if (!history || history.schemaVersion !== SCHEMA || !history.records ||
      typeof history.records !== 'object' || Array.isArray(history.records)) {
    throw new Error('学習履歴の形式またはバージョンが異なります。');
  }
  const result = emptyHistory();
  for (const [key, record] of Object.entries(history.records)) {
    const counts = ['answers', 'correct', 'wrong', 'streak'];
    if (!record || !/^(capital|position|feature|stat):[A-Za-z0-9_.:\-]+$/.test(key) ||
        record.knowledgeId !== key || record.schemaVersion !== SCHEMA ||
        !counts.every(name => Number.isSafeInteger(record[name]) && record[name] >= 0) ||
        record.answers !== record.correct + record.wrong || record.answers === 0 ||
        record.streak > record.correct || typeof record.needsReview !== 'boolean' ||
        !date(record.lastAt) || !date(record.dueAt) || record.dueAt < record.lastAt ||
        (record.needsReview && (!date(record.lastWrongAt) || record.lastWrongAt > record.lastAt)) ||
        (record.lastWrongAt !== null && (!date(record.lastWrongAt) || record.lastWrongAt > record.lastAt))) {
      throw new Error('履歴に無効な項目があります。');
    }
    result.records[key] = {
      knowledgeId: key, schemaVersion: SCHEMA,
      answers: record.answers, correct: record.correct, wrong: record.wrong, streak: record.streak,
      lastAt: record.lastAt, dueAt: record.dueAt, lastWrongAt: record.lastWrongAt,
      needsReview: record.needsReview,
    };
  }
  return result;
}

export function openHistory(report) {
  let history = emptyHistory();
  let readFailed = false;
  try {
    const saved = localStorage.getItem(KEY);
    if (saved !== null) history = parseBackup(saved);
  } catch {
    readFailed = true;
    report('既存の学習履歴を読み込めません。バックアップから復元するまで、今回の学習は一時保存です。');
  }

  function replace(next) {
    localStorage.setItem(KEY, JSON.stringify(next));
    history = next;
    readFailed = false;
    report('');
  }

  function persist() {
    if (readFailed) return;
    try {
      replace(history);
    } catch {
      report('端末に学習履歴を保存できません。設定から履歴を書き出せます。');
    }
  }

  return {current: () => history, replace, persist};
}

export function recordAnswer(history, knowledgeId, correct, now = Date.now()) {
  const records = history.records;
  const old = records[knowledgeId] ?? {answers:0, correct:0, wrong:0, streak:0, lastWrongAt:null, needsReview:false};
  const lastAt = new Date(now).toISOString();
  const next = {...old, knowledgeId, lastAt, schemaVersion: SCHEMA};
  next.answers++;
  if (correct) {
    next.correct++;
    const pending = old.needsReview && now < Date.parse(old.lastWrongAt) + DAY;
    next.needsReview = pending;
    next.streak = pending ? 0 : old.streak + 1;
    next.dueAt = pending ? old.dueAt : new Date(now + [1,3,7,14,30][Math.min(next.streak - 1, 4)] * DAY).toISOString();
  } else {
    next.wrong++;
    next.streak = 0;
    next.needsReview = true;
    next.lastWrongAt = lastAt;
    next.dueAt = new Date(now + DAY).toISOString();
  }
  records[knowledgeId] = next;
  return next;
}

export function isDue(record, now = Date.now()) {
  return record && Date.parse(record.dueAt) <= now;
}
