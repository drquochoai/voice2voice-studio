"use strict";
// Phòng thu: chọn âm mẫu, tự chỉnh, chỉnh tay, nghe so sánh, lưu cấu hình. Dùng chung $, h, goi, bao, lam, hoi, gui, TT của giao_dien.js.
const PT = { d: null, giong: "", ten: GOC_CH, ch: null, luu: "", lui: [], mau: "luctrain", kq: null, lan: 0, tcMa: "" };
const uPT = () => "/api/phong_thu/" + encodeURIComponent(PT.giong), sao = x => JSON.parse(JSON.stringify(x));
const so1 = (x, n = 1) => x.toLocaleString("vi", { maximumFractionDigits: n });

// [nhóm, khóa, tên, đơn vị, bước, giải thích, min, max]
const CAN = [
  ["Giọng", true, [
    ["am", "cao_do", "Cao độ", "nửa cung", .1, "Cao hơn hoặc trầm hơn, tốc độ giữ nguyên."],
    ["am", "day", "Độ dày giọng", "nửa cung", .1, "Âm: giọng dày, to người. Dương: giọng mảnh. Cao độ không đổi."],
    ["model", "toc_do", "Tốc độ nói", "lần", .01, "Nhân với nút Chậm, Vừa, Nhanh ở tab Đọc."],
    ["model", "nghi_cau", "Nghỉ sau câu", "giây", .01], ["model", "nghi_doan", "Nghỉ khi xuống dòng", "giây", .05]]],
  ["Màu âm", true, [
    ["am", "eq"],
    ["am", "bu_muc", "Bù theo âm mẫu", "%", 1, "Đường bù do “Tự chỉnh cho giống” tính ra. 0 là tắt."],
    ["am", "cat_tram", "Cắt ù trầm dưới", "Hz", 5, "0 là tắt. 70-90 Hz giúp bớt ù.", 0, 200],
    ["am", "xi", "Giảm tiếng xì (s, x)", "%", 1], ["am", "am_ap", "Độ ấm", "%", 1, "Thêm chút họa âm cho tiếng đầy hơn."]]],
  ["Độ to và độ đều", false, [
    ["am", "to", "Độ to", "LUFS", .5, "Để trống là giữ nguyên. Video trên mạng thường dùng -16 đến -14."],
    ["am", "nen_ti_le", "Nén cho đều", ": 1", .1, "1 là tắt. 2-4 làm chỗ nhỏ và chỗ to gần nhau hơn."],
    ["am", "nen_nguong", "Bắt đầu nén từ", "dB", 1], ["am", "nen_nhanh", "Phản ứng khi to lên", "ms", 1], ["am", "nen_cham", "Phản ứng khi nhỏ lại", "ms", 5],
    ["am", "dinh", "Đỉnh cao nhất", "dB", .1, "Chặn vỡ tiếng."]]],
  ["Không gian và file", false, [
    ["am", "vang", "Độ vang của phòng", "%", 1, "0 là khô như trong phòng thu."], ["am", "tan_so", "Tần số lấy mẫu", "", 0, "Phần mềm dựng phim thường dùng 48.000 Hz. Tăng lên không làm tiếng rõ hơn."]]],
  ["Thông số của model", false, [
    ["model", "moc", "Bản đã train", "", 0], ["model", "mau", "Câu mẫu model bắt chước", "", 0, "Ảnh hưởng nhiều nhất đến độ giống: cao độ, ngữ điệu và màu giọng đều theo câu này."],
    ["model", "buoc", "Số bước tính", "bước", 1, "Nhiều hơn thì chậm hơn. Đo thử trên giọng đầu tiên: từ 16 lên 32 không giống thêm."],
    ["model", "bam", "Độ bám câu mẫu", "", .1, "Đo thử: 1 là tốt nhất."], ["model", "t_shift", "Phân bố bước tính", "", .05, "Đo thử: 0,25 đến 1 gần như không khác nhau."],
    ["model", "hat", "Số ngẫu nhiên", "", 1, "Đổi số khác thì được một cách đọc khác của cùng câu."]]]];

const coDoi = () => JSON.stringify(PT.ch) !== PT.luu;
function ghiLui() { const s = JSON.stringify(PT.ch); if (PT.lui.at(-1) !== s) { PT.lui.push(s); if (PT.lui.length > 60) PT.lui.shift(); } }
function doi(nhom, k, v) { PT.ch[nhom][k] = v; veThanh(); henThu(nhom === "model" ? 900 : 350); }
let henT; function henThu(ms) { if (!PT.kq) return; clearTimeout(henT); henT = setTimeout(lam(docThu), ms); }
function datCH(ch) { ghiLui(); PT.ch = sao(ch); veCan(); veThanh(); }

// ---------- Thanh cấu hình ----------
function veThanh() {
  const goc = PT.ten === GOC_CH, d = coDoi(), md = PT.d.mac_dinh === PT.ten, s = $("pt-ch");
  s.replaceChildren(...[GOC_CH, ...Object.keys(PT.d.cau_hinh)].map(x => h("option", { value: x, textContent: x + (x === PT.d.mac_dinh ? " (mặc định)" : "") }))); s.value = PT.ten;
  $("pt-doi").textContent = d ? "Chưa lưu thay đổi" : "";
  $("pt-hoan").disabled = !PT.lui.length; $("pt-luu").disabled = !d; $("pt-luu").hidden = goc; $("pt-luu-moi").className = goc ? "chinh" : ""; $("pt-luu-moi").disabled = goc && !d;
  $("pt-md").hidden = md; $("pt-md").disabled = d; $("pt-xoa").hidden = goc;
}
function moCH(ten) { PT.ten = ten; PT.ch = sao(ten === GOC_CH ? PT.d.goc : PT.d.cau_hinh[ten]); PT.luu = JSON.stringify(PT.ch); PT.lui = []; veThanh(); veCan(); }
$("pt-ch").onchange = lam(async () => {
  const t = $("pt-ch").value;
  if (coDoi() && !await hoi("Các thay đổi chưa lưu sẽ mất. Vẫn chuyển?", false, "Chuyển")) { $("pt-ch").value = PT.ten; return; }
  moCH(t); henThu(50);
});
async function luuCH(ten, de) {
  await goi(uPT() + "/cau_hinh", { ten, cau_hinh: PT.ch, de }); PT.ten = ten; PT.luu = JSON.stringify(PT.ch);
  await napPT(); veThanh(); lamMoi(); bao(`Đã lưu cấu hình “${ten}”.`);
}
$("pt-luu").onclick = lam(() => luuCH(PT.ten, true));
$("pt-luu-moi").onclick = lam(async () => {
  const t = await hoi("Đặt tên cho cấu hình, ví dụ: Giọng giảng bài", true, "Lưu"); if (!t) return;
  const co = Object.keys(PT.d.cau_hinh).includes(t); if (co && !await hoi(`Đã có “${t}”. Ghi đè lên bản cũ?`, false, "Ghi đè")) return;
  await luuCH(t, co);
});
$("pt-md").onclick = lam(async () => { await goi(uPT() + "/mac_dinh", { ten: PT.ten }); await napPT(); veThanh(); lamMoi(); bao(`Từ giờ phần Đọc và AI sẽ dùng “${PT.ten}”.`); });
$("pt-xoa").onclick = lam(async () => {
  if (!await hoi(`Xóa hẳn cấu hình “${PT.ten}”? Các bài đã đọc vẫn còn.`, false, "Xóa")) return;
  await goi(uPT() + "/xoa_cau_hinh", { ten: PT.ten }); await napPT(); moCH(PT.d.mac_dinh); lamMoi();
});
$("pt-hoan").onclick = () => { const s = PT.lui.pop(); if (s) { PT.ch = JSON.parse(s); veThanh(); veCan(); henThu(50); } };
document.addEventListener("keydown", e => { if (e.ctrlKey && e.key === "z" && !$("phong").hidden && !/TEXTAREA/.test(e.target.tagName) && e.target.type !== "text") { e.preventDefault(); $("pt-hoan").click(); } });

// ---------- Các cần chỉnh ----------
const moNhom = new Set(CAN.filter(x => x[1]).map(x => x[0]));
function veCan() {
  $("pt-can").replaceChildren(...CAN.map(([ten, , ds]) => {
    const o = h("details", { className: "the", open: moNhom.has(ten) }, h("summary", { textContent: ten }), ...ds.map(c => c[1] === "eq" ? veEQ() : c[4] ? veMot(...c) : veChon(...c)));
    o.ontoggle = () => o.open ? moNhom.add(ten) : moNhom.delete(ten); return o;
  }));
}
function veMot(nhom, k, ten, dv, buoc, giai) {
  const goc = PT.d.goc[nhom][k], [lo, hi] = k === "to" ? [-36, -8] : PT.d.khoang[k], id = `c-${k}`;
  const keo = h("input", { type: "range", id, min: lo, max: hi, step: buoc }), so = h("input", { type: "number", min: lo, max: hi, step: buoc, ariaLabel: ten }), o = h("div", {});
  const dat = () => { const v = PT.ch[nhom][k]; keo.value = v ?? -20; so.value = v ?? ""; o.className = "can" + (v !== goc ? " doi" : ""); };
  keo.onpointerdown = keo.onkeydown = ghiLui;
  keo.oninput = () => { doi(nhom, k, +keo.value); dat(); }; keo.title = "Bấm đúp để về mức ban đầu"; keo.ondblclick = () => { doi(nhom, k, goc); dat(); };
  so.onfocus = ghiLui; so.onchange = () => { doi(nhom, k, so.value === "" ? goc : Math.min(hi, Math.max(lo, +so.value))); dat(); };
  o.append(h("label", { htmlFor: id, textContent: ten }), keo, h("span", { className: "so" }, so, dv)); if (giai) o.append(h("small", { textContent: giai })); dat(); return o;
}
function veChon(nhom, k, ten, dv, _, giai) {
  let ds;
  if (k === "tan_so") ds = [24000, 44100, 48000].map(x => [x, `${x.toLocaleString("vi")} Hz`]);
  if (k === "moc") ds = [["", "Theo mục Tạo giọng"], ...PT.d.moc.map(m => [String(m), "Bản " + m])];
  if (k === "mau") ds = [["", "Câu mẫu ban đầu của giọng"], ...PT.d.mau.flatMap(m => (m.ung_vien || []).map((u, i) => [u.ma, `${m.ten}, đoạn ${i + 1}: ${u.chu.slice(0, 50)}`]))];
  const v = PT.ch[nhom][k]; if (!ds.some(x => x[0] === v)) ds.push([v, k === "mau" ? "Câu mẫu đi kèm cấu hình" : String(v)]);
  const s = h("select", { id: `c-${k}` }, ...ds.map(([a, b]) => h("option", { value: a, textContent: b }))); s.value = v;
  s.onchange = () => { ghiLui(); doi(nhom, k, k === "tan_so" ? +s.value : s.value); veCan(); };
  const o = h("div", { className: "can" + (v !== PT.d.goc[nhom][k] ? " doi" : "") }, h("label", { htmlFor: s.id, textContent: ten }), s); if (giai) o.append(h("small", { textContent: giai }));
  const u = k === "mau" && PT.d.mau.flatMap(m => (m.ung_vien || []).map(x => ({ ...x, cha: m.ma }))).find(x => x.ma === v);
  if (u) o.append(h("small", {}, h("button", { className: "nut-nho", textContent: "Nghe câu mẫu", onclick: () => phatLe("doan", "Câu mẫu model bắt chước", `${uPT()}/am_mau/${u.ma}/wav`) }), " ",
    h("button", { className: "nut-nho", textContent: "Sửa lời chép sai", onclick: lam(async () => {
      const t = await hoi("Lời phải khớp từng chữ với âm mẫu thì model mới đọc đúng:", u.chu, "Lưu"); if (t && t !== u.chu) { await goi(`${uPT()}/am_mau/${u.cha}/sua`, { doan: u.ma, chu: t }); await napPT(); veCan(); henThu(50); } }) })));
  return o;
}
function veEQ() {
  const o = h("div", { id: "pt-eq", role: "group", ariaLabel: "Bộ chỉnh 10 dải tần số" });
  PT.d.eq.forEach((hz, i) => {
    const t = hz < 1000 ? String(hz) : hz / 1000 + "k", so = h("span", {}), c = h("input", { type: "range", min: -12, max: 12, step: .5, value: PT.ch.am.eq[i], ariaLabel: `${hz} Hz`, title: "Bấm đúp để về 0" });
    const ve = () => { const v = PT.ch.am.eq[i]; so.textContent = (v > 0 ? "+" : "") + so1(v); }; ve();
    const dat = v => { const e = [...PT.ch.am.eq]; e[i] = v; doi("am", "eq", e); ve(); };
    c.onpointerdown = c.onkeydown = ghiLui; c.oninput = () => dat(+c.value); c.ondblclick = () => { c.value = 0; dat(0); };
    o.append(h("div", {}, so, c, t));
  });
  return h("div", {}, h("p", { className: "nhat", textContent: "10 dải tần số (Hz), tăng giảm theo dB. Trái là trầm, phải là bổng." }), o);
}

// ---------- Âm mẫu ----------
const mauDang = () => PT.d.mau.find(m => m.ma === PT.mau) || PT.d.mau[0];
function veMau() {
  $("pt-mau").replaceChildren(...PT.d.mau.map(m => {
    const r = h("input", { type: "radio", name: "pt-m", checked: m.ma === PT.mau, onchange: () => { PT.mau = m.ma; veMau(); veDo(); henThu(50); } });
    return h("div", { className: "dong" }, r, h("label", { onclick: () => r.click() }, m.ten, h("small", { className: m.trang_thai === "loi" ? "loi" : "", textContent: m.trang_thai === "dang_nghe" ? "Đang nghe và chép lời, chừng nửa phút..." : m.trang_thai === "loi" ? m.loi : `${so1(m.dai, 0)} giây. ${m.chu.slice(0, 70)}...` })),
      m.dai ? nutNghe("mau " + m.ma, "Âm mẫu: " + m.ten, `${uPT()}/am_mau/${m.ma}/wav`) : null,
      m.ma === "luctrain" ? null : h("button", { textContent: "Xóa", ariaLabel: "Xóa " + m.ten, onclick: lam(async () => { if (await hoi(`Xóa âm mẫu “${m.ten}”?`, false, "Xóa")) { await goi(`${uPT()}/am_mau/${m.ma}/xoa`, {}); if (PT.mau === m.ma) PT.mau = "luctrain"; await napPT(); veCan(); veDo(); } }) }));
  }));
  const m = mauDang(); $("pt-tu").disabled = m?.trang_thai !== "xong" || PT.d.tu_chinh?.trang_thai === "dang_lam"; $("pt-loi-mau").disabled = !m?.chu;
}
async function guiMau(ten, f) { $("pt-ghi").textContent = "Đang gửi..."; try { const r = await gui(`${uPT()}/am_mau/${encodeURIComponent(ten)}`, f, () => {}); PT.mau = r.ma; await napPT(); } finally { $("pt-ghi").textContent = ""; } }
$("pt-gui").onclick = () => $("f-mau").click();
$("f-mau").onchange = lam(async () => { const f = $("f-mau").files[0]; $("f-mau").value = ""; if (f) await guiMau(f.name.replace(/[/\\]/g, " "), f); });
let may = null;
$("pt-thu-am").onclick = lam(async () => {
  if (may) { may.stop(); return; }
  let s; dungLai = true; am.pause();
  // tắt lọc ồn, khử vọng, tự chỉnh to nhỏ: các thứ này làm đổi màu giọng thật
  try { s = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1 } }); }
  catch { throw new Error("Chưa dùng được micro. Hãy cắm micro và bấm Cho phép khi trình duyệt hỏi."); }
  const khuc = [], t0 = Date.now(), m = may = new MediaRecorder(s, { audioBitsPerSecond: 256000 });
  const g = setInterval(() => { const t = (Date.now() - t0) / 1000; $("pt-ghi").textContent = `Đang thu ${phut(t)}. Hãy nói tự nhiên, chừng 15-60 giây.`; if (t > 90) m.stop(); }, 250);
  $("pt-thu-am").textContent = "Dừng thu"; m.ondataavailable = e => khuc.push(e.data);
  m.onstop = lam(async () => { clearInterval(g); s.getTracks().forEach(x => x.stop()); may = null; $("pt-thu-am").textContent = "Thu âm"; $("pt-ghi").textContent = "";
    const d = new Date(); await guiMau(`Thu âm ${d.getHours()}h${String(d.getMinutes()).padStart(2, "0")} ngày ${d.getDate()}-${d.getMonth() + 1}`, new Blob(khuc)); });
  m.start(500);
});

// ---------- Tự chỉnh ----------
$("pt-tu").onclick = lam(async () => { await goi(uPT() + "/tu_chinh", { mau: PT.mau, cau_hinh: PT.ch }); await napPT(); });
$("pt-tu-dung").onclick = lam(async () => { await goi(uPT() + "/tu_chinh/dung", {}); await napPT(); });
function veTuChinh() {
  const t = PT.d.tu_chinh, chay = t?.trang_thai === "dang_lam"; $("pt-tu-tien").hidden = $("pt-tu-dung").hidden = !chay; $("pt-tu-chu").className = t?.trang_thai === "loi" ? "loi" : "";
  if (!t) { $("pt-tu-chu").textContent = ""; return; }
  if (chay) { $("pt-tu-tien").value = t.xong; PT.tcMa = t.ma; }
  $("pt-tu-chu").textContent = t.trang_thai !== "xong" ? t.chu : `Khi đọc cùng lời, độ khác so với âm mẫu: từ ${so1(t.truoc.khac)} còn ${so1(t.sau.khac)} (càng nhỏ càng giống). Lệch cao độ: từ ${so1(Math.abs(t.truoc.lech.cao_do))} còn ${so1(Math.abs(t.sau.lech.cao_do))} nửa cung. Lệch màu âm: từ ${so1(t.truoc.lech.pho)} còn ${so1(t.sau.lech.pho)} dB.`;
  if (t.trang_thai === "xong") {
    if (PT.tcMa === t.ma) { PT.tcMa = ""; datCH(t.ket_qua); lam(docThu)(); bao("Đã chỉnh xong. Nghe thử, nếu ưng thì bấm Lưu."); }
    else $("pt-tu-chu").append(" ", h("button", { className: "nut-nho", textContent: "Dùng lại kết quả này", onclick: () => { datCH(t.ket_qua); henThu(50); } }));
  }
}

// ---------- Nghe thử, so sánh ----------
async function docThu() {
  const lan = ++PT.lan; clearTimeout(henT);
  $("pt-tt").textContent = "Đang làm..."; $("pt-doc").disabled = true;
  try {
    const r = await goi(uPT() + "/thu", { cau_hinh: PT.ch, chu: $("pt-chu").value, mau: mauDang()?.do ? PT.mau : "" }); if (lan !== PT.lan) return;
    const dau = !PT.kq; PT.kq = r; veDo();
    // đang nằm trên thanh nghe bản nào thì thay bằng bản mới của nó, giữ nguyên chỗ đang nghe
    const cu = che === "le" && /^ab (sau|tho)$/.test(le.khoa) ? le.khoa.slice(3) : ""; if (dau) phatAB("sau"); else if (cu) phatAB(cu, am.ended ? 0 : am.currentTime, am.paused);
  } finally { if (lan === PT.lan) { $("pt-tt").textContent = ""; $("pt-doc").disabled = false; } }
}
$("pt-doc").onclick = lam(async () => { PT.kq = null; await docThu(); });
$("pt-loi-mau").onclick = () => { $("pt-chu").value = mauDang().chu.slice(0, 600); };
const TEN_AB = { tho: "Đọc thử, chưa chỉnh âm", sau: "Đọc thử, đã chỉnh âm" };
const phatAB = (l, giay, im) => l === "mau" ? phatLe("ab mau", "Âm mẫu: " + mauDang().ten, `${uPT()}/am_mau/${mauDang().ma}/wav`) : phatLe("ab " + l, TEN_AB[l], `${uPT()}/thu/${PT.kq[l]}`, giay, im);
document.querySelectorAll("[data-ab]").forEach(b => { const l = b.dataset.ab; b.dataset.phat = "ab " + l; b.onclick = () => {
  const doiBen = che === "le" && le.khoa === (l === "sau" ? "ab tho" : l === "tho" ? "ab sau" : "") && !am.ended;
  phatAB(l, doiBen ? am.currentTime : 0);      // đổi giữa trước/sau thì nghe tiếp đúng chỗ đó
}; });
const DO = [["cao_do", "Cao độ", "Hz", 0], ["len_xuong", "Lên xuống giọng", "nửa cung", 1], ["nhanh", "Tốc độ", "tiếng/giây", 1], ["to", "Độ to", "LUFS", 1], ["dong", "Chênh to nhỏ", "dB", 1]];
function veDo() {
  const a = mauDang()?.do, b = PT.kq?.do; $("pt-ab").querySelectorAll("button").forEach(x => x.disabled = x.dataset.ab === "mau" ? !a : !b);
  $("pt-bang").replaceChildren(h("thead", {}, h("tr", {}, h("th", { textContent: "Thông số" }), h("th", { textContent: "Âm mẫu" }), h("th", { textContent: "Giọng đang chỉnh" }))),
    h("tbody", {}, ...DO.map(([k, t, d, n]) => h("tr", {}, h("th", { textContent: t }), ...[a, b].map(x => h("td", { textContent: x && (x[k] || k === "to") ? `${so1(x[k], n)} ${d}` : "chưa có" }))))));
  vePho(a?.pho, b?.pho);
}
function vePho(a, b) {
  const o = $("pt-pho"); if (!a && !b) { o.replaceChildren(); return; }
  const D = PT.d.dai, R = 560, C = 210, L = 34, T = 12, H = C - 30, x = i => L + i * (R - L - 18) / (D.length - 1), lo = -45, hi = 20, y = v => T + (hi - Math.max(lo, Math.min(hi, v))) * (H - T) / (hi - lo);
  const s = (t, d, c) => { const e = document.createElementNS("http://www.w3.org/2000/svg", t); for (const k in d) e.setAttribute(k, d[k]); if (c != null) e.textContent = c; return e; };
  const g = s("svg", { viewBox: `0 0 ${R} ${C}`, role: "img", "aria-label": "Phổ âm: độ mạnh của từng dải tần số, so âm mẫu với giọng đang chỉnh" });
  for (const v of [15, 0, -15, -30, -45]) g.append(s("line", { x1: L, x2: R - 8, y1: y(v), y2: y(v), class: "luoi" }), s("text", { x: L - 6, y: y(v) + 4, "text-anchor": "end" }, v));
  for (const d of [100, 200, 500, 1000, 2000, 5000, 10000]) g.append(s("text", { x: x(3 * Math.log2(d / 80)), y: C - 10, "text-anchor": "middle" }, d < 1000 ? d : d / 1000 + "k"));
  const ve = (p, m) => { if (!p) return; const e = s("path", { d: p.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join("") }); e.style.stroke = `var(${m})`; g.append(e); };      /* không đặt qua thuộc tính style: CSP chặn */ ve(a, "--mau1"); ve(b, "--mau2");
  const vach = s("line", { y1: T, y2: H, class: "luoi", visibility: "hidden" }), nhan = h("div", { className: "nhan", hidden: true }); g.append(vach);
  g.onpointermove = e => { const r = g.getBoundingClientRect(), i = Math.max(0, Math.min(D.length - 1, Math.round(((e.clientX - r.left) / r.width * R - L) / (x(1) - x(0))))); vach.setAttribute("x1", x(i)); vach.setAttribute("x2", x(i)); vach.setAttribute("visibility", "visible");
    const d = (p, m, t) => { if (!p) return null; const k = h("i"); k.style.setProperty("--m", `var(${m})`); return h("div", {}, k, h("b", { textContent: so1(p[i]) + " dB" }), t); };
    nhan.replaceChildren(h("div", { textContent: D[i].toLocaleString("vi") + " Hz" }), ...[d(a, "--mau1", "Âm mẫu"), d(b, "--mau2", "Đang chỉnh")].filter(Boolean)); nhan.hidden = false; const px = x(i) / R * r.width; nhan.style.left = px > r.width / 2 ? "" : px + 12 + "px"; nhan.style.right = px > r.width / 2 ? r.width - px + 12 + "px" : ""; };
  g.onpointerleave = () => { nhan.hidden = true; vach.setAttribute("visibility", "hidden"); };
  const cg = (m, t) => { const e = h("span", { textContent: t }); e.style.setProperty("--m", `var(${m})`); return e; };
  o.replaceChildren(h("div", { className: "chu-giai" }, a ? cg("--mau1", "Âm mẫu") : null, b ? cg("--mau2", "Giọng đang chỉnh") : null, h("small", { className: "nhat", textContent: "dB theo từng tần số (Hz); hai đường càng sát càng giống" })), g, nhan);
}

// ---------- Nạp ----------
async function napPT() { const g = PT.giong, d = await goi(uPT()); if (g !== PT.giong) return; PT.d = d; if (!d.mau.some(m => m.ma === PT.mau)) PT.mau = "luctrain"; veMau(); veTuChinh(); }
async function moPT(g) {
  if (coDoiMo() && PT.giong !== g && !await hoi("Các thay đổi chưa lưu sẽ mất. Vẫn chuyển giọng?", false, "Chuyển")) { $("pt-giong").value = PT.giong; return; }
  if (che === "le" && PT.giong) ngung(); PT.giong = g; PT.kq = null; PT.tcMa = ""; await napPT(); moCH(PT.d.mac_dinh); veDo(); if (!$("pt-chu").value) $("pt-chu").value = PT.d.chu_thu;
}
const coDoiMo = () => PT.ch && coDoi();
$("pt-giong").onchange = lam(() => moPT($("pt-giong").value));
let dangMo = false;
async function vaoPT() {
  if ($("phong").hidden || dangMo || !TT) return;
  const ds = TT.giong.filter(g => g.san_sang).map(g => g.ten), s = $("pt-giong"); $("o-pt-giong").hidden = ds.length < 2;
  if (s.dataset.k !== ds.join("|")) { s.dataset.k = ds.join("|"); s.replaceChildren(...ds.map(x => h("option", { value: x, textContent: x }))); if (PT.giong) s.value = PT.giong; }
  $("pt-luoi").hidden = $("pt-thanh").hidden = !ds.length; if (!ds.length) { bao("Chưa có giọng nào sẵn sàng. Hãy tạo giọng trước ở mục Tạo giọng."); return; }
  dangMo = true;
  try {
    if (!PT.d) { const g = ds.includes($("chon-giong").value) ? $("chon-giong").value : ds[0]; s.value = g; await moPT(g); }
    else if (PT.d.mau.some(m => m.trang_thai === "dang_nghe") || PT.d.tu_chinh?.trang_thai === "dang_lam") { const c = PT.d.mau.length + JSON.stringify(PT.d.mau.map(m => m.trang_thai)); await napPT(); if (c !== PT.d.mau.length + JSON.stringify(PT.d.mau.map(m => m.trang_thai))) { veCan(); veDo(); } }
  } finally { dangMo = false; }
}
document.addEventListener("tt", lam(vaoPT));
document.addEventListener("sang", e => { if (e.detail === "phong") lam(vaoPT)(); });
window.addEventListener("beforeunload", e => { if (coDoiMo()) e.preventDefault(); });
