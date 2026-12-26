const $ = id => document.getElementById(id), KEY = 'aprender';
let state = {}, current = 0, busy = false;
try { state = JSON.parse(localStorage.getItem(KEY)) || {}; } catch {}
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch {} };
const el = (tag, text = '', cls = '') => Object.assign(document.createElement(tag), {textContent: text, className: cls});
const show = id => {
  ['home', 'work', 'dash'].forEach(s => $(s).hidden = s !== id);
  $('reset').hidden = id === 'home';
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
        if (msg.plan) plan = msg.plan; else $('timeline').append(el('li', msg.detail));
      }
    }
    if (!plan) throw new Error('Connection lost. Please retry.');
    const from = body.from_week || 1;
    state = {goal, plan, done: Object.fromEntries(Object.entries(state.done || {}).filter(([k]) => body.from_week && +k.split('-')[0] < from - 1))};
    current = from - 1; save(); render();
  } catch (e) {
    $('error').textContent = e.message; $('error').hidden = false;
    show(state.plan ? 'dash' : 'home');
  } finally { busy = false; $('reset').disabled = false; }
}

function render() {
  show('dash');
  const {goal, plan} = state, done = state.done ||= {}, w = plan.weeks[current];
  $('title').textContent = `${goal.skill}: ${goal.level}, ${goal.hours} hours a week`;
  const total = plan.weeks.reduce((n, x) => n + x.tasks.length, 0);
  $('bar').value = total ? 100 * Object.values(done).filter(Boolean).length / total : 0;
  $('weeks').replaceChildren(...plan.weeks.map((x, i) => {
    const b = el('button', `Week ${i + 1}: ${x.theme}`, `week-button ${i === current ? 'active' : ''}`);
    b.onclick = () => { current = i; render(); };
    return b;
  }));
  const tasks = w.tasks.map((t, j) => {
    const id = `${current}-${j}`, label = el('label', '', 'flex gap-2'), box = el('input');
    box.type = 'checkbox'; box.checked = !!done[id];
    box.onchange = () => { done[id] = box.checked; save(); render(); };
    label.append(box, el('span', t));
    return label;
  });
  const links = w.resources.map(r => {
    const a = el('a', `${r.title} (${r.source}, ${r.minutes} min)`, 'block text-primary underline');
    a.href = r.url; a.target = '_blank'; a.rel = 'noopener';
    return a;
  });
  $('week').replaceChildren(el('h3', w.theme, 'text-xl font-semibold'), el('p', `${w.objective} (${w.hours} hrs)`, 'text-muted'),
    ...tasks, ...links, el('p', w.why), el('p', 'Practice: ' + w.practice, 'bg-accentTint rounded-lg p-3'));
  $('changes').replaceChildren(...(plan.changes || []).map(c => el('li', c)));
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
