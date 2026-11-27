/* Trang Tải video: dán link Douyin / Bilibili / Kuaishou / Xiaohongshu / Weibo / Xigua,
chỉ tải file MP4 gốc về máy, không dịch. Tải xong có thể đưa video vào quy trình dịch. */
import {
S, api, busy, detectPlatform, el, enc, fmtAgo, fmtDur, icon, platformBadge, pollSoon, queueListeners, reveal, runJob, toast,
} from './core.js';
import { QueueCard} from './home.js';

const dlName = (t) => (((t || 'video').replace(/[\\/:*?"<>|]/g, '').trim() || 'video').slice(0, 80) + '.mp4');

export async function viewDownload(main, alive) {
// ------------------------------------------------ ô nhập
const ta = el('textarea', {
class: 'drop-input', rows: 4, spellcheck: 'false', 'aria-label': 'Link video',
placeholder: 'Dán link, mỗi dòng một video\nhttps://www.bilibili.com/video/BV1xx411c7XX\nhttps://v.douyin.com/xxxx/\nhttps://v.kuaishou.com/xxxx',
oninput: () => updSources(),
onkeydown: (e) => {
if (e.key !== 'Enter' || e.shiftKey) return;
if (e.ctrlKey || e.metaKey) { e.preventDefault(); start(); return; }
// dán 1 link rồi nhấn Enter thì tải luôn, khỏi cần bấm nút
if (sources().length === 1 && ta.value.trim().split(/\r?\n/).length === 1) { e.preventDefault(); start(); }
},
});
const detected = el('div', { class: 'detected'});
const startBtn = el('button', { class: 'btn btn-primary btn-lg', onclick: () => start()}, icon('download'), 'Tải video');
const pasteBtn = el('button', {
class: 'btn btn-ghost', title: 'Dán từ clipboard', onclick: async () => {
try {
const t = await navigator.clipboard.readText();
if (t) { ta.value = (ta.value.trim()? ta.value.trimEnd() + '\n': '') + t.trim(); updSources(); ta.focus();}
} catch (_) { toast('Trình duyệt không cho đọc clipboard, hãy nhấn Ctrl+V vào ô nhập', 'warn');}
},
}, icon('paste'), 'Dán');

function sources() {
const out = [];
for (const line of ta.value.split(/\r?\n/)) {
const m = line.match(/https?:\/\/\S+/);
if (m) out.push(m[0].replace(/[.,;)]+$/, ''));
}
return [...new Set(out)];
}
function updSources() {
const src = sources();
const counts = {};
for (const s of src) { const p = detectPlatform(s) || 'web'; counts[p] = (counts[p] || 0) + 1;}
detected.replaceChildren(...Object.entries(counts).map(([p, n]) => el('span', { class: 'det'}, platformBadge(p), n > 1? el('span', { class: 'muted small', text: '×' + n}): null)));
if (!src.length) detected.append(el('span', { class: 'muted small', text: 'Douyin, Bilibili, Kuaishou, Xiaohongshu, Weibo, Xigua…'}));
startBtn.replaceChildren(icon('download'), src.length > 1? `Tải ${src.length} video`: 'Tải video');
}
async function start() {
const src = sources();
if (!src.length) { toast('Hãy dán ít nhất một link video', 'warn'); ta.focus(); return;}
await busy(startBtn, async () => {
const r = await api('POST', '/api/queue', { sources: src, kind: 'download'});
toast(`Đã thêm ${(r && r.qids && r.qids.length) || src.length} video vào hàng đợi tải`, 'success');
ta.value = '';
updSources();
pollSoon();
});
}

const drop = el('div', { class: 'drop'}, ta,
el('div', { class: 'drop-foot'}, detected, el('span', { class: 'grow'}), pasteBtn, startBtn));

// ------------------------------------------------ hàng đợi (chỉ mục tải video)
const qList = el('div', { class: 'queue-list'});
const qHead = el('div', { class: 'section-head'}, el('h2', { text: 'Đang tải'}), el('span', { class: 'grow'}));
const qWrap = el('section', { class: 'q-wrap', hidden: true}, qHead, qList);
const cards = new Map();
function renderQueue(items) {
const mine = items.filter((i) => i.kind === 'download');
const seen = new Set();
mine.forEach((it, i) => {
let c = cards.get(it.qid);
if (!c) { c = QueueCard(it); cards.set(it.qid, c);} else c.update(it);
seen.add(it.qid);
if (qList.children[i]!== c.root) qList.insertBefore(c.root, qList.children[i] || null);
});
for (const [q, c] of cards) if (!seen.has(q)) { c.root.remove(); cards.delete(q);}
qWrap.hidden =!mine.length;
}

// ------------------------------------------------ đã tải xong
const doneList = el('div', {});
const doneWrap = el('section', { class: 'q-wrap', hidden: true},
el('div', { class: 'section-head'}, el('h2', { text: 'Đã tải'}), el('span', { class: 'grow'}),
el('a', { class: 'btn btn-sm btn-ghost', href: '#/library'}, 'Xem tất cả', icon('next'))),
doneList);
async function loadDone() {
try {
const jobs = (await api('GET', '/api/jobs')).jobs || [];
if (!alive()) return;
const done = jobs.filter((j) => j.stages && j.stages.download).slice(0, 12);
doneWrap.hidden =!done.length;
doneList.replaceChildren(...done.map((j) => el('div',
{ style: { display: 'flex', gap: '10px', alignItems: 'center', padding: '8px 2px', borderBottom: '1px solid var(--line, rgba(128,128,128,.18))'}},
platformBadge(j.platform || 'web'),
el('div', { style: { display: 'flex', flexDirection: 'column', minWidth: 0}},
el('span', { style: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap'}, text: j.title_vi || j.title || j.id, title: j.title_vi || j.title || j.id}),
el('span', { class: 'dim small', text: [j.duration? fmtDur(j.duration): '', fmtAgo(j.created)].filter(Boolean).join(' · ')})),
el('span', { class: 'grow'}),
el('a', { class: 'btn btn-sm btn-primary', href: `/api/jobs/${enc(j.id)}/media/source.mp4`, download: dlName(j.title_vi || j.title)}, icon('download'), 'Tải MP4'),
el('button', { class: 'btn btn-sm', onclick: (e) => busy(e.currentTarget, async () => { await runJob(j.id, null); toast('Đã thêm vào hàng đợi để dịch + lồng tiếng', 'success');})}, icon('play'), 'Dịch + lồng tiếng'),
el('button', { class: 'btn btn-sm btn-ghost', onclick: () => reveal(j.id)}, icon('folder'), 'Thư mục'))));
} catch (_) { /* không ảnh hưởng trang */}
}

main.append(
el('div', { class: 'home'},
el('header', { class: 'hero'},
el('div', { class: 'eyebrow', text: 'Tải video về máy'}),
el('h1', { text: 'Dán link. Chỉ tải, không dịch.'}),
el('p', { class: 'hero-sub', text: 'Tải video gốc từ Douyin, Bilibili, Kuaishou, Xiaohongshu, Weibo, Xigua về máy dưới dạng MP4. Tải xong có thể bấm “Dịch + lồng tiếng” để đưa video đó vào quy trình dịch như bình thường.'})),
el('div', { class: 'banner banner-plain'}, icon('key'),
el('div', {}, el('b', { text: 'Douyin không cần cookie nếu máy đã cài f2 (chạy: .venv\\Scripts\\python.exe -m pip install f2). '}),
'Chưa cài f2 thì Douyin cần cookie — vào ', el('a', { href: '#/settings', text: 'Cài đặt'}),
' → mục “Tải video & nhận dạng” để dán file cookies.txt hoặc chọn đọc cookie từ trình duyệt. Xiaohongshu đôi khi cũng cần cookie với video bị hạn chế; Kuaishou, Bilibili, Weibo, Xigua thường tải được ngay với video công khai.')),
drop,
qWrap,
doneWrap));

updSources();
renderQueue(S.queue);
loadDone();
let doneCount = S.queue.filter((i) => i.state === 'done').length;
const seenStates = new Map();
const onQ = (items) => {
renderQueue(items);
// tải xong / tải lỗi đều báo toast rõ ràng, kể cả khi đang nhìn thẳng vào trang
for (const it of items) {
if (it.kind !== 'download') continue;
const prev = seenStates.get(it.qid);
if ((it.state === 'done' || it.state === 'error') && (prev === 'queued' || prev === 'running')) {
if (it.state === 'done' && it.job) {
toast(`Đã tải xong: ${it.title || it.job}`, 'success', { actions: [{ label: 'Tải MP4 về máy', primary: true, onClick: () => {
const a = document.createElement('a');
a.href = `/api/jobs/${enc(it.job)}/media/source.mp4`;
a.download = dlName(it.title);
document.body.appendChild(a);
a.click();
a.remove();
} }] });
} else {
toast(`Tải lỗi: ${String(it.error || it.message || 'Lỗi không rõ').split('\n')[0].slice(0, 160)}`, 'error');
}
}
seenStates.set(it.qid, it.state);
}
const n = items.filter((i) => i.state === 'done').length;
if (n!== doneCount) { doneCount = n; loadDone();}
};
queueListeners.add(onQ);
setTimeout(() => ta.focus(), 50);
const tick = setInterval(() => { for (const c of cards.values()) if (c.item.state === 'running') c.update(c.item);}, 1000);
return () => { queueListeners.delete(onQ); clearInterval(tick);};
}
