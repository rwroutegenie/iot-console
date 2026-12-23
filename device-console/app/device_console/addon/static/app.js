'use strict';
// All URLs are relative so the page works under the Home Assistant ingress prefix.

const $ = (id) => document.getElementById(id);
const state = {
  nodes: [], types: [], status: {}, selected: null, connected: null,
  expanded: new Set(JSON.parse(localStorage.getItem('expanded') || '[]')),
};

async function api(method, path, body) {
  const options = { method, headers: {} };
  if (body !== undefined) {
    options.headers['Content-Type'] = 'application/json';
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) { throw new Error(data.error || response.statusText); }
  return data;
}

function saveExpanded() {
  localStorage.setItem('expanded', JSON.stringify([...state.expanded]));
}

function flatten(nodes, out = []) {
  for (const node of nodes) {
    out.push(node);
    if (node.children) { flatten(node.children, out); }
  }
  return out;
}
const findNode = (id) => flatten(state.nodes).find((n) => n.id === id);

// ---------- tree rendering ----------

function render() {
  const root = $('tree');
  root.textContent = '';
  for (const node of state.nodes) { root.appendChild(renderNode(node)); }
}

function renderNode(node) {
  const wrap = document.createElement('div');
  const row = document.createElement('div');
  row.className = 'node' + (state.selected === node.id ? ' selected' : '');
  row.draggable = true;
  row.dataset.id = node.id;
  row.dataset.kind = node.kind;
  if (node.kind === 'group') {
    const open = state.expanded.has(node.id);
    row.append(span('twist', open ? '\u25BE' : '\u25B8'), span('', '\uD83D\uDCC1'), span('dname', node.name));
    wrap.appendChild(row);
    if (open) {
      const kids = document.createElement('div');
      kids.className = 'children';
      for (const child of node.children) { kids.appendChild(renderNode(child)); }
      wrap.appendChild(kids);
    }
  } else {
    const st = state.connected === node.id ? 'connected' : ((state.status[node.id] || {}).state || 'unknown');
    const badge = span('badge t-' + node.type, node.type.charAt(0).toUpperCase());
    badge.title = node.type;
    const dot = span('dot ' + st, '');
    dot.title = st;
    row.append(span('twist', ''), badge, span('dname', node.name), span('dhost', node.host + ':' + node.port), dot);
    wrap.appendChild(row);
  }
  row.addEventListener('click', () => select(node));
  row.addEventListener('dblclick', () => { if (node.kind === 'device') { connect(node); } else { toggle(node); } });
  row.addEventListener('contextmenu', (event) => { event.preventDefault(); select(node); showMenu(event, node); });
  row.addEventListener('dragstart', (event) => { event.dataTransfer.setData('text/plain', node.kind + ':' + node.id); });
  row.addEventListener('dragover', (event) => { event.preventDefault(); row.classList.add('dragover'); });
  row.addEventListener('dragleave', () => row.classList.remove('dragover'));
  row.addEventListener('drop', (event) => { event.preventDefault(); event.stopPropagation(); row.classList.remove('dragover'); onDrop(event, node); });
  return wrap;
}

function span(cls, text) {
  const el = document.createElement('span');
  if (cls) { el.className = cls; }
  el.textContent = text;
  return el;
}

function select(node) {
  state.selected = node.id;
  render();
}

function toggle(node) {
  if (state.expanded.has(node.id)) { state.expanded.delete(node.id); } else { state.expanded.add(node.id); }
  saveExpanded();
  render();
}

function parentGroupOf(id) {
  for (const node of flatten(state.nodes)) {
    if (node.children && node.children.some((c) => c.id === id)) { return node.id; }
  }
  return null;
}

async function onDrop(event, target) {
  const [kind, id] = (event.dataTransfer.getData('text/plain') || ':').split(':');
  if (!id || id === target.id) { return; }
  const groupId = target.kind === 'group' ? target.id : parentGroupOf(target.id);
  await moveTo(kind, id, groupId);
}

async function moveTo(kind, id, groupId) {
  try {
    if (kind === 'group') { await api('PATCH', 'api/groups/' + id, { parent_id: groupId }); }
    else { await api('PATCH', 'api/devices/' + id, { group_id: groupId }); }
    if (groupId) { state.expanded.add(groupId); saveExpanded(); }
    await loadTree();
  } catch (error) { alert(error.message); }
}

$('tree').addEventListener('dragover', (event) => event.preventDefault());
$('tree').addEventListener('drop', (event) => {
  event.preventDefault();
  const [kind, id] = (event.dataTransfer.getData('text/plain') || ':').split(':');
  if (id) { moveTo(kind, id, null); }
});

// ---------- context menu ----------

function showMenu(event, node) {
  const menu = $('menu');
  menu.textContent = '';
  const add = (label, action) => {
    const item = document.createElement('div');
    item.textContent = label;
    item.addEventListener('click', () => { hideMenu(); action(); });
    menu.appendChild(item);
  };
  const sep = () => menu.appendChild(document.createElement('hr'));
  if (node.kind === 'device') {
    add('Connect', () => connect(node));
    add('Disconnect', () => disconnect());
    add('Open in external browser', () => window.open('device/' + node.id + (node.path || '/'), '_blank'));
    sep();
    add('Edit\u2026', () => editDevice(node));
    add('Delete', () => deleteNode(node));
    sep();
    add('Refresh status', () => checkStatus(node));
  } else {
    add('Add device here\u2026', () => editDevice(null, node.id));
    add('Add subgroup\u2026', () => addGroup(node.id));
    sep();
    add('Rename\u2026', () => renameGroup(node));
    add('Delete', () => deleteNode(node));
  }
  menu.classList.remove('hidden');
  menu.style.left = Math.min(event.clientX, window.innerWidth - 210) + 'px';
  menu.style.top = Math.min(event.clientY, window.innerHeight - 220) + 'px';
}
function hideMenu() { $('menu').classList.add('hidden'); }
document.addEventListener('click', hideMenu);
document.addEventListener('keydown', (event) => { if (event.key === 'Escape') { hideMenu(); } });

// ---------- connect / navigate ----------

function proxyUrl(device, path) {
  return 'device/' + device.id + (path || device.path || '/');
}

function connect(device) {
  state.connected = device.id;
  state.selected = device.id;
  $('frame').src = proxyUrl(device);
  $('placeholder').classList.add('hidden');
  $('st-conn').textContent = 'Connected: ' + device.name + ' (' + device.scheme + '://' + device.host + ':' + device.port + ')';
  render();
}

function disconnect() {
  state.connected = null;
  $('frame').src = 'about:blank';
  $('placeholder').classList.remove('hidden');
  $('address').value = '';
  $('st-conn').textContent = 'Not connected';
  render();
}

function currentDevice() { return state.connected ? findNode(state.connected) : null; }

function devicePathOf(href) {
  const marker = '/device/' + state.connected;
  const url = new URL(href, location.href);
  const at = url.pathname.indexOf(marker);
  if (at < 0) { return null; }
  return (url.pathname.slice(at + marker.length) || '/') + url.search + url.hash;
}

$('frame').addEventListener('load', () => {
  const device = currentDevice();
  if (!device) { return; }
  try {
    const path = devicePathOf($('frame').contentWindow.location.href);
    if (path !== null) { $('address').value = path; }
  } catch (error) { /* cross-origin page: leave the address alone */ }
});

$('address').addEventListener('keydown', (event) => {
  if (event.key !== 'Enter') { return; }
  const device = currentDevice();
  if (!device) { return; }
  let text = $('address').value.trim();
  const origin = device.scheme + '://' + device.host + ':' + device.port;
  if (text.startsWith(origin)) { text = text.slice(origin.length) || '/'; }
  if (!text.startsWith('/')) { text = '/' + text; }
  $('frame').src = proxyUrl(device, text);
});

const frameCall = (fn) => { try { fn($('frame').contentWindow); } catch (error) { /* ignore */ } };
$('nav-back').addEventListener('click', () => frameCall((w) => w.history.back()));
$('nav-forward').addEventListener('click', () => frameCall((w) => w.history.forward()));
$('nav-reload').addEventListener('click', () => frameCall((w) => w.location.reload()));
$('nav-newtab').addEventListener('click', () => {
  const device = currentDevice();
  if (device) { window.open(proxyUrl(device, $('address').value || undefined), '_blank'); }
});
document.addEventListener('keydown', (event) => {
  if (event.key === 'F5' && state.connected) { event.preventDefault(); $('nav-reload').click(); }
  if (event.altKey && event.key === 'ArrowLeft') { $('nav-back').click(); }
  if (event.altKey && event.key === 'ArrowRight') { $('nav-forward').click(); }
  if (event.key === 'Delete' && state.selected && document.activeElement === document.body) {
    const node = findNode(state.selected);
    if (node) { deleteNode(node); }
  }
});

// ---------- status ----------

async function checkStatus(device) {
  try {
    const result = await api('POST', 'api/devices/' + device.id + '/status');
    state.status[device.id] = { state: result.ok ? 'online' : 'offline' };
    const when = new Date(result.checked_at * 1000).toLocaleTimeString();
    const detail = result.ok ? Math.round(result.latency_ms) + ' ms' : result.error;
    $('st-check').textContent = 'Last check ' + when + ': ' + device.name + ' ' + (result.ok ? 'online' : 'offline') + ' (' + detail + ')';
  } catch (error) { state.status[device.id] = { state: 'unknown' }; }
  render();
}

async function checkAll() {
  const devices = flatten(state.nodes).filter((n) => n.kind === 'device');
  await Promise.all(devices.map((d) => checkStatus(d)));
}

// ---------- editing ----------

async function loadTree() {
  const data = await api('GET', 'api/tree');
  state.nodes = data.nodes;
  render();
}

function groupOptions(nodes, depth, out) {
  for (const node of nodes) {
    if (node.kind === 'group') {
      out.push([node.id, '\u00A0\u00A0'.repeat(depth) + node.name]);
      groupOptions(node.children, depth + 1, out);
    }
  }
  return out;
}

function editDevice(device, groupId) {
  const form = $('form-device');
  $('dlg-device-title').textContent = device ? 'Edit device' : 'Add device';
  $('dlg-device-error').textContent = '';
  form.elements.type.textContent = '';
  for (const item of state.types) { form.elements.type.add(new Option(item.label, item.value)); }
  form.elements.group_id.textContent = '';
  form.elements.group_id.add(new Option('(none)', ''));
  for (const [id, label] of groupOptions(state.nodes, 0, [])) { form.elements.group_id.add(new Option(label, id)); }
  const values = device || { name: '', type: 'generic', host: '', port: 80, scheme: 'http', path: '', group_id: groupId || '', notes: '', credentials_ref: '' };
  for (const key of ['name', 'type', 'host', 'port', 'scheme', 'path', 'group_id', 'notes', 'credentials_ref']) {
    form.elements[key].value = values[key] === null ? '' : values[key];
  }
  form.dataset.editId = device ? device.id : '';
  $('dlg-device').showModal();
}

$('form-device').addEventListener('submit', async (event) => {
  const form = event.target;
  if (event.submitter && event.submitter.value !== 'ok') { return; }
  event.preventDefault();
  const body = {};
  for (const key of ['name', 'type', 'host', 'scheme', 'path', 'notes', 'credentials_ref']) { body[key] = form.elements[key].value; }
  body.port = Number(form.elements.port.value);
  body.group_id = form.elements.group_id.value || null;
  try {
    if (form.dataset.editId) { await api('PATCH', 'api/devices/' + form.dataset.editId, body); }
    else { await api('POST', 'api/devices', body); }
    $('dlg-device').close();
    await loadTree();
  } catch (error) { $('dlg-device-error').textContent = error.message; }
});

async function addGroup(parentId) {
  const name = prompt('Group name (for example Lounge, Garage, Office):');
  if (!name) { return; }
  try {
    await api('POST', 'api/groups', { name, parent_id: parentId || null });
    if (parentId) { state.expanded.add(parentId); saveExpanded(); }
    await loadTree();
  } catch (error) { alert(error.message); }
}

async function renameGroup(node) {
  const name = prompt('New group name:', node.name);
  if (!name) { return; }
  try { await api('PATCH', 'api/groups/' + node.id, { name }); await loadTree(); } catch (error) { alert(error.message); }
}

async function deleteNode(node) {
  const what = node.kind === 'group' ? 'group "' + node.name + '" and everything in it' : 'device "' + node.name + '"';
  if (!confirm('Delete ' + what + '? This cannot be undone.')) { return; }
  try {
    if (node.kind === 'group') { await api('DELETE', 'api/groups/' + node.id); }
    else { await api('DELETE', 'api/devices/' + node.id); }
    if (state.connected && !findNodeAfterDelete(node)) { disconnect(); }
    await loadTree();
  } catch (error) { alert(error.message); }
}
function findNodeAfterDelete(node) {
  if (node.kind === 'device') { return state.connected !== node.id; }
  return !(node.children || []).some((c) => flatten([c]).some((n) => n.id === state.connected));
}

// ---------- help / settings ----------

async function showHelp() {
  $('dlg-help').showModal();
  await loadHelp('');
}
async function loadHelp(query) {
  const pages = await api('GET', 'api/help?q=' + encodeURIComponent(query));
  const body = $('help-body');
  body.textContent = '';
  if (!pages.length) { body.textContent = 'No help pages match.'; }
  for (const page of pages) {
    const title = document.createElement('h4');
    title.textContent = page.title;
    const pre = document.createElement('pre');
    pre.textContent = page.markdown;
    body.append(title, pre);
  }
}
$('help-search').addEventListener('input', (event) => loadHelp(event.target.value));
$('help-close').addEventListener('click', () => $('dlg-help').close());
$('settings-close').addEventListener('click', () => $('dlg-settings').close());
$('btn-help').addEventListener('click', showHelp);
$('btn-settings').addEventListener('click', async () => {
  const settings = await api('GET', 'api/settings');
  $('settings-body').textContent = JSON.stringify(settings, null, 2);
  $('dlg-settings').showModal();
});
$('btn-add-group').addEventListener('click', () => addGroup(null));
$('btn-add-device').addEventListener('click', () => {
  const node = state.selected ? findNode(state.selected) : null;
  editDevice(null, node && node.kind === 'group' ? node.id : null);
});
$('btn-refresh').addEventListener('click', checkAll);

(async function init() {
  try {
    state.types = await api('GET', 'api/types');
    await loadTree();
    checkAll();
    setInterval(checkAll, 60000);
  } catch (error) { $('st-conn').textContent = 'Error: ' + error.message; }
})();
