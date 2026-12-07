const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const rp = n => 'Rp' + Math.round(n).toLocaleString('id-ID');
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const ALERGEN = ['kacang', 'susu', 'telur', 'gluten', 'kedelai', 'ikan', 'udang'];
const DIET = { semua: 'Semua jenis', vegetarian: 'Vegetarian', tanpa_daging_merah: 'Tanpa daging sapi' };
const BIRU = ['#2f5fcc', '#6f9bff', '#b9ccff'];
const S = { input: null, hasil: null, foods: [], hidden: 0, menu: null };

async function api(path, body, method) {
    const o = { method: method || (body ? 'POST' : 'GET'), headers: { 'Content-Type': 'application/json' } };
    if (body) o.body = JSON.stringify(body);
    const r = await fetch(path, o), d = await r.json();
    if (!r.ok) throw new Error(d.error || 'Terjadi kesalahan');
    return d;
}

/* koneksi ke Python */
api('/api/ping').then(() => { $('#dot').className = 'on'; $('#stat').textContent = 'Terhubung ke Python'; })
    .catch(() => { $('#dot').className = 'off'; $('#stat').textContent = 'Server Python belum jalan'; });

/* navigasi antar halaman */
const PAGES = ['input', 'hasil', 'db', 'rek', 'keluar'];
function go(p) {
    PAGES.forEach(x => $('#page-' + x).hidden = x !== p);
    window.scrollTo({ top: 0, behavior: 'smooth' });
    if (p === 'db') loadDb();
    if (p === 'rek') { if (!S.menu) buatMenu(); loadLog(); }
}
document.addEventListener('click', e => { const b = e.target.closest('[data-go]'); if (b) go(b.dataset.go); });

/* 1. input */
$('#checks').innerHTML = ALERGEN.map(a => `<label><input type="checkbox" value="${a}"> ${a}</label>`).join('');
const alergiList = () => [...$$('#checks input:checked').map(c => c.value),
...$('#alergiLain').value.split(',').map(s => s.trim().toLowerCase()).filter(Boolean)];

$('#form').addEventListener('submit', async e => {
    e.preventDefault(); $('#err').textContent = '';
    try {
        const d = await api('/api/bmi', {
            berat: $('#berat').value, tinggi: $('#tinggi').value, usia: $('#usia').value,
            jk: $('#jk').value, aktivitas: $('#aktivitas').value
        });
        S.input = { diet: $('#diet').value, alergi: alergiList() };
        S.hasil = d; S.menu = null; S.foods = [];
        renderHasil(); go('hasil');
    } catch (err) { $('#err').textContent = err.message; }
});

/* grafik */
function donut(segs, center) {
    const R = 52, C = 2 * Math.PI * R, tot = segs.reduce((a, s) => a + s.v, 0) || 1; let off = 0;
    const arcs = segs.map(s => {
        const len = s.v / tot * C;
        const el = `<circle cx="70" cy="70" r="${R}" fill="none" stroke="${s.c}" stroke-width="18" stroke-dasharray="${len} ${C - len}" stroke-dashoffset="${-off}" transform="rotate(-90 70 70)"/>`;
        off += len; return el;
    }).join('');
    return `<svg viewBox="0 0 140 140" width="150" height="150" role="img" aria-label="Komposisi makronutrien">${arcs}<text x="70" y="68" text-anchor="middle" font-size="20" font-weight="800" fill="#0f2557">${center[0]}</text><text x="70" y="85" text-anchor="middle" font-size="10" fill="#5b6b8c">${center[1]}</text></svg>`;
}
const legend = segs => `<ul class="legend">${segs.map(s => `<li><i style="background:${s.c}"></i>${s.l}: <b>${s.t}</b></li>`).join('')}</ul>`;
function macroChart(p, k, l, kal) {
    const segs = [{ l: 'Protein', v: p * 4, t: p + ' g', c: BIRU[0] }, { l: 'Karbo', v: k * 4, t: k + ' g', c: BIRU[1] }, { l: 'Lemak', v: l * 9, t: l + ' g', c: BIRU[2] }];
    return donut(segs, [kal, 'kkal']) + '<br>' + legend(segs);
}

/* 2. hasil */
function renderHasil() {
    const h = S.hasil, i = S.input;
    $('#bmiVal').textContent = h.bmi; $('#bmiKat').textContent = h.kategori;
    $('#pin').style.left = Math.max(0, Math.min(100, (h.bmi - 15) / 20 * 100)) + '%';
    $('#ideal').textContent = `Berat ideal untuk tinggi Anda: ${h.berat_ideal[0]}–${h.berat_ideal[1]} kg.`;
    const saran = { turun: 'menurunkan berat badan', jaga: 'menjaga berat badan', naik: 'menambah berat badan' }[h.tujuan];
    $('#stats').innerHTML = `<div><b>${h.bmr}</b>BMR (kkal)</div><div><b>${h.tdee}</b>Kebutuhan harian</div><div><b>${h.target_kalori}</b>Target kalori</div><div><b>${h.makro.protein} g</b>Protein</div>`;
    $('#macroChart').innerHTML = macroChart(h.makro.protein, h.makro.karbo, h.makro.lemak, h.target_kalori);
    $('#ringkas').textContent = `Saran: fokus ${saran}. Preferensi: ${DIET[i.diet]}. Alergi: ${i.alergi.length ? i.alergi.join(', ') : 'tidak ada'}.`;
}

/* database */
async function loadDb() {
    if (!S.foods.length) {
        const d = await api('/api/makanan?alergi=' + encodeURIComponent(S.input.alergi.join(',')));
        S.foods = d.makanan.filter(f => S.input.diet === 'vegetarian' ? f.vegetarian : S.input.diet === 'tanpa_daging_merah' ? !/sapi/i.test(f.nama) : true);
        S.hidden = d.tersembunyi;
    }
    $('#dbInfo').textContent = `${S.foods.length} makanan ditampilkan sesuai preferensi.` + (S.hidden ? ` ${S.hidden} makanan disembunyikan karena alergi Anda.` : '');
    drawDb();
}
function drawDb() {
    const q = $('#q').value.toLowerCase(), k = $('#kat').value;
    const rows = S.foods.filter(f => f.nama.toLowerCase().includes(q) && (!k || f.kategori === k));
    $('#tbody').innerHTML = rows.map(f => {
        const m = f.porsi_g / 100;
        return `<tr><td>${esc(f.nama)}<span class="tag">${f.kategori}</span></td><td>${f.porsi_g} g</td><td>${Math.round(f.kal * m)}</td><td>${(f.protein * m).toFixed(1)}</td><td>${(f.karbo * m).toFixed(1)}</td><td>${(f.lemak * m).toFixed(1)}</td><td>${(f.serat * m).toFixed(1)}</td><td>${rp(f.harga)}</td></tr>`;
    }).join('') || '<tr><td colspan="8">Tidak ada makanan yang cocok.</td></tr>';
}
$('#q').addEventListener('input', drawDb); $('#kat').addEventListener('input', drawDb);

/* rekomendasi */
async function buatMenu() {
    const i = S.input, h = S.hasil;
    try {
        const d = await api('/api/rekomendasi', { kalori: h.target_kalori, diet: i.diet, alergi: i.alergi.join(',') });
        S.menu = d; renderMenu();
    } catch (err) { $('#rekOut').innerHTML = `<div class="err">${esc(err.message)}</div>`; }
}
function renderMenu() {
    const d = S.menu, t = d.total, i = S.input, h = S.hasil;
    $('#rekInfo').textContent = `Target ${h.target_kalori} kkal · ${DIET[i.diet]} · alergi: ${i.alergi.length ? i.alergi.join(', ') : 'tidak ada'}`;
    const meals = d.menu.map(m => `<div class="meal"><h3>${m.waktu} · ${m.total.kal} kkal · ${rp(m.total.harga)}</h3><ul>${m.items.map(x => `<li><span>${esc(x.nama)} (${x.gram} g)</span><span class="muted">${x.kal} kkal</span></li>`).join('')}</ul></div>`).join('');
    const bars = d.menu.map(m => `<div class="lbl"><span>${m.waktu}</span><span>${m.total.kal} / ${m.target_kal} kkal</span></div><div class="bar"><i style="width:${Math.min(m.total.kal / m.target_kal * 100, 100)}%"></i></div>`).join('');
    $('#rekOut').innerHTML = `<div class="total"><div><b>${t.kal}</b>kkal</div><div><b>${t.protein} g</b>protein</div><div><b>${t.karbo} g</b>karbo</div><div><b>${t.lemak} g</b>lemak</div><div><b>${rp(t.harga)}</b>total harga</div></div>`
        + `<div class="rek-grid"><div>${meals}</div><div><div class="muted">Komposisi menu</div><div class="chartbox">${macroChart(Math.round(t.protein), Math.round(t.karbo), Math.round(t.lemak), t.kal)}</div><div class="bars"><div class="muted">Kalori per waktu makan</div>${bars}</div></div></div>`
        + d.catatan.map(c => `<div class="note">${esc(c)}</div>`).join('');
}
$('#acak').onclick = () => { S.menu = null; buatMenu(); };

/* catatan harian */
const today = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };
async function loadLog() {
    const d = await api('/api/log?tanggal=' + today());
    $('#logBox').hidden = !d.entri.length;
    $('#logList').innerHTML = `<p class="muted">Total tercatat: <b>${d.total.kal} kkal</b> dari target ${S.hasil.target_kalori} kkal.</p><ul style="list-style:none;padding:0;margin:0">` +
        d.entri.map(e => `<li style="display:flex;justify-content:space-between"><span>${esc(e.waktu)} · ${esc(e.nama)} (${e.gram} g) · ${e.kal} kkal</span><button class="x" aria-label="Hapus ${esc(e.nama)}" data-id="${e.id}">✕</button></li>`).join('') + '</ul>';
    $$('#logList .x').forEach(b => b.onclick = async () => { await api('/api/log/' + b.dataset.id, null, 'DELETE'); loadLog(); });
}
$('#catat').onclick = async () => {
    if (!S.menu) return;
    for (const m of S.menu.menu) for (const x of m.items) await api('/api/log', { tanggal: today(), waktu: m.waktu, food_id: x.id, gram: x.gram });
    loadLog();
};

/* keluar */
$('#ulang').onclick = () => { S.input = S.hasil = S.menu = null; S.foods = []; $('#form').reset(); go('input'); };