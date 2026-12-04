'use strict';

/* ================= 常量字典 ================= */
const FOOD_CATEGORIES = ['主粮', '罐头', '零食', '冻干', '营养品', '其他'];
const SUPPLY_CATEGORIES = ['药品', '营养品', '清洁用品', '日用品', '其他'];
const HEALTH_TYPES = [
  ['deworm_internal', '体内驱虫'],
  ['deworm_external', '体外驱虫'],
  ['vaccine', '疫苗'],
  ['visit', '就诊'],
  ['exam', '检查'],
  ['illness', '疾病'],
  ['medication', '用药'],
  ['other', '其他'],
];
const HEALTH_LABEL = Object.fromEntries(HEALTH_TYPES);
const DAILY_TYPES = [
  ['bath', '洗澡'],
  ['brush', '梳毛'],
  ['nail', '剪指甲'],
  ['ear', '清洁耳朵'],
  ['litter', '清理猫砂盆'],
  ['weight', '体重'],
  ['food', '饮食'],
  ['poop', '排便'],
  ['mood', '精神'],
  ['abnormal', '异常'],
  ['other', '其他'],
];
const DAILY_LABEL = Object.fromEntries(DAILY_TYPES);
const STATUS_CLASS = { 正常: 'ok', 一般: 'warn', 异常: 'danger', 好转: 'info' };

/* ================= 基础工具 ================= */
const STATE = {
  version: '1.1.2',
  auth: { initialized: true, authenticated: false, username: '' },
  pets: [],
  settings: {},
  alerts: [],
  foods: [],
  supplies: [],
  health: [],
  daily: [],
  calendar: new Date(),
  calendarEvents: [],
  foodFilter: { category: '', status: '' },
  foodQuery: '',
  supplyFilter: { category: '', status: '' },
  healthType: '',
  dailyType: '',
  statsRange: null,
  weightPet: '',
  mount: null,
};

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

const icon = (name) => `<svg class="icon" aria-hidden="true"><use href="#i-${name}"></use></svg>`;
const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (ch) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[ch]));

const pad = (n) => String(n).padStart(2, '0');
const iso = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const todayISO = () => iso(new Date());
const fmtDay = (s) => (s ? `${Number(s.slice(5, 7))}月${Number(s.slice(8, 10))}日` : '—');
const fmtFull = (s) => (s ? `${s.slice(0, 4)}-${s.slice(5, 7)}-${s.slice(8, 10)}` : '—');

function money(value) {
  const n = Number(value || 0);
  return n.toLocaleString('zh-CN', { minimumFractionDigits: 0, maximumFractionDigits: 2 });
}

function bytes(size) {
  if (!size) return '0 KB';
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / 1024 / 1024).toFixed(2)} MB`;
}

function weekdayCN(d) {
  return ['周日', '周一', '周二', '周三', '周四', '周五', '周六'][d.getDay()];
}

function daysLabel(days) {
  if (days === null || days === undefined) return '';
  if (days < 0) return `已过期 ${Math.abs(days)} 天`;
  if (days === 0) return '今天到期';
  return `还剩 ${days} 天`;
}

async function api(path, { method = 'GET', body, form } = {}) {
  const options = { method, headers: {} };
  if (form) {
    options.body = form;
  } else if (body !== undefined) {
    options.headers['Content-Type'] = 'application/json';
    options.body = JSON.stringify(body);
  }
  const res = await fetch(path, options);
  if (!res.ok) {
    let message = res.statusText || '请求失败';
    try {
      const data = await res.json();
      if (data && data.detail) {
        message = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail);
      }
    } catch (err) { /* 忽略非 JSON 响应 */ }
    throw new Error(message);
  }
  if (res.status === 204) return null;
  return res.json();
}

async function refreshAuth() {
  STATE.auth = await api('/api/auth/status');
  return STATE.auth;
}

async function refreshVersion() {
  const data = await api('/api/health');
  if (!data || !data.version) return;
  STATE.version = data.version;
  document.querySelectorAll('[data-app-version]').forEach((node) => {
    node.textContent = `v${data.version}`;
  });
}

function toast(message, type = 'ok') {
  const root = $('#toast-root');
  const node = document.createElement('div');
  node.className = `toast ${type === 'error' ? 'error' : ''}`;
  node.textContent = message;
  root.appendChild(node);
  setTimeout(() => node.remove(), 3200);
}

/* ================= 弹窗 / 表单 ================= */
let modalCloseHandler = null;

function openModal({ title, body, footer = '', wide = false, onMount, onClose }) {
  const root = $('#modal-root');
  modalCloseHandler = onClose || null;
  root.innerHTML = `
    <div class="modal-backdrop">
      <div class="modal ${wide ? 'wide' : ''}" role="dialog" aria-modal="true">
        <div class="modal-head">
          <h2>${esc(title)}</h2>
          <button type="button" class="icon-btn" data-close aria-label="关闭">${icon('close')}</button>
        </div>
        <div class="modal-body">${body}</div>
        ${footer ? `<div class="modal-foot">${footer}</div>` : ''}
      </div>
    </div>`;
  const backdrop = root.firstElementChild;
  backdrop.addEventListener('click', (event) => {
    if (event.target === backdrop) closeModal();
  });
  $$('[data-close]', root).forEach((btn) => btn.addEventListener('click', () => closeModal()));
  document.body.classList.add('modal-open');
  if (onMount) onMount(root);
}

function closeModal() {
  const root = $('#modal-root');
  root.innerHTML = '';
  document.body.classList.remove('modal-open');
  const handler = modalCloseHandler;
  modalCloseHandler = null;
  if (handler) handler();
}

function confirmDialog(message, { title = '请确认', confirmText = '确认', danger = true } = {}) {
  return new Promise((resolve) => {
    let done = false;
    const finish = (value) => {
      if (done) return;
      done = true;
      resolve(value);
      closeModal();
    };
    openModal({
      title,
      body: `<p class="confirm-text">${esc(message)}</p>`,
      footer: `<button type="button" class="btn ghost" data-close>取消</button>
               <button type="button" class="btn ${danger ? 'danger' : ''}" id="confirm-yes">${esc(confirmText)}</button>`,
      onClose: () => { if (!done) { done = true; resolve(false); } },
      onMount(root) {
        $$('[data-close]', root).forEach((btn) => { btn.onclick = () => finish(false); });
        $('#confirm-yes', root).onclick = () => finish(true);
      },
    });
  });
}

function optionsHtml(options, value) {
  return (options || []).map((option) => {
    const val = Array.isArray(option) ? option[0] : option;
    const label = Array.isArray(option) ? option[1] : option;
    return `<option value="${esc(val)}" ${String(value ?? '') === String(val) ? 'selected' : ''}>${esc(label)}</option>`;
  }).join('');
}

function fieldHtml(field, values) {
  const value = values[field.name] ?? field.default ?? '';
  const span = field.span ? ` span-${field.span}` : '';
  const required = field.required ? '<i>*</i>' : '';
  let control = '';
  if (field.type === 'select') {
    control = `<select name="${field.name}">${optionsHtml(field.options, value)}</select>`;
  } else if (field.type === 'textarea') {
    control = `<textarea name="${field.name}" rows="${field.rows || 3}" placeholder="${esc(field.placeholder || '')}">${esc(value)}</textarea>`;
  } else if (field.type === 'checkbox') {
    control = `<label class="switch"><input type="checkbox" name="${field.name}" ${value ? 'checked' : ''}><span></span></label>`;
  } else if (field.type === 'image') {
    control = `<div class="image-field">
        <div class="image-preview" data-preview>${value ? `<img src="${esc(value)}" alt="">` : ''}</div>
        <div class="image-actions">
          <input type="file" accept="image/*" data-upload hidden>
          <input type="hidden" name="${field.name}" value="${esc(value)}">
          <button type="button" class="btn small ghost" data-pick>${icon('camera')}选择图片</button>
          <button type="button" class="btn small ghost" data-clear ${value ? '' : 'hidden'}>移除</button>
        </div>
      </div>`;
  } else if (field.type === 'number') {
    control = `<input type="number" name="${field.name}" value="${esc(value)}" step="${field.step || 'any'}"
      ${field.min !== undefined ? `min="${field.min}"` : ''} ${field.max !== undefined ? `max="${field.max}"` : ''}
      placeholder="${esc(field.placeholder || '')}">`;
  } else if (field.type === 'date') {
    control = `<input type="date" name="${field.name}" value="${esc(value)}" ${field.allowFuture ? '' : `max="${todayISO()}"`}>`;
  } else {
    control = `<input type="text" name="${field.name}" value="${esc(value)}" placeholder="${esc(field.placeholder || '')}">`;
  }
  return `<label class="field${span}">
      <span class="field-label">${esc(field.label)}${required}</span>
      ${control}
      ${field.hint ? `<em class="field-hint">${esc(field.hint)}</em>` : ''}
    </label>`;
}

function bindImageFields(scope) {
  $$('.image-field', scope).forEach((box) => {
    const file = $('[data-upload]', box);
    const hidden = $('input[type=hidden]', box);
    const preview = $('[data-preview]', box);
    const clear = $('[data-clear]', box);
    $('[data-pick]', box).addEventListener('click', () => file.click());
    file.addEventListener('change', async () => {
      const picked = file.files[0];
      if (!picked) return;
      const form = new FormData();
      form.append('file', picked);
      try {
        const result = await api('/api/upload', { method: 'POST', form });
        hidden.value = result.url;
        preview.innerHTML = `<img src="${esc(result.url)}" alt="">`;
        if (clear) clear.hidden = false;
        toast('图片已上传');
      } catch (err) {
        toast(err.message || '图片上传失败', 'error');
      }
    });
    if (clear) {
      clear.addEventListener('click', () => {
        hidden.value = '';
        preview.innerHTML = '';
        clear.hidden = true;
      });
    }
  });
}

function collectForm(fields, form) {
  const data = {};
  for (const field of fields) {
    const input = form.querySelector(`[name="${field.name}"]`);
    if (!input) continue;
    if (field.type === 'checkbox') {
      data[field.name] = input.checked ? 1 : 0;
    } else if (field.type === 'number') {
      data[field.name] = input.value === '' ? null : Number(input.value);
    } else {
      data[field.name] = input.value.trim();
    }
    if (field.required && (data[field.name] === '' || data[field.name] === null)) {
      throw new Error(`请填写${field.label}`);
    }
  }
  return data;
}

function openForm({ title, fields, values = {}, submitLabel = '保存', onSubmit, wide = true, hint = '', onMount }) {
  const body = `${hint ? `<p class="form-hint">${esc(hint)}</p>` : ''}
    <form id="entity-form" class="form-grid" novalidate>
      ${fields.map((field) => fieldHtml(field, values)).join('')}
    </form>`;
  openModal({
    title,
    body,
    wide,
    footer: `<button type="button" class="btn ghost" data-close>取消</button>
             <button type="button" class="btn accent" id="form-submit">${esc(submitLabel)}</button>`,
    onMount(root) {
      const form = $('#entity-form', root);
      bindImageFields(form);
      if (onMount) onMount(form);
      form.addEventListener('submit', async (event) => {
        event.preventDefault();
        const button = $('#form-submit', root);
        button.disabled = true;
        try {
          await onSubmit(collectForm(fields, form));
          closeModal();
          toast('已保存');
        } catch (err) {
          toast(err.message || '保存失败', 'error');
        } finally {
          button.disabled = false;
        }
      });
      $('#form-submit', root).addEventListener('click', () => form.requestSubmit());
    },
  });
}

/* ================= 页面片段 ================= */
function pageHead(title, eyebrow, sub, actions = '') {
  return `<header class="page-head">
    <div>
      <p class="eyebrow">${esc(eyebrow)}</p>
      <h1>${esc(title)}</h1>
      ${sub ? `<p class="sub">${esc(sub)}</p>` : ''}
    </div>
    ${actions ? `<div class="head-actions">${actions}</div>` : ''}
  </header>`;
}

function emptyState(iconName, title, text, action = '') {
  return `<div class="empty">
    ${icon(iconName)}
    <h3>${esc(title)}</h3>
    <p>${esc(text)}</p>
    ${action}
  </div>`;
}

function petAvatar(pet, size = '') {
  return `<div class="avatar ${size}">${pet.photo ? `<img src="${esc(pet.photo)}" alt="${esc(pet.name)}">` : icon('paw')}</div>`;
}

function petOptions() {
  return [['', '家庭共用 / 不关联'], ...STATE.pets.map((pet) => [String(pet.id), pet.name])];
}

function petName(id) {
  const pet = STATE.pets.find((item) => item.id === Number(id));
  return pet ? pet.name : '';
}

function expiryBadge(item) {
  if (item.expiry_status === 'expired') {
    return `<span class="badge danger">已过期 ${Math.abs(item.days_left)} 天</span>`;
  }
  if (item.expiry_status === 'expiring') {
    return `<span class="badge warn">${daysLabel(item.days_left)}</span>`;
  }
  return '';
}

function stockBadge(item, food = false) {
  if (item.stock_status === 'empty') {
    return `<span class="badge danger">${food ? '已吃完' : '已用完'}</span>`;
  }
  if (item.stock_status === 'low') {
    return `<span class="badge warn">${food ? '快吃完了' : '库存不足'}</span>`;
  }
  return '';
}

/* ================= 首页 ================= */
async function viewDashboard() {
  const now = new Date();
  const start = iso(new Date(now.getFullYear(), now.getMonth(), 1));
  const end = iso(new Date(now.getFullYear(), now.getMonth() + 1, 0));
  const [alerts, stats, logs] = await Promise.all([
    api('/api/alerts'),
    api(`/api/stats/summary?start=${start}&end=${end}`),
    api('/api/daily?limit=6'),
  ]);
  STATE.alerts = alerts;

  const expiring = alerts.filter((a) => ['food_expiry', 'supply_expiry'].includes(a.category)).length;
  const lowStock = alerts.filter((a) => ['food_stock', 'supply_stock'].includes(a.category)).length;
  const todo = alerts.filter((a) => a.level !== 'info').length;
  const dateText = now.toLocaleDateString('zh-CN', { year: 'numeric', month: 'long', day: 'numeric', weekday: 'long' });

  const alertHtml = alerts.length ? alerts.slice(0, 6).map((alert) => `
    <div class="alert-item">
      <span class="alert-dot ${alert.level}"></span>
      <div class="alert-main">
        <strong>${esc(alert.title)}</strong>
        <span>${esc(alert.detail)}${alert.pet_name ? ` · ${esc(alert.pet_name)}` : ''}</span>
      </div>
      <span class="badge ${alert.level === 'danger' ? 'danger' : 'warn'}">${alert.date ? fmtDay(alert.date) : '今天'}</span>
    </div>`).join('') : `
    <div class="empty" style="padding:34px 14px">
      ${icon('check')}
      <h3>一切安好</h3>
      <p>目前没有临期或库存提醒</p>
    </div>`;

  const petHtml = STATE.pets.length ? STATE.pets.map((pet) => `
    <a class="pet-mini" href="#/pet/${pet.id}">
      ${petAvatar(pet)}
      <div class="info">
        <strong>${esc(pet.name)}</strong>
        <span>${esc([pet.breed, pet.age_text, pet.weight ? `${pet.weight}kg` : ''].filter(Boolean).join(' · ') || '还没有更多资料')}</span>
      </div>
      <span class="badge outline">${pet.stats.logs} 记录</span>
    </a>`).join('') : `
    <div class="empty" style="padding:24px 14px">
      <p style="margin-bottom:12px">还没有宠物档案</p>
      <button class="btn accent small" data-action="add-pet">${icon('plus')}添加第一只宠物</button>
    </div>`;

  const logHtml = logs.length ? logs.map((log) => {
    const d = log.date ? new Date(`${log.date}T00:00:00`) : new Date();
    return `<div class="log-item">
      <div class="log-date"><b>${pad(d.getDate())}</b><span>${d.getMonth() + 1}月</span></div>
      <div class="log-body">
        <strong>${esc(log.title || '日常记录')}${log.pet_name ? ` · ${esc(log.pet_name)}` : ''}</strong>
        <p>${esc(log.detail || log.note || log.product || '—')}</p>
      </div>
      <span class="badge ${log.status === '异常' ? 'danger' : 'outline'}">${esc(log.status || '正常')}</span>
    </div>`;
  }).join('') : `<p class="muted small" style="padding:16px 0">还没有日常记录，点上面的「记录日常」开始吧。</p>`;

  return `
  <section class="hero">
    <div>
      <p class="eyebrow">${esc(dateText)}</p>
      <h1>${STATE.pets.length ? '今天也要好好照顾毛孩子' : '欢迎来到喵居'}</h1>
      <p class="sub">${STATE.pets.length ? `${STATE.pets.length} 位家庭成员 · ${todo} 条待处理提醒` : '先添加一只宠物，开始记录它的日常吧'}</p>
    </div>
    <div class="hero-actions">
      <button class="btn" data-action="add-daily">${icon('plus')}<span>记录日常</span></button>
      <button class="btn ghost" data-action="quick-add">${icon('menu')}<span>快速添加</span></button>
    </div>
  </section>

  <div class="stat-grid">
    <div class="stat-card">
      <span class="label">本月开销</span>
      <span class="value">¥${money(stats.total_spend)}</span>
      <span class="foot">食品 ¥${money(stats.food_spend)} · 用品 ¥${money(stats.supply_spend)}</span>
    </div>
    <div class="stat-card ${expiring ? 'warn' : ''}">
      <span class="label">临期物品</span>
      <span class="value">${expiring}<small>件</small></span>
      <span class="foot">${stats.range.start.slice(5).replace('-', '/')} - ${stats.range.end.slice(5).replace('-', '/')}</span>
    </div>
    <div class="stat-card ${lowStock ? 'danger' : ''}">
      <span class="label">库存告急</span>
      <span class="value">${lowStock}<small>件</small></span>
      <span class="foot">食品与用品库存提醒</span>
    </div>
    <div class="stat-card">
      <span class="label">待办提醒</span>
      <span class="value">${todo}<small>条</small></span>
      <span class="foot">驱虫、疫苗、到期与自定义提醒</span>
    </div>
  </div>

  <div class="dash-grid">
    <section class="card">
      <div class="card-head">
        <h2>待办与提醒</h2>
        <a class="link" href="#/calendar">查看日历</a>
      </div>
      <div class="alert-list">${alertHtml}</div>
    </section>

    <section class="card">
      <div class="card-head">
        <h2>宠物速览</h2>
        <a class="link" href="#/pets">档案</a>
      </div>
      <div class="pet-mini-list">${petHtml}</div>
    </section>
  </div>

  <section class="card" style="margin-top:18px">
    <div class="card-head">
      <h2>最近日常</h2>
      <a class="link" href="#/daily">全部记录</a>
    </div>
    <div class="log-list">${logHtml}</div>
  </section>`;
}

/* ================= 宠物 ================= */
function petCard(pet) {
  return `<article class="pet-card">
    <div class="row">
      ${petAvatar(pet, 'lg')}
      <div style="min-width:0">
        <h3>${esc(pet.name)}</h3>
        <p class="meta">${esc([pet.species, pet.breed, pet.age_text].filter(Boolean).join(' · '))}</p>
        <p class="meta">${pet.stats.logs} 条日常 · ${pet.stats.health} 条健康记录</p>
      </div>
    </div>
    <div class="pet-stats">
      <div><b>${pet.weight ?? '—'}</b><span>体重 kg</span></div>
      <div><b>${pet.stats.foods}</b><span>食品</span></div>
      <div><b>${pet.next_deworm ? fmtDay(pet.next_deworm) : '—'}</b><span>下次驱虫</span></div>
    </div>
    <div class="card-actions" style="gap:6px">
      <a class="btn small ghost" href="#/pet/${pet.id}">查看</a>
      <button class="btn small ghost" data-action="edit-pet" data-id="${pet.id}">编辑</button>
      <button class="btn small ghost" data-action="delete-pet" data-id="${pet.id}">${icon('trash')}删除</button>
    </div>
  </article>`;
}

async function viewPets() {
  const pets = await api('/api/pets');
  STATE.pets = pets;
  return `${pageHead('宠物档案', 'PETS', `${pets.length} 位家庭成员，各自独立的健康与开销记录`,
    `<button class="btn accent" data-action="add-pet">${icon('plus')}添加宠物</button>`)}
    ${pets.length ? `<div class="pet-grid">${pets.map(petCard).join('')}</div>`
      : emptyState('paw', '还没有宠物档案', '添加第一只猫咪，开始记录它的饮食、健康与日常。',
        `<button class="btn accent" data-action="add-pet">${icon('plus')}添加宠物</button>`)}`;
}

async function viewPetDetail(petId) {
  const [pet, health, logs, weight] = await Promise.all([
    api(`/api/pets/${petId}`),
    api(`/api/health-records?pet_id=${petId}`),
    api(`/api/daily?pet_id=${petId}&limit=8`),
    api(`/api/stats/weight?pet_id=${petId}`),
  ]);

  const healthHtml = health.length ? health.slice(0, 8).map((record) => `
    <div class="tl-item health ${record.due_status === 'overdue' ? 'danger' : record.due_status === 'soon' ? 'warn' : ''}">
      <span class="tl-dot"><i></i></span>
      <div class="tl-head">
        <strong>${esc(HEALTH_LABEL[record.type] || '健康事件')}</strong>
        <span class="tl-time">${fmtFull(record.date)}</span>
        ${record.due_status === 'overdue' ? '<span class="badge danger">已逾期</span>' : ''}
        ${record.due_status === 'soon' ? `<span class="badge warn">${daysLabel(record.days_until_next)}</span>` : ''}
      </div>
      <div class="tl-body">${esc([record.brand, record.product_name, record.dosage].filter(Boolean).join(' · ') || '—')}${record.computed_next_date ? ` · 下次 ${fmtFull(record.computed_next_date)}` : ''}</div>
    </div>`).join('') : '<p class="muted small">还没有健康记录</p>';

  const logHtml = logs.length ? logs.map((log) => `
    <div class="log-item">
      <div class="log-date"><b>${log.date ? pad(Number(log.date.slice(8, 10))) : '—'}</b><span>${log.date ? `${Number(log.date.slice(5, 7))}月` : ''}</span></div>
      <div class="log-body">
        <strong>${esc(log.title || '日常记录')}</strong>
        <p>${esc(log.detail || log.note || log.product || '—')}</p>
      </div>
      <span class="badge ${log.status === '异常' ? 'danger' : 'outline'}">${esc(log.status || '正常')}</span>
    </div>`).join('') : '<p class="muted small">还没有日常记录</p>';

  const points = (weight.points || []).map((p) => ({ date: p.date, value: p.value }));

  return `${pageHead('宠物详情', 'PROFILE', pet.breed || pet.species || '', `
      <button class="btn ghost" data-action="edit-pet" data-id="${pet.id}">${icon('edit')}编辑档案</button>
      <button class="btn accent" data-action="add-daily" data-pet="${pet.id}">${icon('plus')}记录日常</button>
      <a class="btn ghost" href="#/pets">返回列表</a>`)}
    <section class="pet-hero">
      ${petAvatar(pet, 'lg')}
      <div style="min-width:0">
        <h1>${esc(pet.name)}</h1>
        <p class="meta">${esc([pet.species, pet.breed, pet.gender].filter(Boolean).join(' · ') || '—')}</p>
        <div class="facts">
          <div><span>年龄</span><b>${esc(pet.age_text || '—')}</b></div>
          <div><span>体重</span><b>${pet.weight ?? '—'} kg</b></div>
          <div><span>下次驱虫</span><b>${pet.next_deworm ? fmtDay(pet.next_deworm) : '—'}</b></div>
          <div><span>下次疫苗</span><b>${pet.next_vaccine ? fmtDay(pet.next_vaccine) : '—'}</b></div>
        </div>
      </div>
      <div class="spacer"></div>
    </section>
    <div class="dash-grid" style="margin-top:18px">
      <section class="card">
        <div class="card-head"><h2>体重趋势</h2><span class="badge outline">${points.length} 次记录</span></div>
        ${weightChart(points, '还没有体重记录，去「日常记录」里称一次体重吧')}
      </section>
      <section class="card">
        <div class="card-head"><h2>健康时间线</h2><a class="link" href="#/health">管理</a></div>
        <div class="timeline">${healthHtml}</div>
      </section>
    </div>
    <section class="card" style="margin-top:18px">
      <div class="card-head"><h2>最近日常</h2><a class="link" href="#/daily">全部</a></div>
      <div class="log-list">${logHtml}</div>
    </section>
    ${pet.note ? `<section class="card" style="margin-top:18px"><div class="card-head"><h2>备注</h2></div><p class="muted" style="white-space:pre-wrap">${esc(pet.note)}</p></section>` : ''}`;
}

/* ================= 食品 ================= */
function foodCard(item) {
  const qty = item.quantity === null || item.quantity === undefined ? '数量未填写' : `剩 ${item.quantity}${item.unit}`;
  const est = item.est_days_left !== null && item.est_days_left !== undefined
    ? `约 ${item.est_days_left} 天后吃完` : '';
  const pct = item.est_days_left !== null && item.est_days_left !== undefined
    ? Math.max(2, Math.min(100, (item.est_days_left / 30) * 100)) : null;
  const progressClass = item.stock_status === 'empty' ? 'empty' : item.stock_status === 'low' ? 'low' : '';
  return `<article class="food-card">
    <div class="food-thumb" ${item.image ? `style="background-image:url('${esc(item.image)}')"` : ''}>${item.image ? '' : icon('bowl')}</div>
    <div class="food-body">
      <div class="chips">
        <span class="badge soft">${esc(item.category)}</span>
        ${expiryBadge(item)}
        ${item.is_opened ? '<span class="badge outline">已开封</span>' : ''}
        ${stockBadge(item, true)}
      </div>
      <h3>${esc(item.brand)} ${esc(item.name)}</h3>
      <p class="meta">${esc(item.spec || '—')} · ${esc(item.pet_name || '家庭共用')}${item.price !== null ? ` · ¥${money(item.price)}` : ''}</p>
      ${pct !== null ? `<div class="progress-row"><div class="progress ${progressClass}"><i style="width:${pct}%"></i></div><span class="qty">${esc(qty)}</span></div>`
        : `<p class="meta" style="margin-top:8px">${esc(qty)}</p>`}
      <div class="food-foot">
        <span class="tiny">${item.effective_expiry ? `有效期至 ${fmtFull(item.effective_expiry)}` : '未填写有效期'}${est ? ` · ${est}` : ''}</span>
      </div>
      <div class="card-actions">
        <button data-action="open-food" data-id="${item.id}">开封</button>
        <button data-action="consume-food" data-id="${item.id}">消耗</button>
        <button data-action="edit-food" data-id="${item.id}">编辑</button>
        <button data-action="delete-food" data-id="${item.id}" class="danger-text">${icon('trash')}删除</button>
      </div>
    </div>
  </article>`;
}

function filteredFoods() {
  let items = [...STATE.foods];
  const { category, status } = STATE.foodFilter;
  if (category) items = items.filter((item) => item.category === category);
  if (status === 'expiring') items = items.filter((item) => ['expiring', 'expired'].includes(item.expiry_status));
  if (status === 'low') items = items.filter((item) => ['low', 'empty'].includes(item.stock_status));
  if (status === 'opened') items = items.filter((item) => item.is_opened);
  const query = (STATE.foodQuery || '').toLowerCase();
  if (query) {
    items = items.filter((item) => [item.brand, item.name, item.barcode, item.spec]
      .join(' ').toLowerCase().includes(query));
  }
  return items.sort((a, b) => {
    const ka = a.effective_expiry || '9999-99-99';
    const kb = b.effective_expiry || '9999-99-99';
    return ka.localeCompare(kb) || b.id - a.id;
  });
}

function foodListInner() {
  const items = filteredFoods();
  if (!STATE.foods.length) {
    return emptyState('bowl', '食品柜是空的', '添加猫粮、罐头或零食，记录开封与消耗，系统会帮你盯住保质期。',
      `<button class="btn accent" data-action="add-food">${icon('plus')}添加食品</button>`);
  }
  if (!items.length) {
    return `<p class="muted small" style="padding:26px 4px">没有符合筛选条件的食品。</p>`;
  }
  return `<p class="tiny" style="margin:4px 2px 12px">共 ${items.length} 件 · 按有效期从近到远排序</p>
    <div class="food-grid">${items.map(foodCard).join('')}</div>`;
}

async function viewFoods() {
  STATE.foods = await api('/api/foods');
  const categories = ['', ...FOOD_CATEGORIES];
  const chips = categories.map((cat) => `
    <button class="chip ${STATE.foodFilter.category === cat ? 'active' : ''}" data-action="food-filter" data-kind="category" data-value="${esc(cat)}">${cat ? esc(cat) : '全部'}</button>`).join('');
  const statusChips = [['', '全部状态'], ['expiring', '临期/过期'], ['low', '库存紧张'], ['opened', '已开封']]
    .map(([value, label]) => `<button class="chip ${STATE.foodFilter.status === value ? 'active' : ''}" data-action="food-filter" data-kind="status" data-value="${value}">${label}</button>`).join('');

  STATE.mount = () => {
    const input = $('#food-search');
    if (!input) return;
    let timer = null;
    input.addEventListener('input', () => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        STATE.foodQuery = input.value.trim();
        $('#food-list').innerHTML = foodListInner();
      }, 180);
    });
  };

  return `${pageHead('猫粮食品', 'PANTRY', `${STATE.foods.length} 件食品，开封后自动按限用天数计算实际到期日`, `
      <button class="btn ghost" data-action="lookup-food">${icon('search')}商品查询</button>
      <button class="btn accent" data-action="add-food">${icon('plus')}添加食品</button>`)}
    <div class="toolbar">
      <div class="chip-row">${chips}</div>
      <div class="chip-row">${statusChips}</div>
      <div class="lookup-row" style="max-width:330px;margin-left:auto">
        <input class="search-input" id="food-search" placeholder="搜索品牌 / 名称 / 条码" value="${esc(STATE.foodQuery)}">
      </div>
    </div>
    <div id="food-list">${foodListInner()}</div>`;
}

/* ================= 健康 ================= */
async function viewHealth() {
  STATE.health = await api('/api/health-records');
  const all = STATE.health;
  const upcoming = all.filter((record) => ['soon', 'overdue'].includes(record.due_status));
  const items = STATE.healthType ? all.filter((record) => record.type === STATE.healthType) : all;

  const chips = [['', '全部'], ...HEALTH_TYPES.map(([value, label]) => [value, label])]
    .map(([value, label]) => `<button class="chip ${STATE.healthType === value ? 'active' : ''}" data-action="health-filter" data-value="${value}">${esc(label)}</button>`).join('');

  const upcomingHtml = upcoming.length ? upcoming.map((record) => `
    <div class="list-row">
      <span class="alert-dot ${record.due_status === 'overdue' ? 'danger' : 'warn'}" style="margin-top:0"></span>
      <div class="grow">
        <strong>${esc(HEALTH_LABEL[record.type] || '健康事件')}${record.pet_name ? ` · ${esc(record.pet_name)}` : ''}</strong>
        <div class="meta">${esc([record.brand, record.product_name].filter(Boolean).join(' ') || '—')} · 建议 ${fmtFull(record.computed_next_date)}</div>
      </div>
      <span class="badge ${record.due_status === 'overdue' ? 'danger' : 'warn'}">${daysLabel(record.days_until_next)}</span>
      <button class="btn small ghost" data-action="complete-health" data-id="${record.id}">记录本次</button>
    </div>`).join('') : '<p class="muted small" style="padding:16px 4px">近期没有驱虫、疫苗或用药待办。</p>';

  const timeline = items.length ? items.slice(0, 120).map((record) => `
    <div class="tl-item health ${record.due_status === 'overdue' ? 'danger' : record.due_status === 'soon' ? 'warn' : ''}">
      <span class="tl-dot"><i></i></span>
      <div class="tl-head">
        <strong>${esc(HEALTH_LABEL[record.type] || '健康事件')}${record.pet_name ? ` · ${esc(record.pet_name)}` : ''}</strong>
        <span class="tl-time">${icon('clock')}${fmtFull(record.date)}</span>
        ${record.computed_next_date ? `<span class="badge ${record.due_status === 'overdue' ? 'danger' : record.due_status === 'soon' ? 'warn' : 'outline'}">下次 ${fmtFull(record.computed_next_date)}</span>` : ''}
        ${record.cost !== null && record.cost !== undefined ? `<span class="badge outline">¥${money(record.cost)}</span>` : ''}
      </div>
      <div class="tl-body">${esc([record.brand, record.product_name, record.dosage].filter(Boolean).join(' · ') || '—')}${record.note ? ` · ${esc(record.note)}` : ''}</div>
      <div class="tl-actions">
        <button data-action="edit-health" data-id="${record.id}">编辑</button>
        <button data-action="delete-health" data-id="${record.id}" class="danger-text">${icon('trash')}删除</button>
      </div>
    </div>`).join('') : '<p class="muted small">还没有健康记录。</p>';

  STATE.mount = null;

  return `${pageHead('健康管理', 'HEALTH', '驱虫、疫苗、就诊、用药，一条完整的时间线', `
      <button class="btn accent" data-action="add-health">${icon('plus')}添加健康记录</button>`)}
    <section class="card" style="margin-bottom:18px">
      <div class="card-head"><h2>近期待办</h2><span class="badge ${upcoming.length ? 'warn' : 'ok'}">${upcoming.length} 项</span></div>
      <div>${upcomingHtml}</div>
    </section>
    <div class="toolbar"><div class="chip-row">${chips}</div></div>
    <section class="card">
      <div class="card-head"><h2>健康时间线</h2><span class="tiny">${items.length} 条记录</span></div>
      <div class="timeline">${timeline}</div>
    </section>`;
}

/* ================= 用品 ================= */
async function viewSupplies() {
  STATE.supplies = await api('/api/supplies');
  const chips = [['', '全部'], ...SUPPLY_CATEGORIES]
    .map((cat) => `<button class="chip ${STATE.supplyFilter.category === cat ? 'active' : ''}" data-action="supply-filter" data-value="${esc(cat)}">${cat ? esc(cat) : '全部'}</button>`).join('');
  const statusChips = [['', '全部状态'], ['expiring', '临期/过期'], ['low', '库存不足']]
    .map(([value, label]) => `<button class="chip ${STATE.supplyFilter.status === value ? 'active' : ''}" data-action="supply-status" data-value="${value}">${label}</button>`).join('');

  let items = [...STATE.supplies];
  if (STATE.supplyFilter.category) items = items.filter((item) => item.category === STATE.supplyFilter.category);
  if (STATE.supplyFilter.status === 'expiring') items = items.filter((item) => ['expiring', 'expired'].includes(item.expiry_status));
  if (STATE.supplyFilter.status === 'low') items = items.filter((item) => ['low', 'empty'].includes(item.stock_status));
  items.sort((a, b) => {
    const ka = a.expiry_date || '9999-99-99';
    const kb = b.expiry_date || '9999-99-99';
    return ka.localeCompare(kb) || b.id - a.id;
  });

  const rows = items.length ? items.map((item) => `
    <div class="list-row">
      <div class="food-thumb" style="width:52px;height:52px;border-radius:14px" ${item.image ? `style="background-image:url('${esc(item.image)}');width:52px;height:52px"` : ''}>${item.image ? '' : icon('box')}</div>
      <div class="grow">
        <strong>${esc(item.brand)} ${esc(item.name)}</strong>
        <div class="meta">${esc(item.category)} · ${esc(item.spec || '—')} · ${esc(item.pet_name || '家庭共用')}${item.price !== null ? ` · ¥${money(item.price)}` : ''}</div>
        <div class="meta">${item.expiry_date ? `有效期至 ${fmtFull(item.expiry_date)}` : '未填写有效期'}${item.note ? ` · ${esc(item.note)}` : ''}</div>
      </div>
      <div style="display:flex;flex-direction:column;gap:6px;align-items:flex-end">
        <div class="chip-row">${expiryBadge(item)}${stockBadge(item)}</div>
        <div class="stock-ctrl">
          <button data-action="adjust-supply" data-id="${item.id}" data-delta="-1">−</button>
          <span class="num">${item.quantity ?? 0}<small class="tiny">${esc(item.unit)}</small></span>
          <button data-action="adjust-supply" data-id="${item.id}" data-delta="1">+</button>
        </div>
      </div>
      <div class="card-actions" style="flex-direction:column;align-items:flex-end">
        <button data-action="edit-supply" data-id="${item.id}">编辑</button>
        <button data-action="delete-supply" data-id="${item.id}" class="danger-text">${icon('trash')}删除</button>
      </div>
    </div>`).join('') : `<div style="padding:20px">${emptyState('box', '还没有用品记录', '药品、营养品、清洁用品都可以在这里统一管理。',
      `<button class="btn accent" data-action="add-supply">${icon('plus')}添加用品</button>`)}</div>`;

  return `${pageHead('药品用品', 'SUPPLIES', '按到期时间排序，临期与库存不足会自动标记', `
      <button class="btn accent" data-action="add-supply">${icon('plus')}添加用品</button>`)}
    <div class="toolbar"><div class="chip-row">${chips}</div><div class="chip-row">${statusChips}</div></div>
    <section class="list-card">${rows}</section>`;
}

/* ================= 日常 ================= */
async function viewDaily() {
  STATE.daily = await api('/api/daily?limit=200');
  const items = STATE.dailyType ? STATE.daily.filter((log) => log.type === STATE.dailyType) : STATE.daily;

  const quick = DAILY_TYPES.map(([value, label]) => `
    <button class="quick-btn" data-action="add-daily-type" data-type="${value}">
      ${icon(value === 'weight' ? 'chart' : value === 'bath' ? 'bowl' : value === 'abnormal' ? 'bell' : 'paw')}
      <span>${label}</span>
    </button>`).join('');

  const chips = [['', '全部'], ...DAILY_TYPES.map(([value, label]) => [value, label])]
    .map(([value, label]) => `<button class="chip ${STATE.dailyType === value ? 'active' : ''}" data-action="daily-filter" data-value="${value}">${esc(label)}</button>`).join('');

  const timeline = items.length ? items.map((log) => `
    <div class="tl-item ${log.status === '异常' ? 'danger' : 'health'}">
      <span class="tl-dot"><i></i></span>
      <div class="tl-head">
        <strong>${esc(log.title || DAILY_LABEL[log.type] || '日常记录')}${log.pet_name ? ` · ${esc(log.pet_name)}` : ''}</strong>
        <span class="tl-time">${icon('clock')}${fmtFull(log.date)}</span>
        ${log.status ? `<span class="badge ${STATUS_CLASS[log.status] || 'outline'}">${esc(log.status)}</span>` : ''}
        ${log.value !== null && log.value !== undefined ? `<span class="badge outline">${log.value}${log.type === 'weight' ? ' kg' : ''}</span>` : ''}
      </div>
      <div class="tl-body">${esc([log.product, log.detail, log.note].filter(Boolean).join(' · ') || '—')}</div>
      <div class="tl-actions">
        <button data-action="edit-daily" data-id="${log.id}">编辑</button>
        <button data-action="delete-daily" data-id="${log.id}" class="danger-text">${icon('trash')}删除</button>
      </div>
      ${log.photo ? `<div class="note-photo"><img src="${esc(log.photo)}" alt=""></div>` : ''}
    </div>`).join('') : '<p class="muted small">还没有日常记录，点上面的快捷按钮开始记录。</p>';

  return `${pageHead('日常记录', 'DAILY', '洗澡、梳毛、剪指甲、体重、饮食与排便，随手记下', `
      <button class="btn accent" data-action="add-daily">${icon('plus')}新增记录</button>`)}
    <section class="card" style="margin-bottom:18px">
      <div class="card-head"><h2>快捷记录</h2><span class="tiny">点一下即可填写</span></div>
      <div class="quick-grid">${quick}</div>
    </section>
    <div class="toolbar"><div class="chip-row">${chips}</div></div>
    <section class="card"><div class="timeline">${timeline}</div></section>`;
}

/* ================= 日历 ================= */
async function viewCalendar() {
  const cursor = STATE.calendar;
  const first = new Date(cursor.getFullYear(), cursor.getMonth(), 1);
  const last = new Date(cursor.getFullYear(), cursor.getMonth() + 1, 0);
  const [events, reminders] = await Promise.all([
    api(`/api/events?start=${iso(first)}&end=${iso(last)}`),
    api('/api/reminders'),
  ]);
  STATE.calendarEvents = events;
  STATE.reminders = reminders;

  const byDate = {};
  events.forEach((event) => {
    (byDate[event.date] = byDate[event.date] || []).push(event);
  });

  const offset = (first.getDay() + 6) % 7;
  const gridStart = new Date(first);
  gridStart.setDate(gridStart.getDate() - offset);
  const weekdays = ['一', '二', '三', '四', '五', '六', '日'];

  let cells = '';
  for (let i = 0; i < 42; i += 1) {
    const day = new Date(gridStart);
    day.setDate(gridStart.getDate() + i);
    const key = iso(day);
    const dayEvents = byDate[key] || [];
    const out = day.getMonth() !== cursor.getMonth();
    const today = key === todayISO();
    const dots = [...new Set(dayEvents.map((event) => (event.level === 'danger' ? 'danger' : event.level === 'warn' ? 'warn' : 'info')))]
      .slice(0, 4).map((level) => `<i class="${level}"></i>`).join('');
    const names = dayEvents.slice(0, 2).map((event) => `<span>${esc(event.title)}</span>`).join('');
    cells += `<button type="button" class="cal-cell ${out ? 'out' : ''} ${today ? 'today' : ''}" data-action="calendar-day" data-date="${key}">
      <span class="d">${day.getDate()}${today ? '<small>今天</small>' : ''}</span>
      <span class="cal-dots">${dots}</span>
      <span class="cal-names">${names}</span>
    </button>`;
  }

  const reminderRows = reminders.length ? reminders.map((item) => `
    <div class="list-row">
      <span class="alert-dot ${item.enabled ? (item.days_until !== null && item.days_until < 0 ? 'danger' : 'warn') : ''}" style="margin-top:0;background:${item.enabled ? '' : 'var(--line-strong)'}"></span>
      <div class="grow">
        <strong>${esc(item.title)}</strong>
        <div class="meta">${icon('clock')}<span>${fmtFull(item.remind_at)}${item.repeat_days ? ` · 每 ${item.repeat_days} 天重复` : ''}${item.pet_name ? ` · ${esc(item.pet_name)}` : ''}${item.enabled ? '' : ' · 已停用'}</span></div>
      </div>
      <span class="badge ${item.enabled ? 'warn' : 'outline'}">${item.enabled ? (item.days_until < 0 ? `逾期 ${Math.abs(item.days_until)} 天` : daysLabel(item.days_until)) : '已停用'}</span>
      <div class="card-actions">
        <button data-action="test-reminder" data-id="${item.id}">测试</button>
        <button data-action="edit-reminder" data-id="${item.id}">编辑</button>
        <button data-action="delete-reminder" data-id="${item.id}" class="danger-text">${icon('trash')}删除</button>
      </div>
    </div>`).join('') : `<p class="muted small" style="padding:14px 2px">还没有自定义提醒规则。比如「每月 1 日提醒买猫砂」。</p>`;

  return `${pageHead('日历提醒', 'CALENDAR', '购买、驱虫、洗澡、疫苗与到期事件，一天都不漏', `
      <button class="btn ghost" data-action="add-reminder">${icon('bell')}新建提醒</button>
      <button class="btn accent" data-action="add-daily">${icon('plus')}记录日常</button>`)}
    <section class="card">
      <div class="calendar-head">
        <h2>${cursor.getFullYear()} 年 ${cursor.getMonth() + 1} 月</h2>
        <div class="calendar-nav">
          <button class="icon-btn" data-action="calendar-prev" aria-label="上个月">${icon('left')}</button>
          <button class="btn small ghost" data-action="calendar-today">今天</button>
          <button class="icon-btn" data-action="calendar-next" aria-label="下个月">${icon('right')}</button>
        </div>
      </div>
      <div class="cal-grid">
        ${weekdays.map((w) => `<div class="cal-weekday">${w}</div>`).join('')}
        ${cells}
      </div>
      <div class="legend">
        <span><i style="background:var(--blue)"></i>日常 / 购买 / 健康记录</span>
        <span><i style="background:var(--amber)"></i>临期与待办</span>
        <span><i style="background:var(--red)"></i>过期 / 逾期</span>
      </div>
    </section>

    <section class="card" style="margin-top:18px">
      <div class="card-head"><h2>提醒规则</h2><a class="link" href="#/settings">通知设置</a></div>
      ${reminderRows}
    </section>`;
}

/* ================= 统计 ================= */
function rangeForPreset(preset) {
  const now = new Date();
  if (preset === 'year') {
    return { start: `${now.getFullYear()}-01-01`, end: `${now.getFullYear()}-12-31`, label: '今年', preset };
  }
  if (preset === 'quarter') {
    return {
      start: iso(new Date(now.getFullYear(), now.getMonth() - 2, 1)),
      end: iso(new Date(now.getFullYear(), now.getMonth() + 1, 0)),
      label: '近三个月',
      preset,
    };
  }
  return {
    start: iso(new Date(now.getFullYear(), now.getMonth(), 1)),
    end: iso(new Date(now.getFullYear(), now.getMonth() + 1, 0)),
    label: '本月',
    preset: 'month',
  };
}

function weightChart(points, emptyText) {
  if (!points.length) return `<p class="muted small">${esc(emptyText)}</p>`;
  if (points.length === 1) {
    return `<p class="muted small">${fmtFull(points[0].date)} 记录：<strong>${points[0].value} kg</strong>，再记录一次即可看到趋势。</p>`;
  }
  const w = 640;
  const h = 180;
  const padX = 34;
  const padY = 24;
  const values = points.map((p) => Number(p.value));
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const coords = points.map((p, i) => {
    const x = padX + (i / (points.length - 1)) * (w - padX * 2);
    const y = h - padY - ((Number(p.value) - min) / span) * (h - padY * 2);
    return [x, y];
  });
  const path = coords.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`).join(' ');
  const dots = coords.map(([x, y]) => `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="3.4"></circle>`).join('');
  return `<svg viewBox="0 0 ${w} ${h}" class="line-chart" preserveAspectRatio="none">
    <line class="grid" x1="${padX}" y1="${h - padY}" x2="${w - padX}" y2="${h - padY}"></line>
    <line class="grid" x1="${padX}" y1="${padY}" x2="${w - padX}" y2="${padY}"></line>
    <text x="4" y="${padY + 4}">${max.toFixed(1)}</text>
    <text x="4" y="${h - padY + 4}">${min.toFixed(1)}</text>
    <path class="line" d="${path}"></path>
    ${dots}
  </svg>
  <p class="tiny" style="margin-top:6px">${fmtFull(points[0].date)} - ${fmtFull(points[points.length - 1].date)} · 最低 ${min}kg / 最高 ${max}kg</p>`;
}

function monthlyBars(rows) {
  const max = Math.max(1, ...rows.map((row) => row.total));
  return `<div class="bars">${rows.map((row) => {
    const totalHeight = Math.max(2, (row.total / max) * 130);
    const foodH = row.total ? (row.food / row.total) * totalHeight : 0;
    const supplyH = row.total ? (row.supply / row.total) * totalHeight : 0;
    const healthH = row.total ? (row.health / row.total) * totalHeight : 0;
    return `<div class="bar-col" title="${row.month}：¥${money(row.total)}">
      <div class="bar" style="height:${totalHeight}px">
        <i class="b-food" style="height:${foodH}px"></i>
        <i class="b-supply" style="height:${supplyH}px"></i>
        <i class="b-health" style="height:${healthH}px"></i>
      </div>
      <span>${row.month.slice(5)}月</span>
    </div>`;
  }).join('')}</div>
  <div class="legend-bars">
    <span><i style="background:#e59a6f"></i>食品</span>
    <span><i style="background:#8fae90"></i>用品</span>
    <span><i style="background:#9fb7c9"></i>健康</span>
  </div>`;
}

async function viewStats() {
  if (!STATE.statsRange) STATE.statsRange = rangeForPreset('month');
  const range = STATE.statsRange;
  const [summary, weight] = await Promise.all([
    api(`/api/stats/summary?start=${range.start}&end=${range.end}`),
    api('/api/stats/weight'),
  ]);

  const pets = weight.pets || [];
  if (!STATE.weightPet && pets.length) STATE.weightPet = String(pets[0].id);
  const points = (weight.points || []).filter((point) => String(point.pet_id) === String(STATE.weightPet));

  const categoryRows = [...summary.food_by_category.map((item) => ({ ...item, kind: '食品' })),
    ...summary.supply_by_category.map((item) => ({ ...item, kind: '用品' }))];

  const presets = [['month', '本月'], ['quarter', '近三个月'], ['year', '今年']]
    .map(([value, label]) => `<button class="chip ${range.preset === value ? 'active' : ''}" data-action="stats-preset" data-preset="${value}">${label}</button>`).join('');

  return `${pageHead('开销统计', 'INSIGHTS', `${fmtFull(summary.range.start)} 至 ${fmtFull(summary.range.end)}，共 ${summary.range.days} 天`, `
      <a class="btn ghost" href="#/foods">${icon('bowl')}管理食品</a>`)}
    <div class="toolbar">
      <div class="chip-row">${presets}
        <button class="chip ${range.preset === 'custom' ? 'active' : ''}" data-action="stats-custom">自定义</button>
      </div>
      <div class="lookup-row" style="margin-left:auto;max-width:380px">
        <input type="date" class="search-input" id="stat-start" value="${range.start}">
        <input type="date" class="search-input" id="stat-end" value="${range.end}">
        <button class="btn small" data-action="stats-apply">应用</button>
      </div>
    </div>

    <div class="stat-grid" style="margin-top:14px">
      <div class="stat-card">
        <span class="label">总开销</span>
        <span class="value">¥${money(summary.total_spend)}</span>
        <span class="foot">日均 ¥${money(summary.daily_avg)}</span>
      </div>
      <div class="stat-card">
        <span class="label">食品</span>
        <span class="value">¥${money(summary.food_spend)}</span>
        <span class="foot">猫粮、罐头、零食与营养品</span>
      </div>
      <div class="stat-card">
        <span class="label">用品</span>
        <span class="value">¥${money(summary.supply_spend)}</span>
        <span class="foot">药品、清洁与日常消耗品</span>
      </div>
      <div class="stat-card">
        <span class="label">健康</span>
        <span class="value">¥${money(summary.health_spend)}</span>
        <span class="foot">就诊、疫苗、驱虫与用药</span>
      </div>
    </div>

    <div class="dash-grid" style="margin-top:18px">
      <section class="card">
        <div class="card-head"><h2>月度支出</h2><span class="tiny">食品 / 用品 / 健康</span></div>
        ${monthlyBars(summary.monthly)}
      </section>
      <section class="card">
        <div class="card-head"><h2>分类占比</h2><span class="tiny">按购买金额</span></div>
        <div class="table-wrap">
          <table class="table">
            <thead><tr><th>类别</th><th>类型</th><th style="text-align:right">金额</th><th style="text-align:right">数量</th></tr></thead>
            <tbody>
              ${categoryRows.length ? categoryRows.map((row) => `<tr>
                <td>${esc(row.category)}</td>
                <td class="muted">${row.kind}</td>
                <td class="num" style="text-align:right">¥${money(row.amount)}</td>
                <td class="muted" style="text-align:right">${row.count}</td>
              </tr>`).join('') : '<tr><td colspan="4" class="muted" style="padding:22px 4px">这个区间还没有消费记录</td></tr>'}
            </tbody>
          </table>
        </div>
        ${summary.top_brands.length ? `<div class="hr"></div>
          <p class="tiny" style="margin-bottom:8px">品牌支出 TOP</p>
          <div class="chip-row">${summary.top_brands.map((brand) => `<span class="badge outline">${esc(brand.brand)} · ¥${money(brand.amount)}</span>`).join('')}</div>` : ''}
      </section>
    </div>

    <section class="card" style="margin-top:18px">
      <div class="card-head">
        <h2>体重趋势</h2>
        <select class="search-input" id="weight-pet" style="max-width:200px">
          ${pets.map((pet) => `<option value="${pet.id}" ${String(STATE.weightPet) === String(pet.id) ? 'selected' : ''}>${esc(pet.name)}</option>`).join('')}
        </select>
      </div>
      ${pets.length ? weightChart(points, '这只宠物还没有体重记录') : '<p class="muted small">先添加宠物并记录体重</p>'}
    </section>`;
}

/* ================= 设置 ================= */
function settingsField(id, label, value, hint = '', type = 'text') {
  return `<label class="field">
    <span class="field-label">${esc(label)}</span>
    <input type="${type}" id="${id}" value="${esc(value ?? '')}" placeholder="${esc(hint)}">
    ${hint ? `<em class="field-hint">${esc(hint)}</em>` : ''}
  </label>`;
}

function settingsNumber(id, label, value, hint = '') {
  return `<label class="field">
    <span class="field-label">${esc(label)}</span>
    <input type="number" min="0" id="${id}" value="${esc(value ?? '')}">
    ${hint ? `<em class="field-hint">${esc(hint)}</em>` : ''}
  </label>`;
}

function settingsSwitch(id, label, checked, hint = '') {
  return `<label class="field">
    <span class="field-label">${esc(label)}</span>
    <span><label class="switch"><input type="checkbox" id="${id}" ${checked ? 'checked' : ''}><span></span></label></span>
    ${hint ? `<em class="field-hint">${esc(hint)}</em>` : ''}
  </label>`;
}

async function viewSettings() {
  const s = STATE.settings;
  let snapshots = [];
  try {
    snapshots = await api('/api/backup/snapshots');
  } catch (err) { snapshots = []; }

  const snapshotRows = snapshots.length ? snapshots.map((item) => `
    <tr>
      <td>${esc(item.name)}</td>
      <td class="muted">${bytes(item.size)}</td>
      <td class="muted">${esc(item.created_at)}</td>
      <td style="text-align:right;white-space:nowrap">
        <a class="btn small ghost" href="/api/backup/snapshots/${encodeURIComponent(item.name)}">下载</a>
        <button class="btn small ghost" data-action="backup-delete" data-name="${esc(item.name)}">删除</button>
      </td>
    </tr>`).join('') : '<tr><td colspan="4" class="muted" style="padding:18px 4px">还没有备份快照，点「立即创建快照」生成第一份。</td></tr>';

  STATE.mount = () => {
    const input = $('#import-file');
    if (input) {
      input.addEventListener('change', async () => {
        const file = input.files[0];
        if (!file) return;
        const confirmed = await confirmDialog('导入会覆盖当前全部数据（宠物、记录、设置与图片），建议先导出一份备份。确定继续吗？', { confirmText: '继续导入' });
        if (!confirmed) { input.value = ''; return; }
        const form = new FormData();
        form.append('file', file);
        try {
          await api('/api/backup/import', { method: 'POST', form });
          await refreshPets();
          await refreshSettings();
          toast('数据导入成功');
          render();
        } catch (err) {
          toast(err.message || '导入失败', 'error');
        } finally {
          input.value = '';
        }
      });
    }
  };

  return `${pageHead('设置', 'SETTINGS', '通知渠道、提醒阈值与数据备份')}
    <section class="card settings-section">
      <div class="card-head"><h2>提醒与通知</h2><span class="badge soft">Bark / Webhook</span></div>
      <div class="settings-grid">
        ${settingsSwitch('set-notify', '开启主动推送', s.notify_enabled === '1', '后台每 30 分钟巡检一次，命中提醒时推送到已配置渠道')}
        ${settingsField('set-bark', 'Bark 推送地址', s.bark_url, 'https://api.day.app/你的Key')}
        ${settingsField('set-webhook', 'Webhook 地址', s.webhook_url, 'https://example.com/hook')}
        <label class="field">
          <span class="field-label">Webhook 请求方式</span>
          <select id="set-method">
            <option value="POST" ${s.webhook_method === 'POST' ? 'selected' : ''}>POST JSON</option>
            <option value="GET" ${s.webhook_method === 'GET' ? 'selected' : ''}>GET 查询参数</option>
          </select>
        </label>
        ${settingsNumber('set-advance', '提前提醒天数', s.remind_advance_days, '驱虫、疫苗等提前多少天开始提醒')}
        ${settingsNumber('set-warn', '临期预警天数', s.expiry_warn_days, '保质期剩余多少天开始标记「临期」')}
        ${settingsNumber('set-runout', '猫粮吃完预警天数', s.food_runout_days, '根据每日消耗估算，剩余多少天时提醒')}
      </div>
      <div class="settings-actions">
        <button class="btn accent" data-action="save-settings">保存设置</button>
        <button class="btn ghost" data-action="test-notify" data-channel="default">发送测试通知</button>
        <button class="btn ghost" data-action="test-notify" data-channel="bark">测试 Bark</button>
        <button class="btn ghost" data-action="test-notify" data-channel="webhook">测试 Webhook</button>
      </div>
      <p class="tiny" style="margin-top:12px">提示：Bark 地址填到 Key 为止即可（如 https://api.day.app/xxxx）。Webhook 会收到 JSON：title、body、source、time。</p>
    </section>

    <section class="card settings-section">
      <div class="card-head"><h2>商品信息查询</h2><span class="badge outline">离线优先</span></div>
      <div class="settings-grid">
        <label class="field span-2">
          <span class="field-label">自定义查询 API（可选）</span>
          <input type="text" id="set-lookup" value="${esc(s.lookup_api)}" placeholder="https://example.com/api/product?code={code}">
          <em class="field-hint">支持 {code} 与 {name} 占位符，返回 JSON 即可；未配置时使用内置商品库，最后尝试 Open Food Facts。</em>
        </label>
      </div>
      <div class="settings-actions">
        <button class="btn accent" data-action="save-settings">保存设置</button>
      </div>
    </section>

    <section class="card settings-section">
      <div class="card-head"><h2>数据备份</h2><span class="badge outline">SQLite + 上传图片</span></div>
      <div class="settings-grid">
        ${settingsSwitch('set-autobackup', '每日自动备份', s.auto_backup === '1', '后台巡检时若距上次备份超过 23 小时则自动生成快照')}
        ${settingsNumber('set-keep', '保留备份份数', s.backup_keep, '超出数量的旧快照会被自动清理')}
      </div>
      <div class="settings-actions">
        <button class="btn accent" data-action="save-settings">保存设置</button>
        <button class="btn" data-action="backup-now">${icon('download')}立即创建快照</button>
        <a class="btn ghost" href="/api/backup/export?format=zip">${icon('download')}导出全量 ZIP</a>
        <a class="btn ghost" href="/api/backup/export?format=json">导出 JSON</a>
        <button class="btn ghost" data-action="backup-import">${icon('upload')}导入备份</button>
        <input type="file" id="import-file" accept=".zip,.json" hidden>
      </div>
      <div class="hr"></div>
      <div class="table-wrap">
        <table class="table">
          <thead><tr><th>快照</th><th>大小</th><th>创建时间</th><th style="text-align:right">操作</th></tr></thead>
          <tbody>${snapshotRows}</tbody>
        </table>
      </div>
    </section>

    <section class="card settings-section">
      <div class="card-head"><h2>关于</h2><span class="badge soft" data-app-version>v${esc(STATE.version)}</span></div>
      <p class="muted small" style="line-height:1.9">
        喵居 · 宠物管家是自托管的宠物日常管理系统。所有数据保存在容器挂载的 <code>data/</code> 目录中，
        包括 SQLite 数据库、上传图片与自动备份。建议定期导出 ZIP 保存到其他设备。
      </p>
      <p class="tiny" style="margin-top:10px">后台巡检间隔可通过环境变量 SCHEDULER_INTERVAL 调整（默认 1800 秒）。当前账号：${esc(STATE.auth.username)}</p>
      <div class="settings-actions">
        <button class="btn ghost" data-action="auth-logout">退出登录</button>
      </div>
    </section>`;
}

/* ================= 表单定义 ================= */
function petForm(pet = null) {
  const fields = [
    { name: 'name', label: '名字', required: true, placeholder: '如：奶糖' },
    { name: 'species', label: '物种', type: 'select', options: ['猫', '狗', '其他'] },
    { name: 'breed', label: '品种', placeholder: '如：英短蓝猫' },
    { name: 'gender', label: '性别', type: 'select', options: [['', '未填写'], ['公', '公'], ['母', '母']] },
    { name: 'birthday', label: '生日', type: 'date' },
    { name: 'weight', label: '体重 (kg)', type: 'number', step: '0.01', min: 0 },
    { name: 'photo', label: '照片', type: 'image', span: 2 },
    { name: 'note', label: '备注', type: 'textarea', span: 2, placeholder: '性格、过敏史、喜欢的玩具……' },
  ];
  openForm({
    title: pet ? '编辑宠物档案' : '添加宠物',
    fields,
    values: pet || { species: '猫', gender: '' },
    onSubmit: async (data) => {
      if (pet) await api(`/api/pets/${pet.id}`, { method: 'PUT', body: data });
      else await api('/api/pets', { method: 'POST', body: data });
      await refreshPets();
      render();
    },
  });
}

function foodForm(food = null, prefill = null) {
  const fields = [
    { name: 'pet_id', label: '归属宠物', type: 'select', options: petOptions() },
    { name: 'category', label: '类别', type: 'select', options: FOOD_CATEGORIES },
    { name: 'brand', label: '品牌', placeholder: '如：渴望 Orijen' },
    { name: 'name', label: '商品名称', required: true, placeholder: '如：六种鱼全价猫粮' },
    { name: 'spec', label: '规格', placeholder: '如：1.8kg / 12 罐' },
    { name: 'barcode', label: '商品条码', placeholder: '可先用「商品查询」自动填充' },
    { name: 'price', label: '购买价格 (元)', type: 'number', step: '0.01', min: 0 },
    { name: 'purchase_date', label: '购买日期', type: 'date' },
    { name: 'channel', label: '购买渠道', placeholder: '如：京东 / 宠物店' },
    { name: 'production_date', label: '生产日期', type: 'date' },
    { name: 'shelf_life_days', label: '保质期 (天)', type: 'number', min: 0, hint: '填写生产日期 + 保质期天数，会自动推算到期日' },
    { name: 'expiry_date', label: '到期日期', type: 'date', allowFuture: true, hint: '留空时按生产日期 + 保质期计算' },
    { name: 'opened_date', label: '开封日期', type: 'date', hint: '开封后按限用天数计算实际到期日' },
    { name: 'days_after_open', label: '开封后限用 (天)', type: 'number', min: 0, placeholder: '如：30' },
    { name: 'quantity', label: '剩余数量', type: 'number', step: '0.01', min: 0 },
    { name: 'unit', label: '单位', placeholder: 'g / kg / 罐 / 袋' },
    { name: 'daily_consumption', label: '预计每日消耗', type: 'number', step: '0.01', min: 0, hint: '填写后可按消耗速度估算吃完日期' },
    { name: 'image', label: '商品图片', type: 'image', span: 2 },
    { name: 'note', label: '备注', type: 'textarea', span: 2 },
  ];
  const values = food ? { ...food } : {
    category: '主粮',
    unit: 'g',
    purchase_date: todayISO(),
    ...(prefill || {}),
  };
  openForm({
    title: food ? '编辑食品' : '添加食品',
    fields,
    values,
    hint: food ? '' : '提示：可以先用「商品查询」按品牌或条码查找，自动带出品牌、名称、规格与图片。',
    onSubmit: async (data) => {
      if (food) await api(`/api/foods/${food.id}`, { method: 'PUT', body: data });
      else await api('/api/foods', { method: 'POST', body: data });
      render();
    },
  });
}

function healthForm(record = null, presetType = '', prefill = null) {
  const fields = [
    { name: 'pet_id', label: '宠物', type: 'select', options: petOptions() },
    { name: 'type', label: '类型', type: 'select', options: HEALTH_TYPES },
    { name: 'brand', label: '品牌', placeholder: '如：大宠爱 / 拜耳' },
    { name: 'product_name', label: '药品 / 项目名称', placeholder: '如：体内驱虫 / 猫三联' },
    { name: 'dosage', label: '使用剂量', placeholder: '如：半粒 / 0.5ml / 1 支' },
    { name: 'date', label: '记录日期', type: 'date' },
    { name: 'cycle_days', label: '周期 (天)', type: 'number', min: 0, placeholder: '如：30 / 90 / 365', hint: '填写后自动计算下次日期' },
    { name: 'next_date', label: '下次建议日期', type: 'date', allowFuture: true },
    { name: 'remind_days', label: '提前提醒 (天)', type: 'number', min: 0, placeholder: '默认使用全局设置' },
    { name: 'cost', label: '费用 (元)', type: 'number', step: '0.01', min: 0 },
    { name: 'attachment', label: '附件 / 照片', type: 'image', span: 2 },
    { name: 'note', label: '备注', type: 'textarea', span: 2 },
  ];
  const values = record ? { ...record } : {
    type: presetType || 'deworm_internal',
    date: todayISO(),
    remind_days: 7,
    ...(prefill || {}),
  };
  openForm({
    title: record ? '编辑健康记录' : '添加健康记录',
    fields,
    values,
    hint: '驱虫、疫苗填写周期后，下次日期会自动计算，并在到期前主动提醒。',
    onSubmit: async (data) => {
      if (record) await api(`/api/health-records/${record.id}`, { method: 'PUT', body: data });
      else await api('/api/health-records', { method: 'POST', body: data });
      render();
    },
    onMount(form) {
      const dateEl = form.querySelector('[name=date]');
      const cycleEl = form.querySelector('[name=cycle_days]');
      const nextEl = form.querySelector('[name=next_date]');
      const calc = () => {
        if (!dateEl.value || !cycleEl.value || nextEl.dataset.touched) return;
        const d = new Date(`${dateEl.value}T00:00:00`);
        d.setDate(d.getDate() + Number(cycleEl.value));
        nextEl.value = iso(d);
      };
      cycleEl.addEventListener('input', calc);
      dateEl.addEventListener('change', calc);
      nextEl.addEventListener('input', () => { nextEl.dataset.touched = '1'; });
    },
  });
}

function supplyForm(item = null) {
  const fields = [
    { name: 'pet_id', label: '归属宠物', type: 'select', options: petOptions() },
    { name: 'category', label: '类别', type: 'select', options: SUPPLY_CATEGORIES },
    { name: 'brand', label: '品牌', placeholder: '如：卫仕 / 小宠' },
    { name: 'name', label: '用品名称', required: true, placeholder: '如：化毛膏 / 猫砂' },
    { name: 'spec', label: '规格', placeholder: '如：120g / 10L' },
    { name: 'price', label: '购买价格 (元)', type: 'number', step: '0.01', min: 0 },
    { name: 'purchase_date', label: '购买日期', type: 'date' },
    { name: 'production_date', label: '生产日期', type: 'date' },
    { name: 'expiry_date', label: '有效期至', type: 'date', allowFuture: true },
    { name: 'quantity', label: '库存数量', type: 'number', step: '0.01', min: 0 },
    { name: 'unit', label: '单位', placeholder: '件 / 瓶 / 袋' },
    { name: 'low_stock', label: '库存预警值', type: 'number', step: '0.01', min: 0, hint: '低于该数量时标记库存不足' },
    { name: 'image', label: '图片', type: 'image', span: 2 },
    { name: 'note', label: '备注', type: 'textarea', span: 2 },
  ];
  openForm({
    title: item ? '编辑用品' : '添加用品',
    fields,
    values: item || { category: '药品', unit: '件', purchase_date: todayISO(), low_stock: 1 },
    onSubmit: async (data) => {
      if (item) await api(`/api/supplies/${item.id}`, { method: 'PUT', body: data });
      else await api('/api/supplies', { method: 'POST', body: data });
      render();
    },
  });
}

function dailyForm(log = null, presetType = 'daily', presetPet = '') {
  const fields = [
    { name: 'pet_id', label: '宠物', type: 'select', options: petOptions() },
    { name: 'type', label: '类型', type: 'select', options: DAILY_TYPES },
    { name: 'date', label: '日期', type: 'date' },
    { name: 'title', label: '标题', placeholder: '留空自动生成' },
    { name: 'value', label: '数值（体重 kg）', type: 'number', step: '0.01', min: 0, hint: '记录体重时填写，会同步更新宠物档案' },
    { name: 'product', label: '使用的产品', placeholder: '如：某品牌沐浴露' },
    { name: 'status', label: '状态', type: 'select', options: ['正常', '一般', '异常', '好转'] },
    { name: 'detail', label: '详细情况', type: 'textarea', span: 2, placeholder: '饮食、排便、精神状态等具体描述' },
    { name: 'photo', label: '照片', type: 'image', span: 2 },
    { name: 'note', label: '备注', type: 'textarea', span: 2 },
  ];
  const preset = presetType && presetType !== 'daily' ? presetType : 'other';
  openForm({
    title: log ? '编辑日常记录' : '添加日常记录',
    fields,
    values: log || { type: preset, date: todayISO(), status: '正常', pet_id: presetPet || '' },
    hint: '洗澡、梳毛、剪指甲、清理猫砂盆、体重、饮食和排便都可以记在这里。',
    onSubmit: async (data) => {
      if (log) await api(`/api/daily/${log.id}`, { method: 'PUT', body: data });
      else await api('/api/daily', { method: 'POST', body: data });
      await refreshPets();
      render();
    },
  });
}

function reminderForm(item = null) {
  const fields = [
    { name: 'title', label: '提醒标题', required: true, placeholder: '如：买猫砂 / 体内驱虫' },
    { name: 'pet_id', label: '宠物', type: 'select', options: petOptions() },
    { name: 'type', label: '类型', type: 'select', options: [['custom', '自定义'], ['deworm', '驱虫'], ['food', '食品'], ['medicine', '药品']] },
    { name: 'remind_at', label: '提醒日期', type: 'date', allowFuture: true },
    { name: 'repeat_days', label: '重复周期 (天)', type: 'number', min: 0, placeholder: '不填则只提醒一次' },
    { name: 'channel', label: '推送渠道', type: 'select', options: [['default', '全部已配置渠道'], ['bark', '仅 Bark'], ['webhook', '仅 Webhook']] },
    { name: 'enabled', label: '启用', type: 'checkbox' },
    { name: 'note', label: '备注', type: 'textarea', span: 2 },
  ];
  openForm({
    title: item ? '编辑提醒' : '新建提醒',
    fields,
    values: item || { type: 'custom', remind_at: todayISO(), enabled: 1, channel: 'default' },
    hint: '提醒会在设定的日期前按全局「提前提醒天数」出现在首页并推送。',
    onSubmit: async (data) => {
      if (item) await api(`/api/reminders/${item.id}`, { method: 'PUT', body: data });
      else await api('/api/reminders', { method: 'POST', body: data });
      render();
    },
  });
}

/* ================= 商品查询 ================= */
function openLookup() {
  openModal({
    title: '商品信息查询',
    wide: true,
    body: `<div class="lookup-box">
        <div class="lookup-row">
          <input class="search-input" id="lookup-input" placeholder="输入品牌 / 商品名 / 条码，如「渴望 六种鱼」">
          <button class="btn accent" id="lookup-go">${icon('search')}查询</button>
        </div>
        <p class="form-hint">优先匹配内置商品库，其次使用你配置的自定义 API，最后尝试 Open Food Facts。演示条码并非真实条码，按名称搜索更可靠。</p>
        <div class="lookup-results" id="lookup-results"></div>
      </div>`,
    onMount(root) {
      const input = $('#lookup-input', root);
      const results = $('#lookup-results', root);
      const run = async () => {
        const q = input.value.trim();
        if (!q) { toast('请输入查询内容', 'error'); return; }
        results.innerHTML = '<p class="muted small">查询中…</p>';
        try {
          const data = await api(`/api/lookup?q=${encodeURIComponent(q)}`);
          if (!data.found) {
            results.innerHTML = `<div class="empty" style="padding:26px 12px">
              <h3>没有找到商品</h3><p>可以直接手动填写，或换个关键词试试。</p>
              <button class="btn accent small" data-action="add-food">手动添加</button></div>`;
            return;
          }
          results.innerHTML = data.candidates.map((item) => `
            <div class="lookup-item">
              <div class="food-thumb" style="width:48px;height:48px;border-radius:12px" ${item.image ? `style="background-image:url('${esc(item.image)}')"` : ''}>${item.image ? '' : icon('bowl')}</div>
              <div class="info">
                <strong>${esc(item.brand)} ${esc(item.name)}</strong>
                <span>${esc(item.category || '未分类')} · ${esc(item.spec || '规格未知')}${item.price ? ` · 参考价 ¥${money(item.price)}` : ''}</span>
              </div>
              <button class="btn small accent" data-use="${esc(item.barcode || '')}">使用</button>
            </div>`).join('');
          $$('[data-use]', results).forEach((btn) => {
            btn.addEventListener('click', () => {
              const chosen = data.candidates.find((c) => String(c.barcode || '') === btn.dataset.use) || data.candidates[0];
              closeModal();
              foodForm(null, {
                brand: chosen.brand,
                name: chosen.name,
                category: chosen.category || '主粮',
                spec: chosen.spec,
                barcode: chosen.barcode || '',
                price: chosen.price,
                image: chosen.image || '',
              });
            });
          });
        } catch (err) {
          results.innerHTML = `<p class="muted small">${esc(err.message || '查询失败')}</p>`;
        }
      };
      $('#lookup-go', root).addEventListener('click', run);
      input.addEventListener('keydown', (event) => {
        if (event.key === 'Enter') { event.preventDefault(); run(); }
      });
    },
  });
}

/* ================= 快捷菜单 ================= */
function openQuickAdd() {
  openModal({
    title: '快速添加',
    body: `<div class="more-grid">
      <a href="#/foods" data-close>${icon('bowl')}添加食品</a>
      <a href="#/health" data-close>${icon('heart')}健康记录</a>
      <a href="#/supplies" data-close>${icon('box')}添加用品</a>
      <a href="#/daily" data-close>${icon('note')}日常记录</a>
      <a href="#/calendar" data-close>${icon('bell')}新建提醒</a>
      <a href="#/pets" data-close>${icon('paw')}宠物档案</a>
    </div>`,
  });
}

function openMoreMenu() {
  openModal({
    title: '更多功能',
    body: `<div class="more-grid">
      <a href="#/health" data-close>${icon('heart')}健康管理</a>
      <a href="#/supplies" data-close>${icon('box')}药品用品</a>
      <a href="#/calendar" data-close>${icon('calendar')}日历提醒</a>
      <a href="#/stats" data-close>${icon('chart')}开销统计</a>
      <a href="#/settings" data-close>${icon('settings')}设置与备份</a>
      <a href="#/pets" data-close>${icon('paw')}宠物档案</a>
    </div>`,
  });
}

/* ================= 操作 ================= */
const ACTIONS = {
  'quick-add': () => openQuickAdd(),
  'open-more': () => openMoreMenu(),
  reload: () => render(),

  'add-pet': () => petForm(),
  'edit-pet': (el) => {
    const pet = STATE.pets.find((item) => item.id === Number(el.dataset.id));
    if (pet) petForm(pet);
  },
  'delete-pet': async (el) => {
    const pet = STATE.pets.find((item) => item.id === Number(el.dataset.id));
    if (!pet) return;
    const ok = await confirmDialog(`确定删除「${pet.name}」吗？该宠物的食品、健康、日常与提醒记录会一并删除，且无法恢复。`);
    if (!ok) return;
    await api(`/api/pets/${pet.id}`, { method: 'DELETE' });
    await refreshPets();
    toast('已删除');
    if (location.hash.startsWith('#/pet/')) location.hash = '#/pets';
    else render();
  },

  'add-food': () => foodForm(),
  'edit-food': (el) => {
    const item = STATE.foods.find((food) => food.id === Number(el.dataset.id));
    if (item) foodForm(item);
  },
  'delete-food': async (el) => {
    const item = STATE.foods.find((food) => food.id === Number(el.dataset.id));
    if (!item) return;
    if (!await confirmDialog(`确定删除「${item.brand} ${item.name}」吗？`)) return;
    await api(`/api/foods/${item.id}`, { method: 'DELETE' });
    toast('已删除');
    render();
  },
  'open-food': (el) => {
    const item = STATE.foods.find((food) => food.id === Number(el.dataset.id));
    if (!item) return;
    openForm({
      title: `开封：${item.brand} ${item.name}`,
      wide: false,
      fields: [
        { name: 'opened_date', label: '开封日期', type: 'date' },
        { name: 'days_after_open', label: '开封后限用天数', type: 'number', min: 0, hint: '留空则沿用原有限用天数' },
      ],
      values: { opened_date: todayISO(), days_after_open: item.days_after_open ?? '' },
      submitLabel: '确认开封',
      onSubmit: async (data) => {
        await api(`/api/foods/${item.id}/open`, { method: 'POST', body: data });
        toast('已记录开封');
        render();
      },
    });
  },
  'consume-food': (el) => {
    const item = STATE.foods.find((food) => food.id === Number(el.dataset.id));
    if (!item) return;
    openForm({
      title: `消耗：${item.brand} ${item.name}`,
      wide: false,
      fields: [
        { name: 'amount', label: `本次消耗（${item.unit || '单位'}）`, type: 'number', step: '0.01', min: 0.01, required: true },
      ],
      values: { amount: '' },
      submitLabel: '记录消耗',
      hint: `当前剩余 ${item.quantity ?? 0}${item.unit || ''}`,
      onSubmit: async (data) => {
        await api(`/api/foods/${item.id}/consume`, { method: 'POST', body: { amount: Number(data.amount) } });
        toast('已更新剩余数量');
        render();
      },
    });
  },
  'food-filter': (el) => {
    STATE.foodFilter[el.dataset.kind] = el.dataset.value;
    render();
  },
  'lookup-food': () => openLookup(),

  'health-filter': (el) => {
    STATE.healthType = el.dataset.value;
    render();
  },
  'add-health': (el) => healthForm(null, el.dataset.type || ''),
  'edit-health': (el) => {
    const record = STATE.health.find((item) => item.id === Number(el.dataset.id));
    if (record) healthForm(record);
  },
  'delete-health': async (el) => {
    const record = STATE.health.find((item) => item.id === Number(el.dataset.id));
    if (!record) return;
    if (!await confirmDialog('确定删除这条健康记录吗？')) return;
    await api(`/api/health-records/${record.id}`, { method: 'DELETE' });
    toast('已删除');
    render();
  },
  'complete-health': (el) => {
    const record = STATE.health.find((item) => item.id === Number(el.dataset.id));
    if (!record) return;
    healthForm(null, record.type, {
      pet_id: record.pet_id,
      brand: record.brand,
      product_name: record.product_name,
      dosage: record.dosage,
      cycle_days: record.cycle_days,
      remind_days: record.remind_days,
      cost: record.cost,
      note: record.note,
      date: todayISO(),
      next_date: '',
    });
  },

  'add-supply': () => supplyForm(),
  'edit-supply': (el) => {
    const item = STATE.supplies.find((supply) => supply.id === Number(el.dataset.id));
    if (item) supplyForm(item);
  },
  'delete-supply': async (el) => {
    const item = STATE.supplies.find((supply) => supply.id === Number(el.dataset.id));
    if (!item) return;
    if (!await confirmDialog(`确定删除「${item.brand} ${item.name}」吗？`)) return;
    await api(`/api/supplies/${item.id}`, { method: 'DELETE' });
    toast('已删除');
    render();
  },
  'adjust-supply': async (el) => {
    const delta = Number(el.dataset.delta);
    await api(`/api/supplies/${el.dataset.id}/adjust`, { method: 'POST', body: { delta } });
    render();
  },
  'supply-filter': (el) => {
    STATE.supplyFilter.category = el.dataset.value;
    render();
  },
  'supply-status': (el) => {
    STATE.supplyFilter.status = el.dataset.value;
    render();
  },

  'add-daily': (el) => dailyForm(null, 'daily', el.dataset.pet || ''),
  'add-daily-type': (el) => dailyForm(null, el.dataset.type),
  'edit-daily': (el) => {
    const log = STATE.daily.find((item) => item.id === Number(el.dataset.id));
    if (log) dailyForm(log);
  },
  'delete-daily': async (el) => {
    const log = STATE.daily.find((item) => item.id === Number(el.dataset.id));
    if (!log) return;
    if (!await confirmDialog('确定删除这条日常记录吗？')) return;
    await api(`/api/daily/${log.id}`, { method: 'DELETE' });
    await refreshPets();
    toast('已删除');
    render();
  },
  'daily-filter': (el) => {
    STATE.dailyType = el.dataset.value;
    render();
  },

  'add-reminder': () => reminderForm(),
  'edit-reminder': (el) => {
    const item = STATE.reminders?.find((reminder) => reminder.id === Number(el.dataset.id));
    if (item) reminderForm(item);
    else reminderForm({ id: Number(el.dataset.id), title: '', remind_at: todayISO(), enabled: 1, channel: 'default' });
  },
  'delete-reminder': async (el) => {
    if (!await confirmDialog('确定删除这条提醒规则吗？')) return;
    await api(`/api/reminders/${el.dataset.id}`, { method: 'DELETE' });
    toast('已删除');
    render();
  },
  'test-reminder': async (el) => {
    const result = await api(`/api/reminders/${el.dataset.id}/test`, { method: 'POST' });
    const ok = (result.results || []).some((item) => item.ok);
    if (ok) toast('测试通知已发送');
    else toast((result.results && result.results[0] && result.results[0].message) || '发送失败，请检查通知配置', 'error');
  },

  'calendar-prev': () => {
    STATE.calendar = new Date(STATE.calendar.getFullYear(), STATE.calendar.getMonth() - 1, 1);
    render();
  },
  'calendar-next': () => {
    STATE.calendar = new Date(STATE.calendar.getFullYear(), STATE.calendar.getMonth() + 1, 1);
    render();
  },
  'calendar-today': () => {
    STATE.calendar = new Date();
    render();
  },
  'calendar-day': (el) => {
    const date = el.dataset.date;
    const events = STATE.calendarEvents.filter((event) => event.date === date);
    const body = events.length ? `<div class="day-sheet">${events.map((event) => `
      <div class="day-event ${event.level}">
        <span class="mark"></span>
        <div>
          <strong>${esc(event.title)}${event.pet_name ? ` · ${esc(event.pet_name)}` : ''}</strong>
          <span>${esc(event.subtitle || '')}</span>
        </div>
      </div>`).join('')}</div>` : `<p class="muted small">这一天没有安排，安安静静。</p>`;
    openModal({
      title: `${date.slice(0, 4)} 年 ${fmtDay(date)}`,
      body,
      footer: `<button class="btn ghost" data-close>关闭</button><button class="btn accent" id="day-add">新建提醒</button>`,
      onMount(root) {
        $('#day-add', root).addEventListener('click', () => {
          closeModal();
          reminderForm({ title: '', remind_at: date, enabled: 1, channel: 'default' });
        });
      },
    });
  },

  'stats-preset': (el) => {
    STATE.statsRange = rangeForPreset(el.dataset.preset);
    render();
  },
  'stats-custom': () => {
    STATE.statsRange = { ...(STATE.statsRange || rangeForPreset('month')), preset: 'custom' };
    render();
  },
  'stats-apply': () => {
    const start = $('#stat-start').value;
    const end = $('#stat-end').value;
    if (!start || !end) { toast('请选择开始和结束日期', 'error'); return; }
    if (start > end) { toast('开始日期不能晚于结束日期', 'error'); return; }
    STATE.statsRange = { start, end, label: '自定义', preset: 'custom' };
    render();
  },

  'save-settings': async () => {
    const payload = {
      notify_enabled: $('#set-notify').checked ? '1' : '0',
      bark_url: $('#set-bark').value.trim(),
      webhook_url: $('#set-webhook').value.trim(),
      webhook_method: $('#set-method').value,
      remind_advance_days: $('#set-advance').value.trim(),
      expiry_warn_days: $('#set-warn').value.trim(),
      food_runout_days: $('#set-runout').value.trim(),
      lookup_api: $('#set-lookup') ? $('#set-lookup').value.trim() : STATE.settings.lookup_api,
      auto_backup: $('#set-autobackup').checked ? '1' : '0',
      backup_keep: $('#set-keep').value.trim(),
    };
    STATE.settings = await api('/api/settings', { method: 'PUT', body: payload });
    toast('设置已保存');
    render();
  },
  'test-notify': async (el) => {
    const result = await api('/api/settings/test-notify', { method: 'POST', body: { channel: el.dataset.channel || 'default' } });
    const ok = (result.results || []).some((item) => item.ok);
    if (ok) toast('测试通知已发送');
    else toast((result.results && result.results[0] && result.results[0].message) || '发送失败，请检查配置', 'error');
  },
  'backup-now': async () => {
    await api('/api/backup/snapshots', { method: 'POST' });
    toast('快照已创建');
    render();
  },
  'backup-delete': async (el) => {
    if (!await confirmDialog(`确定删除备份「${el.dataset.name}」吗？`)) return;
    await api(`/api/backup/snapshots/${encodeURIComponent(el.dataset.name)}`, { method: 'DELETE' });
    toast('已删除');
    render();
  },
  'backup-import': () => {
    const input = $('#import-file');
    if (input) input.click();
  },
  'auth-register': async () => {
    const username = $('#auth-username').value.trim();
    const password = $('#auth-password').value;
    if ($('#auth-confirm').value !== password) throw new Error('两次密码不一致');
    await finishAuth(await api('/api/auth/register', { method: 'POST', body: { username, password } }));
  },
  'auth-login': async () => {
    const username = $('#auth-username').value.trim();
    const password = $('#auth-password').value;
    await finishAuth(await api('/api/auth/login', { method: 'POST', body: { username, password } }));
  },
  'auth-logout': async () => {
    await api('/api/auth/logout', { method: 'POST' });
    STATE.auth = { initialized: true, authenticated: false, username: '' };
    await renderAuth();
  },
};

/* ================= 认证界面 ================= */
function authScreen() {
  const registering = !STATE.auth.initialized;
  return `<section class="auth-wrap">
    <div class="auth-card card">
      <div class="auth-brand"><img src="/static/icons/icon.svg" alt=""><div><strong>喵居</strong><em>宠物管家</em></div></div>
      <h1>${registering ? '创建管理员账号' : '登录'}</h1>
      <p class="muted small">${registering
        ? '首次使用需要设置账号和密码，之后访问数据都需要登录。'
        : '请输入账号和密码继续。'}</p>
      <div class="auth-form">
        <label class="field"><span class="field-label">用户名</span><input id="auth-username" type="text" autocomplete="username" maxlength="32" placeholder="请输入用户名"></label>
        <label class="field"><span class="field-label">密码</span><input id="auth-password" type="password" autocomplete="${registering ? 'new-password' : 'current-password'}" placeholder="至少 8 位"></label>
        ${registering ? '<label class="field"><span class="field-label">确认密码</span><input id="auth-confirm" type="password" autocomplete="new-password" placeholder="再次输入密码"></label>' : ''}
        <button class="btn accent" type="button" data-action="${registering ? 'auth-register' : 'auth-login'}">${registering ? '注册并进入' : '登录'}</button>
      </div>
    </div>
  </section>`;
}

async function renderAuth() {
  document.body.classList.add('auth-mode');
  $('#view').innerHTML = authScreen();
}

async function enterApp() {
  document.body.classList.remove('auth-mode');
  try { await refreshPets(); } catch (err) { console.error(err); }
  try { await refreshSettings(); } catch (err) { console.error(err); }
  if (!location.hash || location.hash === '#/') location.hash = '#/dashboard';
  await render();
}

async function finishAuth(result) {
  STATE.auth = { initialized: true, authenticated: true, username: result.username };
  await enterApp();
}

/* ================= 路由 ================= */
async function routeView() {
  const raw = location.hash.replace(/^#\/?/, '') || 'dashboard';
  const [pathPart] = raw.split('?');
  const parts = pathPart.split('/').filter(Boolean);
  const name = parts[0] || 'dashboard';
  const navName = name === 'pet' ? 'pets' : name;
  $$('.nav a, .tabbar a').forEach((link) => {
    link.classList.toggle('active', link.dataset.route === navName);
  });

  switch (name) {
    case 'dashboard': return viewDashboard();
    case 'pets': return viewPets();
    case 'pet': return viewPetDetail(Number(parts[1]));
    case 'foods': return viewFoods();
    case 'health': return viewHealth();
    case 'supplies': return viewSupplies();
    case 'daily': return viewDaily();
    case 'calendar': return viewCalendar();
    case 'stats': return viewStats();
    case 'settings': return viewSettings();
    default: return viewDashboard();
  }
}

let rendering = false;
async function render() {
  if (rendering) return;
  rendering = true;
  const view = $('#view');
  STATE.mount = null;
  try {
    const html = await routeView();
    view.innerHTML = html;
    if (STATE.mount) STATE.mount();
  } catch (err) {
    console.error(err);
    view.innerHTML = `<div class="empty" style="margin-top:40px">
      ${icon('bell')}<h3>加载失败</h3><p>${esc(err.message || '请稍后再试')}</p>
      <button class="btn" data-action="reload">重试</button>
    </div>`;
  } finally {
    rendering = false;
  }
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

async function refreshPets() {
  STATE.pets = await api('/api/pets');
}

async function refreshSettings() {
  STATE.settings = await api('/api/settings');
}

/* ================= 事件绑定 ================= */
document.addEventListener('click', async (event) => {
  const target = event.target.closest('[data-action]');
  if (!target) return;
  const handler = ACTIONS[target.dataset.action];
  if (!handler) return;
  event.preventDefault();
  try {
    await handler(target);
  } catch (err) {
    console.error(err);
    toast(err.message || '操作失败', 'error');
  }
});

document.addEventListener('change', (event) => {
  if (event.target && event.target.id === 'weight-pet') {
    STATE.weightPet = event.target.value;
    render();
  }
});

window.addEventListener('hashchange', () => { render(); });

async function boot() {
  try {
    await refreshVersion();
  } catch (err) {
    console.error(err);
  }
  try {
    await refreshAuth();
  } catch (err) {
    console.error(err);
    STATE.auth = { initialized: true, authenticated: false, username: '' };
  }
  if (!STATE.auth.initialized || !STATE.auth.authenticated) {
    await renderAuth();
    return;
  }
  await enterApp();
}

boot();