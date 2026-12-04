/* 前端逻辑冒烟测试：用最小 DOM 桩执行 app.js 的所有视图与表单，捕获引用错误。
 *
 * 用法（项目根目录）：
 *   node --check static/app.js && node tools/frontend_smoke.js
 */
const fs = require('fs');
const vm = require('vm');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const code = fs.readFileSync(path.join(ROOT, 'static', 'app.js'), 'utf8');

function fakeEl() {
  const el = {
    innerHTML: '', textContent: '', value: '', checked: false, hidden: false,
    dataset: {}, files: [], style: {}, children: [], id: '', className: '',
    classList: { toggle() {}, add() {}, remove() {}, contains() { return false; } },
    addEventListener() {}, removeEventListener() {}, appendChild() {}, remove() {},
    click() {}, focus() {}, requestSubmit() {}, setAttribute() {}, getAttribute() { return null; },
    querySelector() { return fakeEl(); }, querySelectorAll() { return []; },
    closest() { return null; },
  };
  Object.defineProperty(el, 'firstElementChild', { get: () => fakeEl() });
  return el;
}

const DATA = {
  '/api/health': { status: 'ok', app: 'miaoju-petcare', version: '1.1.2' },
  '/api/auth/status': { initialized: true, authenticated: true, username: '奶糖妈' },
  '/api/pets': [
    { id: 1, name: '奶糖', species: '猫', breed: '英短蓝猫', gender: '母', birthday: '2023-05-01',
      weight: 4.35, photo: '', note: '', archived: 0, created_at: '2026-01-01 10:00:00',
      age_text: '3 岁 7 个月', stats: { foods: 2, supplies: 1, health: 3, logs: 5 },
      next_deworm: '2026-12-17', next_vaccine: '2027-03-01', last_log_date: '2026-12-02' },
  ],
  '/api/settings': { notify_enabled: '1', bark_url: '', webhook_url: '', webhook_method: 'POST',
    remind_advance_days: '7', expiry_warn_days: '30', food_runout_days: '7', auto_backup: '1',
    backup_keep: '14', lookup_api: '', currency: '¥' },
  '/api/alerts': [
    { level: 'warn', category: 'food_expiry', title: '渴望 六种鱼 即将到期', detail: '还剩 12 天',
      date: '2026-12-14', pet_id: 1, pet_name: '奶糖', ref_type: 'food', ref_id: 1, dedupe_key: 'x' },
    { level: 'danger', category: 'supply_stock', title: '猫砂 已用完', detail: '库存已用完',
      date: '2026-12-02', pet_id: 1, pet_name: '奶糖', ref_type: 'supply', ref_id: 1, dedupe_key: 'y' },
  ],
  '/api/daily?limit=6': [
    { id: 1, pet_id: 1, type: 'bath', date: '2026-12-01', title: '洗澡', detail: '用了新沐浴露',
      value: null, product: '', status: '正常', note: '', photo: '', created_at: '', pet_name: '奶糖' },
  ],
  '/api/foods': [
    { id: 1, pet_id: 1, category: '主粮', brand: '渴望', name: '六种鱼', spec: '1.8kg', barcode: '6900000000011',
      price: 398, purchase_date: '2026-12-01', channel: '京东', production_date: '2026-11-01',
      shelf_life_days: 90, expiry_date: '2027-01-30', opened_date: '2026-12-02', days_after_open: 30,
      quantity: 1200, unit: 'g', daily_consumption: 60, image: '', note: '', created_at: '',
      effective_expiry: '2027-01-01', days_left: 30, expiry_status: 'expiring', stock_status: 'ok',
      est_days_left: 20, run_out_date: '2026-12-22', is_opened: true, pet_name: '奶糖' },
  ],
  '/api/health-records': [
    { id: 1, pet_id: 1, type: 'deworm_internal', brand: '拜耳', product_name: '拜宠清', dosage: '半粒',
      date: '2026-11-17', cycle_days: 30, next_date: '', remind_days: 7, cost: 80, note: '',
      attachment: '', created_at: '', computed_next_date: '2026-12-17', days_until_next: 15,
      due_status: 'ok', pet_name: '奶糖' },
  ],
  '/api/supplies': [
    { id: 1, pet_id: 1, category: '药品', brand: '大宠爱', name: '体外驱虫滴剂', spec: '0.5ml x 3',
      price: 150, purchase_date: '2026-12-01', production_date: '2026-06-01', expiry_date: '2027-06-01',
      quantity: 2, unit: '支', low_stock: 3, image: '', note: '', created_at: '',
      days_left: 181, expiry_status: 'ok', stock_status: 'low', pet_name: '奶糖' },
  ],
  '/api/daily?limit=200': [
    { id: 1, pet_id: 1, type: 'weight', date: '2026-12-02', title: '称体重', detail: '',
      value: 4.35, product: '', status: '正常', note: '', photo: '', created_at: '', pet_name: '奶糖' },
  ],
  '/api/events': [
    { date: '2026-12-02', kind: 'daily_bath', title: '洗澡', subtitle: '', pet_id: 1, pet_name: '奶糖',
      ref_type: 'daily', ref_id: 1, level: 'info' },
    { date: '2026-12-17', kind: 'health_next', title: '体内驱虫提醒', subtitle: '拜宠清', pet_id: 1,
      pet_name: '奶糖', ref_type: 'health', ref_id: 1, level: 'warn' },
  ],
  '/api/reminders': [
    { id: 1, pet_id: 1, title: '买猫砂', type: 'custom', remind_at: '2026-12-05', repeat_days: 30,
      channel: 'default', enabled: 1, note: '', last_sent: '', created_at: '', days_until: 3, pet_name: '奶糖' },
  ],
  '/api/stats/summary': {
    range: { start: '2026-12-01', end: '2026-12-31', days: 31 },
    total_spend: 628, food_spend: 398, supply_spend: 150, health_spend: 80, daily_avg: 20.3,
    counts: { pets: 1, foods: 1, supplies: 1, health: 1, logs: 2 },
    food_by_category: [{ category: '主粮', amount: 398, count: 1 }],
    supply_by_category: [{ category: '药品', amount: 150, count: 1 }],
    top_brands: [{ brand: '渴望', amount: 398 }],
    monthly: [{ month: '2026-12', food: 398, supply: 150, health: 80, total: 628 }],
  },
  '/api/stats/weight': {
    pets: [{ id: 1, name: '奶糖', weight: 4.35, photo: '' }],
    points: [{ id: 1, pet_id: 1, pet_name: '奶糖', date: '2026-12-02', value: 4.35 },
      { id: 2, pet_id: 1, pet_name: '奶糖', date: '2026-12-09', value: 4.4 }],
  },
  '/api/backup/snapshots': [
    { name: 'manual-20261202-113451.db', size: 20480, created_at: '2026-12-02 11:34:51', mtime: 1 },
  ],
};

const document = {
  querySelector: () => fakeEl(),
  querySelectorAll: () => [],
  createElement: () => fakeEl(),
  addEventListener() {},
  body: { classList: { add() {}, remove() {} } },
  documentElement: fakeEl(),
};
const window = { addEventListener() {}, scrollTo() {}, innerWidth: 1200 };
const location = { hash: '#/dashboard', replace() {} };

const context = {
  console,
  document,
  window,
  location,
  setTimeout: () => 0,
  clearTimeout: () => {},
  FormData: class { append() {} },
  fetch: (url) => {
    const full = String(url);
    const base = full.split('?')[0];
    let data = DATA[full];
    if (data === undefined) data = DATA[base];
    if (data === undefined && base === '/api/daily') data = DATA['/api/daily?limit=200'];
    if (data === undefined) data = [];
    return Promise.resolve({ ok: true, status: 200, json: async () => data });
  },
};
context.globalThis = context;

vm.createContext(context);
vm.runInContext(code, context, { filename: 'app.js' });

const checks = [
  ['viewDashboard', []],
  ['viewPets', []],
  ['viewPetDetail', [1]],
  ['viewFoods', []],
  ['viewHealth', []],
  ['viewSupplies', []],
  ['viewDaily', []],
  ['viewCalendar', []],
  ['viewStats', []],
  ['viewSettings', []],
  ['authScreen', []],
  ['petForm', [null]],
  ['foodForm', [null, { brand: '渴望', name: '六种鱼' }]],
  ['healthForm', [null, 'deworm_internal']],
  ['supplyForm', [null]],
  ['dailyForm', [null, 'bath']],
  ['reminderForm', [null]],
  ['openLookup', []],
  ['openQuickAdd', []],
  ['openMoreMenu', []],
];

(async () => {
  let failures = 0;
  for (const [name, args] of checks) {
    try {
      const result = context[name](...args);
      const html = result && typeof result.then === 'function' ? await result : result;
      const text = typeof html === 'string' ? html : '';
      if (name.startsWith('view') && text.length < 50) {
        throw new Error(`输出过短: ${text.length}`);
      }
      console.log(`OK   ${name}${text ? ` (${text.length} chars)` : ''}`);
    } catch (err) {
      failures += 1;
      console.log(`FAIL ${name}: ${err.message}`);
    }
  }
  console.log(failures ? `FRONTEND_SMOKE_FAILED (${failures})` : 'FRONTEND_SMOKE_PASSED');
  process.exit(failures ? 1 : 0);
})();
