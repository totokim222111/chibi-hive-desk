'use strict';

const get = id => document.getElementById(id);
const tabs = Array.from(document.querySelectorAll('[role="tab"]'));
const wings = document.querySelector('.wing-toggle');
const field = get('field');
const host = window.parent !== window ? window.sidecar : null;
const preview = new URLSearchParams(location.search).get('demo') === '1' && !host;
const labels = { working: '작업 중', waiting: '대기 중', killed: '종료', needs_you: '응답 필요' };
const roleNames = {
  coordinator: '조율', leader: '조율', coder: '구현', implementer: '구현',
  researcher: '조사', reviewer: '검수', tester: '검수', worker: '작업자',
};
let current = null;
let currentSignature = '';
let anchors = new Map();
let noticeTimer;

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}

function enableTab(tab, focus) {
  for (const choice of tabs) {
    const on = choice === tab;
    choice.setAttribute('aria-selected', String(on));
    choice.tabIndex = on ? 0 : -1;
    get(choice.getAttribute('aria-controls')).hidden = !on;
  }
  if (focus) tab.focus();
  if (tab.id === 'stage-tab') drawRoutes();
}

for (const [index, tab] of tabs.entries()) {
  tab.addEventListener('click', () => enableTab(tab, false));
  tab.addEventListener('keydown', event => {
    const offsets = { ArrowLeft: index - 1, ArrowRight: index + 1, Home: 0, End: tabs.length - 1 };
    if (!(event.key in offsets)) return;
    event.preventDefault();
    enableTab(tabs[(offsets[event.key] + tabs.length) % tabs.length], true);
  });
}

function announce(text) {
  const notice = get('notice');
  notice.textContent = text;
  notice.hidden = false;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { notice.hidden = true; }, 4200);
}

function jump(member) {
  if (host?.ui && member.conversation_id) {
    host.ui.toggleConversation(member.conversation_id);
  } else {
    announce(member.name + ' · ' + (member.activity || labels[member.status]));
  }
}

wings.addEventListener('click', () => {
  const enabled = wings.getAttribute('aria-pressed') !== 'true';
  wings.setAttribute('aria-pressed', String(enabled));
  field.classList.toggle('wings-on', enabled);
});
field.classList.add('wings-on');

function character(member, index) {
  const model = (member.model || '').toLowerCase();
  if (member.coordinator || model.includes('gemini')) return 'gemhwang';
  if (model.includes('claude')) return 'claude';
  if (/codex|gpt|openai/.test(model)) return 'chatjip';
  return ['gemhwang', 'claude', 'chatjip'][index % 3];
}

function roleFor(member) {
  return roleNames[member.role?.toLowerCase()] || member.role || (member.coordinator ? '조율' : '작업자');
}

function drawActors(members) {
  const featured = members.slice(0, 7);
  const mobile = field.clientWidth < 510;
  const slots = mobile
    ? [[50, 20], [25, 52], [75, 52], [17, 82], [50, 82], [83, 82], [50, 52]]
    : [[50, 25], [20, 52], [80, 52], [35, 80], [65, 80], [14, 82], [86, 82]];
  if (featured.length <= 4 && !mobile) slots[3] = [50, 79];
  if (featured.length <= 4 && mobile) slots[3] = [50, 82];
  anchors = new Map();
  const nodes = featured.map((member, index) => {
    const position = slots[index];
    anchors.set(member.conversation_id, position);
    const actor = element('button', 'actor' + (member.coordinator ? ' coordinator' : ''));
    actor.type = 'button';
    actor.dataset.status = member.status;
    actor.dataset.member = member.conversation_id;
    actor.style.setProperty('--x', position[0] + '%');
    actor.style.setProperty('--y', position[1] + '%');
    actor.style.setProperty('--delay', '-' + (index * 390) + 'ms');
    const activity = member.activity || labels[member.status] || '대기 중';
    if (index < 4) actor.append(element('span', 'bubble', activity));
    const figure = element('span', 'figure');
    const image = element('img');
    image.alt = '';
    const motion = { working: 'working', needs_you: 'alert', waiting: 'idle', killed: 'sleep' };
    image.src = '/api/avatar/' + character(member, index) + '/' + (motion[member.status] || 'idle');
    figure.append(image);
    const identity = element('span', 'identity');
    if (member.status === 'needs_you' || member.unread_posts) {
      const signal = element('span', 'signal' + (member.status === 'needs_you' ? ' urgent' : ''), '!');
      signal.setAttribute('aria-hidden', 'true');
      identity.append(signal);
    }
    identity.append(document.createTextNode(member.name));
    actor.append(figure, identity, element('span', 'role', roleFor(member)));
    actor.setAttribute('aria-label', member.name + ', ' + roleFor(member) + ', ' + (labels[member.status] || activity));
    actor.title = activity;
    actor.addEventListener('click', () => jump(member));
    return actor;
  });
  const focused = document.activeElement?.dataset.member;
  get('actors').replaceChildren(...(nodes.length ? nodes : [element('p', 'empty', '표시할 팀 작업이 없어요.')]));
  if (focused && !get('stage').hidden) nodes.find(node => node.dataset.member === focused)?.focus({ preventScroll: true });
  drawRoutes();
}

function drawRoutes() {
  if (get('stage').hidden || !current) return;
  const svg = get('routes');
  const { clientWidth: width, clientHeight: height } = field;
  svg.setAttribute('viewBox', '0 0 ' + width + ' ' + height);
  const nodes = [];
  const edges = (current.edges || []).slice(-12);
  const now = Date.now() / 1000;
  const ns = 'http://www.w3.org/2000/svg';
  edges.forEach((edge, index) => {
    const start = anchors.get(edge.from);
    const end = anchors.get(edge.to);
    if (!start || !end || start === end) return;
    const [x, y] = [start[0] * width / 100, start[1] * height / 100];
    const [x2, y2] = [end[0] * width / 100, end[1] * height / 100];
    const length = Math.hypot(x2 - x, y2 - y) || 1;
    const bend = Math.min(54, length * .31);
    const controlX = (x + x2) / 2 - (y2 - y) / length * bend;
    const controlY = (y + y2) / 2 + (x2 - x) / length * bend;
    const d = ['M', x, y, 'Q', controlX, controlY, x2, y2].join(' ');
    const route = document.createElementNS(ns, 'path');
    route.setAttribute('d', d);
    route.setAttribute('class', 'arc');
    nodes.push(route);
    const fresh = edge.timestamp && now - edge.timestamp < 65;
    if (!current.active || !(current.demo || fresh) || index < edges.length - 4) return;
    const courier = document.createElementNS(ns, 'g');
    courier.classList.add('courier');
    if (current.demo) courier.classList.add('courier-demo');
    courier.style.offsetPath = 'path("' + d + '")';
    courier.style.animationDelay = index * .43 + 's';
    const trail = document.createElementNS(ns, 'path');
    trail.setAttribute('d', 'M-13 0h5 M-10 4h4');
    trail.setAttribute('class', 'courier-trail');
    const letter = document.createElementNS(ns, 'path');
    letter.setAttribute('d', 'M-5-4h10v8h-10z M-5-4 0 0 5-4');
    letter.setAttribute('class', 'courier-letter');
    courier.append(trail, letter);
    nodes.push(courier);
  });
  svg.replaceChildren(...nodes);
}

function relativeTime(seconds) {
  const age = Math.max(0, Math.floor(Date.now() / 1000 - seconds));
  if (!seconds) return '';
  if (age < 60) return '방금';
  if (age < 3600) return Math.floor(age / 60) + '분 전';
  if (age < 86400) return Math.floor(age / 3600) + '시간 전';
  return Math.floor(age / 86400) + '일 전';
}

function drawBoard(posts) {
  const nodes = [...posts].reverse().map(post => {
    const row = element('li', 'feed');
    row.append(element('strong', '', post.author || '팀원'), element('time', '', relativeTime(post.timestamp)),
      element('p', '', post.text));
    return row;
  });
  get('posts').replaceChildren(...(nodes.length ? nodes : [element('li', 'empty', '아직 보드에 올라온 글이 없어요.')]));
}

function drawRoster(members) {
  const focused = document.activeElement?.dataset.rosterMember;
  const nodes = members.map(member => {
    const row = element('li', 'member-row');
    const name = element('button', '', member.name + ' · ' + roleFor(member));
    name.type = 'button';
    name.dataset.rosterMember = member.conversation_id;
    name.addEventListener('click', () => jump(member));
    row.append(name, element('span', 'row-status' + (member.status === 'needs_you' ? ' urgent' : ''),
      (member.status === 'needs_you' ? '! ' : '') + (labels[member.status] || '대기 중')));
    if (member.activity) row.append(element('p', '', member.activity));
    return row;
  });
  get('roster').replaceChildren(...(nodes.length ? nodes : [element('li', 'empty', '표시할 팀원이 없어요.')]));
  if (focused && !get('members').hidden) {
    nodes.map(row => row.firstChild).find(button => button.dataset.rosterMember === focused)?.focus({ preventScroll: true });
  }
}

function draw(data) {
  const signature = JSON.stringify(data);
  if (signature === currentSignature) return;
  current = data;
  currentSignature = signature;
  const members = (data.members || []).slice().sort((a, b) => Number(!!b.coordinator) - Number(!!a.coordinator));
  const active = members.filter(m => m.status === 'working').length;
  const waiting = members.filter(m => m.status === 'needs_you').length;
  const detail = [members.length + '명', active + '명 작업 중'];
  if (waiting) detail.push(waiting + '명 응답 대기');
  get('summary').textContent = data.unavailable ? '팀 작업 기록을 읽을 수 없어요.'
    : members.length ? (data.demo ? '데모 · ' : '') + detail.join(' · ') : '최근 팀 작업이 없어요.';
  wings.hidden = !members.length;
  drawActors(members);
  drawBoard(data.posts || []);
  drawRoster(members);
  get('narration').textContent = data.summary || '';
  get('narration').hidden = !data.summary;
}

const request = (url, options) => host ? host.fetch(url, options) : fetch(url, options);

async function readSwarm() {
  const query = new URLSearchParams();
  if (preview) query.set('demo', '1');
  if (host?.conversationId) query.set('conversation', host.conversationId);
  try {
    const response = await request('/api/swarm?' + query, { cache: 'no-store' });
    if (!response.ok) throw new Error('Unavailable');
    draw(await response.json());
  } catch {
    if (!current || current.unavailable) draw({ unavailable: true });
  } finally {
    if (!preview) setTimeout(readSwarm, 1700);
  }
}

async function pollFocus() {
  if (!host?.ui) return;
  try {
    if (document.visibilityState === 'visible') {
      const result = await host.fetch('/api/pending-focus', { cache: 'no-store' });
      if (result.ok) {
        const queue = (await result.json()).requests || [];
        const item = queue.at(-1);
        if (item && document.visibilityState === 'visible') {
          // Claim once; multiple open panes cannot both toggle the same conversation.
          const ack = await host.fetch('/api/pending-focus/ack', {
            method: 'POST',
            body: JSON.stringify({ request_id: item.request_id }),
          });
          if (ack.ok && (await ack.json()).ok) host.ui.toggleConversation(item.conversation_id);
        }
      }
    }
  } catch {
    // Queue entries expire if the desktop or the host pane is unavailable.
  } finally {
    setTimeout(pollFocus, 750);
  }
}

let narrow = field.clientWidth < 510;
new ResizeObserver(() => {
  const next = field.clientWidth < 510;
  if (narrow !== next && current && !get('stage').hidden) {
    narrow = next;
    const members = (current.members || []).slice().sort((a, b) => Number(!!b.coordinator) - Number(!!a.coordinator));
    drawActors(members);
  } else {
    drawRoutes();
  }
}).observe(field);
readSwarm();
pollFocus();
