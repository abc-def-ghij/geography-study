const NS = 'http://www.w3.org/2000/svg';
const WORLD = [0, 0, 1000, 500];

function svgElement(tag, attrs) {
  const element = document.createElementNS(NS, tag);
  for (const [key, value] of Object.entries(attrs)) element.setAttribute(key, value);
  return element;
}

export function createMap(container, model, {highlight, onSelect, anonymous = false, region} = {}) {
  const shell = document.createElement('div');
  shell.className = 'map-shell';
  const svg = svgElement('svg', {
    viewBox: WORLD.join(' '),
    'aria-label': onSelect ? '操作可能な世界地図' : '世界地図',
    role: onSelect ? 'group' : 'img',
  });
  shell.append(svg);
  const tools = document.createElement('div');
  tools.className = 'controls map-tools';
  container.append(shell, tools);
  let box = [...WORLD];
  let initial = [...WORLD];

  function setBox(next) {
    const [x, y, w, h] = next;
    box = [Math.min(1000 - w, Math.max(0, x)), Math.min(500 - h, Math.max(0, y)), w, h];
    svg.setAttribute('viewBox', box.join(' '));
    const scale = w / 1000;
    for (const marker of markers) marker.setAttribute('r', Math.max(.14, 4.8 * scale));
  }

  function focus(id) {
    const feature = model.features.find(item => item.id === id);
    if (!feature) return;
    const [cx, cy] = feature.center;
    const w = Math.min(1000, Math.max(29, feature.extent[0] * 1.45, feature.extent[1] * 2.75));
    setBox([cx - w / 2, cy - w / 4, w, w / 2]);
  }

  let drag = null;
  const pointers = new Map();
  let gesture = null;
  let moved = false;
  const markers = [];
  const countries = model.countries;
  let chosen = highlight;

  function draw(target, inset = false) {
    const dots = [];
    for (const feature of model.features) {
      const active = feature.id === chosen;
      const selectable = !inset && onSelect && countries.has(feature.id);
      const path = svgElement('path', {d: feature.d, class: active ? 'chosen' : ''});
      const marker = feature.small ? svgElement('circle', {
        cx: feature.center[0], cy: feature.center[1], r: 4.8, class: active ? 'chosen' : '',
      }) : null;
      target.append(path);
      if (marker) {
        dots.push(marker);
        if (!inset) markers.push(marker);
      }
      if (!inset) marks.set(feature.id, [path, marker].filter(Boolean));
      if (!selectable) continue;
      const button = marker ?? path;
      for (const element of [path, marker].filter(Boolean)) {
        element.classList.add('clickable');
        element.addEventListener('click', () => { if (!moved) onSelect(feature.id); });
      }
      button.setAttribute('role', 'button');
      button.setAttribute('tabindex', '0');
      button.setAttribute('aria-label', anonymous ? `地図上の候補 ${++candidate}` : countries.get(feature.id).nameJa);
      button.addEventListener('keydown', event => {
        if (event.key !== ' ' && event.key !== 'Enter') return;
        event.preventDefault();
        onSelect(feature.id);
      });
    }
    target.append(...dots);
  }

  const marks = new Map();
  let candidate = 0;
  draw(svg);
  const inset = svgElement('svg', {viewBox: WORLD.join(' '), class: 'inset', 'aria-hidden': 'true'});
  shell.append(inset);

  function select(id) {
    for (const element of marks.get(chosen) ?? []) element.classList.remove('chosen');
    chosen = id;
    for (const element of marks.get(chosen) ?? []) element.classList.add('chosen');
    inset.replaceChildren();
    if (chosen) draw(inset, true);
    inset.hidden = !chosen;
  }
  select(highlight);
  if (region) setBox(model.regions[region] ?? WORLD);
  if (highlight) focus(highlight);
  initial = [...box];

  function zoom(factor, px = .5, py = .5) {
    const [x,y,w,h] = box;
    const width = Math.min(1000, Math.max(12, w * factor));
    setBox([x + (w - width) * px, y + (h - width / 2) * py, width, width / 2]);
  }

  function fractions(x, y) {
    const r = svg.getBoundingClientRect();
    return [(x - r.left) / r.width, (y - r.top) / r.height];
  }

  svg.addEventListener('wheel', event => {
    event.preventDefault();
    zoom(event.deltaY > 0 ? 1.25 : .8, ...fractions(event.clientX, event.clientY));
  }, {passive: false});

  function span() {
    const [a,b] = pointers.values();
    return {distance: Math.hypot(a.x - b.x, a.y - b.y), x: (a.x + b.x) / 2, y: (a.y + b.y) / 2};
  }

  svg.addEventListener('pointerdown', event => {
    if (event.button !== 0 || pointers.size === 2) return;
    const point = {x: event.clientX, y: event.clientY};
    pointers.set(event.pointerId, point);
    if (pointers.size === 1) {
      moved = false;
      drag = {...point, box: [...box]};
    } else {
      gesture = span();
      moved = true;
    }
    event.target.setPointerCapture?.(event.pointerId);
  });
  svg.addEventListener('pointermove', event => {
    if (!pointers.has(event.pointerId)) return;
    pointers.set(event.pointerId, {x: event.clientX, y: event.clientY});
    if (pointers.size === 2) {
      const next = span();
      const r = svg.getBoundingClientRect();
      setBox([box[0] + (gesture.x - next.x) * box[2] / r.width,
        box[1] + (gesture.y - next.y) * box[3] / r.height, box[2], box[3]]);
      if (next.distance > 0 && gesture.distance > 0) zoom(gesture.distance / next.distance, ...fractions(next.x, next.y));
      gesture = next;
      return;
    }
    if (!drag) return;
    const dx = event.clientX - drag.x;
    const dy = event.clientY - drag.y;
    if (Math.hypot(dx, dy) > 5) moved = true;
    if (!moved) return;
    const rect = svg.getBoundingClientRect();
    const [x,y,w,h] = drag.box;
    setBox([x - dx * w / rect.width, y - dy * h / rect.height, w, h]);
  });
  for (const name of ['pointerup', 'pointercancel', 'lostpointercapture']) {
    svg.addEventListener(name, event => {
      if (!pointers.delete(event.pointerId)) return;
      if (gesture) {
        const point = pointers.values().next().value;
        drag = point ? {...point, box: [...box]} : null;
        gesture = null;
      } else if (!pointers.size) drag = null;
    });
  }

  function control(text, action, label = text) {
    const button = document.createElement('button');
    button.textContent = text;
    button.setAttribute('aria-label', label);
    button.onclick = action;
    tools.append(button);
  }
  control('＋', () => zoom(.66), '拡大');
  control('−', () => zoom(1.5), '縮小');
  control('世界全体', () => setBox(WORLD));
  control('表示を戻す', () => setBox(initial));
  return {focus, select};
}
