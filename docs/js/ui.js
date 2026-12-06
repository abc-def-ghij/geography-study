export function el(tag, args = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(args)) {
    if (value === undefined || value === null || value === false) continue;
    if (key === 'className') node.className = value;
    else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else if (key in node && !key.startsWith('aria')) node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.flat().filter(child=>child !== null && child !== undefined));
  return node;
}
export const normalize = text => String(text ?? '').normalize('NFKC').toLocaleLowerCase('ja').trim();
export const panel = (...children) => el('section',{className:'panel'},...children);
export function field(name,input) {
  input.setAttribute('aria-label',name);
  return el('label',{className:'field'},name,input);
}
export const select = (options, value) => {
  const node = el('select',{},Object.entries(options).map(([key,label])=>el('option',{value:key},label)));
  node.value = value ?? node.options[0]?.value;
  return node;
};
export const button = (text, action, attrs={}) => el('button',{type:'button',onclick:action,...attrs},text);
export const countryLink = (c,text=c.nameJa) => el('a',{href:`#map/${c.countryId}`},text);
export const statsLink = (r,text=`${r.itemNameJa}・${r.metric}`) => el('a',{href:`#stats/${r.datasetId}`},text);
export const number = value => Number(value).toLocaleString('ja-JP',{maximumFractionDigits:8});
export const unknown = () => el('span',{className:'muted'},'未取得・未確認');
export const flags = {
  A:'公表値',E:'推計',I:'補完推計',X:'外部組織の数値',F:'予測',P:'暫定',D:'原表の3項目から計算',
};

export function citations(ids, sources) {
  const list = [...new Set(ids ?? [])].map(id=>sources.get(id)).filter(Boolean);
  if (!list.length) return null;
  const wrapper = el('small',{},'出典 ');
  list.forEach((source,index)=>{
    if (index) wrapper.append(' ／ ');
    wrapper.append(el('a',{href:source.url,target:'_blank',rel:'noopener noreferrer',
      title:`${source.title} · 取得 ${source.retrievedAt} · ${source.license}`},source.publisher));
  });
  return wrapper;
}

export function details(title,...children) {
  return el('details',{},el('summary',{},title),children);
}
