// Offline UI logic tests using Node's built-in test runner.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const source = fs.readFileSync(path.join(__dirname, '../../static/js/app.js'), 'utf8');
function context() {
  const elements = new Map();
  const document = {
    cookie: '',
    getElementById(id) {
      if (!elements.has(id)) elements.set(id, {
        hidden: false, disabled: false, elements: {hours: {}},
        content: {cloneNode: () => ({})},
        replaceChildren() {}, querySelectorAll: () => [],
      });
      return elements.get(id);
    },
  };
  const ctx = vm.createContext({
    document, localStorage: {getItem: () => null, setItem() {}},
    fetch: async () => ({ok: false, headers: {get: () => 'application/json'},
      json: async () => ({error: 'Unavailable'})}),
  });
  vm.runInContext(source, ctx);
  return ctx;
}
const week = theme => ({theme, objective: 'Learn', hours: 2, tasks: ['Read'],
  practice: 'Try', why: 'Reason', resources: []});
const plain = value => JSON.parse(JSON.stringify(value));

test('comparison includes only actual changes from the requested week', () => {
  const ctx = context();
  ctx.before = {weeks: [week('First'), week('Second')]};
  ctx.after = plain(ctx.before);
  ctx.after.weeks[0].theme = 'Ignored locked week';
  ctx.after.weeks[1].tasks = ['Practice slowly'];
  const changes = plain(vm.runInContext('comparePlans(before, after, 2)', ctx));
  assert.deepEqual(changes, ['Week 2 · tasks: Read → Practice slowly']);
  ctx.after = plain(ctx.before);
  assert.deepEqual(plain(vm.runInContext('comparePlans(before, after, 2)', ctx)), []);
});

test('failed replan keeps the saved plan and ticks', async () => {
  const ctx = context();
  ctx.initial = {goal: {}, plan: {weeks: [week('First'), week('Second')]}, done: {'0-0': true}};
  vm.runInContext('state = initial', ctx);
  const before = JSON.stringify(ctx.initial);
  await vm.runInContext("run('/api/replan', {from_week: 2}, {})", ctx);
  assert.equal(vm.runInContext('JSON.stringify(state)', ctx), before);
  assert.equal(ctx.document.getElementById('error').textContent, 'Unavailable');
});
