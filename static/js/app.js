const $ = id => document.getElementById(id), KEY = 'aprender';
let state = {}, current = 0, busy = false;
try { state = JSON.parse(localStorage.getItem(KEY)) || {}; } catch {}
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch {} };
const el = (tag, text = '', cls = '') => Object.assign(document.createElement(tag), {textContent: text, className: cls});
const show = id => {
  ['home', 'work', 'dash'].forEach(s => $(s).hidden = s !== id);
  $('reset').hidden = id === 'home';
};
const startWorkUI = () => {
  $('work-art').replaceChildren($('bars-template').content.cloneNode(true));
};
const finishWorkUI = () => {
  $('work-art').replaceChildren();
  $('timeline').querySelectorAll('.ap-spin').forEach(spinner => spinner.remove());
};
const appendStep = detail => {
  $('timeline').querySelectorAll('.ap-spin').forEach(spinner => spinner.remove());
  const item = el('li', detail);
  item.append(el('div', '', 'ap-spin'));
  item.lastChild.setAttribute('aria-hidden', 'true');
  $('timeline').append(item);
};
const updateProgress = () => {
  const done = state.done || {};
  let total = 0, completed = 0;
  state.plan.weeks.forEach((week, i) => {
    week.tasks.forEach((_, j) => { total++; if (done[`${i}-${j}`]) completed++; });
    week.resources.forEach((_, j) => { total++; if (done[`v-${i}-${j}`]) completed++; });
  });
  const percent = total ? Math.round(100 * completed / total) : 0;
  const bar = document.querySelector('.ap-progress');
  bar.setAttribute('aria-valuenow', String(percent));
  bar.firstElementChild.style.width = percent + '%';
};
const popCheck = box => {
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  box.classList.remove('is-popping');
  void box.offsetWidth;
  box.classList.add('is-popping');
  box.addEventListener('animationend', () => box.classList.remove('is-popping'), {once: true});
};
const comparePlans = (before, after, fromWeek) => {
  const changes = [];
  const fields = ['theme', 'objective', 'hours', 'tasks', 'practice', 'why', 'resources'];
  const value = (week, field) => {
    if (field === 'resources') {
      return (week[field] || []).map(r => [r.id, r.title, r.source, r.minutes, r.url]);
    }
    return week[field];
  };
  const describe = (v, field) => {
    if (field === 'resources') return v.map(r => `${r[1]} (${r[3]} min, ${r[0]})`).join('; ') || '—';
    if (Array.isArray(v)) return v.join('; ') || '—';
    return String(v ?? '—');
  };
  for (let i = fromWeek - 1; i < after.weeks.length; i++) {
    const oldWeek = before.weeks[i], newWeek = after.weeks[i];
    if (!oldWeek || !newWeek) continue;
    for (const field of fields) {
      const oldValue = value(oldWeek, field), newValue = value(newWeek, field);
      if (JSON.stringify(oldValue) !== JSON.stringify(newValue)) {
        changes.push(`Week ${i + 1} · ${field}: ${describe(oldValue, field)} → ${describe(newValue, field)}`);
      }
    }
  }
  return changes;
};
const getCookie = name => {
  const v = document.cookie.match('(?:^|; )' + name.replace(/([\.$?*|{}\(\)\[\]\\\/\+^])/g, '\\$1') + '=([^;]*)');
  return v ? decodeURIComponent(v[1]) : '';
};
const jsonHeaders = () => ({
  'Content-Type': 'application/json',
  'X-CSRFToken': getCookie('csrftoken'),
});

async function run(url, body, goal) {
  if (busy) return;
  busy = true; $('reset').disabled = true; $('error').hidden = true; $('timeline').replaceChildren(); show('work');
  startWorkUI();
  try {
    const res = await fetch(url, {
      method: 'POST',
      headers: jsonHeaders(),
      credentials: 'same-origin',
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      let message = 'Unable to build your plan. Please try again.';
      try {
        const contentType = res.headers.get('content-type') || '';
        if (contentType.includes('text/event-stream')) {
          const event = (await res.text()).split('\n\n')[0];
          message = JSON.parse(event.slice(6)).error || message;
        } else {
          message = (await res.json()).error || message;
        }
      } catch {}
      throw new Error(message);
    }
    const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
    let buf = '', plan;
    for (;;) {
      const {value, done} = await reader.read();
      if (done) break;
      const parts = (buf += value).split('\n\n');
      buf = parts.pop();
      for (const part of parts) {
        const msg = JSON.parse(part.slice(6));
        if (msg.error) throw new Error(msg.error);
        if (msg.plan) plan = msg.plan; else appendStep(msg.detail);
      }
    }
    if (!plan) throw new Error('Connection lost. Please retry.');
    const from = body.from_week || 1;
    const changeSummary = body.from_week && state.plan ? comparePlans(state.plan, plan, from) : [];
    state = {goal, plan, changeSummary, done: Object.fromEntries(Object.entries(state.done || {}).filter(([k]) => {
      const match = /^(?:v-)?(\d+)-\d+$/.exec(k);
      return body.from_week && match && Number(match[1]) < from - 1;
    }))};
    current = from - 1; save(); render();
  } catch (e) {
    $('error').textContent = e.message; $('error').hidden = false;
    show(state.plan ? 'dash' : 'home');
  } finally { finishWorkUI(); busy = false; $('reset').disabled = false; }
}

function render() {
  show('dash');
  const {goal, plan} = state, done = state.done ||= {}, w = plan.weeks[current];
  $('title').textContent = `${goal.skill}: ${goal.level}, ${goal.hours} hours a week`;
  updateProgress();
  $('weeks').replaceChildren(...plan.weeks.map((x, i) => {
    const b = el('button', `Week ${i + 1}: ${x.theme}`, `week-button ${i === current ? 'active' : ''}`);
    b.onclick = () => { current = i; render(); };
    return b;
  }));
  const tasks = w.tasks.map((t, j) => {
    const id = `${current}-${j}`, label = el('label', '', 'flex gap-2 ap-check-row'), box = el('input');
    box.type = 'checkbox'; box.checked = !!done[id];
    box.onchange = () => { done[id] = box.checked; save(); updateProgress(); popCheck(box); };
    label.append(box, el('span', t));
    return label;
  });
  const links = w.resources.map((r, j) => {
    const row = el('div', '', 'ap-resource ap-check-row');
    const a = el('a', `${r.title} (${r.source}, ${r.minutes} min)`, 'block text-primary underline');
    a.href = r.url; a.target = '_blank'; a.rel = 'noopener';
    const id = `v-${current}-${j}`, label = el('label'), box = el('input');
    box.type = 'checkbox'; box.checked = !!done[id];
    box.setAttribute('aria-label', `Done: ${r.title}`);
    box.onchange = () => { done[id] = box.checked; save(); updateProgress(); popCheck(box); };
    label.append(box, el('span', 'Done'));
    row.append(a, label);
    return row;
  });
  $('week').replaceChildren(el('h3', w.theme, 'text-xl font-semibold'), el('p', `${w.objective} (${w.hours} hrs)`, 'text-muted'),
    ...tasks, ...links, el('p', w.why), el('p', 'Practice: ' + w.practice, 'bg-accentTint rounded-lg p-3'));
  const changes = state.changeSummary || [];
  $('change-summary').hidden = changes.length === 0;
  $('changes').replaceChildren(...changes.map(c => el('li', c)));
}

$('form').onsubmit = e => {
  e.preventDefault();
  const g = Object.fromEntries(new FormData(e.target));
  g.hours = +g.hours; g.weeks = +g.weeks;
  run('/api/plan', g, g);
};
$('adjust').onsubmit = e => {
  e.preventDefault();
  const f = new FormData(e.target);
  run('/api/replan', {goal: state.goal, plan: state.plan, from_week: current + 1, feedback: `${f.get('kind')}. ${f.get('notes')}`}, state.goal);
};
$('form').elements.hours.oninput = e => { $('hv').value = e.target.value; };
$('reset').onclick = () => {
  if (busy || !confirm('Delete your saved plan and progress?')) return;
  state = {}; save(); current = 0; $('error').hidden = true; show('home'); };
if (state.plan) render();
