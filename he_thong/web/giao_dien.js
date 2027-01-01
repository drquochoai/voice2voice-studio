"use strict";
const $ = id => document.getElementById(id);
const h = (the, thuoc = {}, ...con) => { const e = Object.assign(document.createElement(the), thuoc); e.append(...con.filter(x => x != null)); return e; };
const phut = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
let TT = null, bai = null, che = "", dangCau = -1, choCau = -1, dungLai = false;   // che: "cau" = nghe từng câu khi đang đọc dở, "ca" = nghe cả bài, "le" = nghe một file lẻ (âm mẫu, nghe thử, phụ đề...)

async function goi(duong, d, kieu) {
  let r;
  try { r = await fetch(duong, d === undefined ? { method: kieu || "GET" } : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(d) }); }
  catch { throw Object.assign(new Error("Phần mềm đã tắt. Hãy bấm đúp BAM_VAO_DAY để mở lại."), { mat: true }); }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.detail || "Có lỗi, hãy thử lại.");
  return j;
}
let henBao;
function bao(chu, giu, loi) { $("bao").textContent = chu; $("bao").className = loi ? "do" : ""; $("bao").hidden = !chu; clearTimeout(henBao); if (chu && !giu) henBao = setTimeout(() => bao(""), 8000); }
const lam = f => async (...a) => { try { await f(...a); } catch (e) { bao(e.message, e.mat, true); } };
function hoi(chu, coO, nut = "Đồng ý") {
  $("hop-chu").textContent = chu; $("hop-o").hidden = !coO; $("hop-o").value = typeof coO === "string" ? coO : ""; $("hop-ok").textContent = nut;
  $("hop").returnValue = ""; $("hop").showModal(); if (coO) $("hop-o").focus();
  return new Promise(ok => $("hop").addEventListener("close", () => ok($("hop").returnValue === "ok" ? (coO ? $("hop-o").value.trim() : true) : null), { once: true }));
}
$("hop-o").onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); $("hop-ok").click(); } };

// ---------- Chuyển mục ----------
// Đi theo thứ tự công việc: Tạo giọng, Phòng thu, Kiểm tra (có hai tab Đọc và Phụ đề), rồi Cài đặt (menu bên trái)
const MUC = ["giong", "phong", "doc", "phude", "long", "caidat"], CDM = ["mo", "tieng", "dich", "ai", "api", "pm"], KIEM = ["doc", "phude"];
function chonTab(nut, chon) { nut.setAttribute("aria-selected", chon); nut.tabIndex = chon ? 0 : -1; }
function sang(m, muc) {          // muc: mục con trong Cài đặt
  const kiem = KIEM.includes(m); if (kiem) localStorage.kiem = m;
  for (const x of MUC) { $(x).hidden = x !== m; chonTab($("tab-" + x), x === m); }
  chonTab($("tab-kiem"), kiem); $("kiem").hidden = !kiem;
  if (m === "caidat") { muc = CDM.includes(muc) ? muc : CDM.includes(localStorage.muc) ? localStorage.muc : CDM[0]; localStorage.muc = muc; for (const x of CDM) { $("cd-" + x).hidden = x !== muc; chonTab($("cdt-" + x), x === muc); } }
  document.dispatchEvent(new CustomEvent("sang", { detail: m }));
}
const sangKiem = () => sang(KIEM.includes(localStorage.kiem) ? localStorage.kiem : "doc");
function thanhTab(ds, tien, lui) {          // ds: [[id nút, việc]]
  ds.forEach(([id, f], i) => { $(id).onclick = f; $(id).onkeydown = e => { const b = { [tien]: 1, [lui]: ds.length - 1 }[e.key]; if (b) { e.preventDefault(); const n = ds[(i + b) % ds.length]; n[1](); $(n[0]).focus(); } }; });
}
thanhTab([["tab-giong", () => sang("giong")], ["tab-phong", () => sang("phong")], ["tab-kiem", sangKiem], ["tab-long", () => sang("long")], ["tab-caidat", () => sang("caidat")]], "ArrowRight", "ArrowLeft");
thanhTab(KIEM.map(m => ["tab-" + m, () => sang(m)]), "ArrowRight", "ArrowLeft");
thanhTab(CDM.map(m => ["cdt-" + m, () => sang("caidat", m)]), "ArrowDown", "ArrowUp");

// ---------- Đọc ----------
const chu = $("chu");
chu.value = localStorage.chu || "";
function dem() {
  const n = chu.value.trim().length; localStorage.chu = chu.value;
  $("dem").textContent = n ? `${n.toLocaleString("vi")} ký tự, khoảng ${phut(n / (TT?.giong.find(x => x.ten === $("chon-giong").value)?.chu_giay || 23))}` : "";
  nutDoc();
}
function nutDoc() {
  const g = TT?.giong.find(x => x.ten === $("chon-giong").value);
  $("bat-doc").disabled = !chu.value.trim() || !g || !!TT.train; veNutDich(g);
}
// Bài dán vào khác tiếng với giọng thì hiện nút dịch. Chỉ đoán ba thứ tiếng có giọng, không chắc thì thôi.
const TEN_TIENG = { vi: "tiếng Việt", zh: "tiếng Trung", en: "tiếng Anh" };
function tiengGi(s) {
  s = s.slice(0, 4000).toLowerCase(); const chuCai = (s.match(/\p{L}/gu) || []).length, t = s.match(/[\p{L}\p{M}']+/gu) || []; if (!chuCai) return "";
  if ((s.match(/\p{Script=Han}/gu) || []).length > chuCai * .3) return /[\u3040-\u30ff]/.test(s) ? "" : "zh";
  if (t.filter(x => /[ăđơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ]/.test(x)).length > t.length * .15) return "vi";
  return t.length > 3 && t.filter(x => /^(the|and|of|to|is|are|you|in|that|it|for|with|this|we|was|have|on|be|not|your)$/.test(x)).length > t.length * .12 ? "en" : "";
}
let dangDich = null;
function veNutDich(g) {
  const b = $("dich-chu"), t = g && tiengGi(chu.value); b.hidden = !dangDich && !(t && t !== g.ma_tieng);
  b.textContent = dangDich ? `Đang dịch${dangDich.tong ? ` ${dangDich.xong}/${dangDich.tong}` : ""}, bấm để dừng` : `Dịch sang ${TEN_TIENG[g?.ma_tieng] || ""}`;
}
$("dich-chu").onclick = lam(async () => {
  if (dangDich) { if (dangDich.ma) await goi(`/api/dich/${dangDich.ma}/dung`, {}); return; }
  if (!TT.may_dich) { sang("caidat", "dich"); bao("Chọn một máy dịch ở đây trước, rồi quay lại bấm Dịch."); return; }
  const goc = chu.value; dangDich = {}; nutDoc();
  try {
    const { ma } = await goi("/api/dich", { chu: goc, giong: $("chon-giong").value }); dangDich.ma = ma;
    for (;;) {
      const v = await goi("/api/dich/" + ma); if (v.trang_thai === "loi") throw new Error(v.loi);
      if (v.trang_thai === "xong") { if (chu.value === goc) chu.value = v.chu; else if (await hoi("Đã dịch xong, nhưng bạn vừa sửa bài gốc. Thay bằng bản dịch?", false, "Thay")) chu.value = v.chu; break; }
      Object.assign(dangDich, v, { ma }); nutDoc(); await new Promise(r => setTimeout(r, 600));
    }
  } finally { dangDich = null; dem(); }
});
chu.oninput = dem;
chu.onkeydown = e => { if (e.key === "Enter" && e.ctrlKey) { e.preventDefault(); $("bat-doc").click(); } };
const td = document.querySelectorAll("[name=td]");
td.forEach(x => { if (x.value === localStorage.td) x.checked = true; x.onchange = () => localStorage.td = x.value; });
$("chon-giong").onchange = lam(async () => { localStorage.giong = $("chon-giong").value; veCauHinh(); dem(); });

const soan = document.querySelector(".soan");
soan.ondragover = e => { if (e.dataTransfer.types.includes("Files")) { e.preventDefault(); soan.classList.add("keo"); } };
soan.ondragleave = () => soan.classList.remove("keo");
soan.ondrop = lam(async e => {
  soan.classList.remove("keo"); const f = e.dataTransfer.files[0]; if (!f) return; e.preventDefault();
  if (!/\.(txt|md|srt)$/i.test(f.name)) throw new Error("Chỉ nhận file .txt. Với Word, hãy chép chữ rồi dán vào khung.");
  const b = new Uint8Array(await f.arrayBuffer());
  chu.value = new TextDecoder(b[0] === 255 && b[1] === 254 ? "utf-16le" : "utf-8").decode(b); dem();
});

$("bat-doc").onclick = lam(async () => {
  if ($("bat-doc").disabled) return;
  $("bat-doc").disabled = true;
  try {
    ngung();
    const v = await goi("/api/doc", { chu: chu.value, giong: $("chon-giong").value, cau_hinh: $("chon-ch").value, toc_do: +document.querySelector("[name=td]:checked").value });
    che = "cau"; choCau = 0; dungLai = false; hienBai(v); theoDoi(v.ma);
  } finally { nutDoc(); }
});

const dang = v => v.trang_thai === "cho" || v.trang_thai === "dang_doc";
async function theoDoi(ma) {
  while (bai?.ma === ma) {
    let v;
    try { v = await goi(`/api/viec/${ma}?gon=1`); } catch (e) { bao(e.message, e.mat, true); if (e.mat) { await new Promise(r => setTimeout(r, 2000)); continue; } return; }
    if (bai?.ma !== ma) return;
    hienBai(v);
    if (choXong >= 0 && !dang(v)) choXong = -1;
    if (choCau >= 0 && !dungLai) phatTiep(choCau);
    if (!dang(v)) { napLichSu(); if (v.trang_thai === "loi") bao(v.loi, false, true); return; }
    await new Promise(r => setTimeout(r, Math.min(2000, 350 + (v.cau?.length || 0))));      // bài dài thì hỏi thưa hơn
  }
}

function hienBai(v) {
  const moi = !bai || bai.ma !== v.ma; bai = v;
  $("ket-qua").hidden = false; soan.classList.add("gon"); $("kq-ten").textContent = v.ten;
  const n = v.cau?.length || 0, k = v.xong?.length || 0, d = dang(v);
  $("kq-tt").textContent = v.trang_thai === "cho" ? (v.dich ? `Đang dịch ${v.dich[0]}/${v.dich[1]} câu` : v.truoc ? `Chờ ${v.truoc} bài trước` : "Đang chuẩn bị...")
    : v.ghep ? "Đang ghép thành file..." : d ? (n && (k || TT?.mo_hinh !== "dang_nap") ? `Đang đọc ${k}/${n} câu` : TT?.mo_hinh === "dang_doc" ? "Đang chuẩn bị..." : "Đang nạp mô hình, chờ 10 đến 25 giây...") : v.trang_thai === "xong" ? `${phut(v.dai)}${v.mat ? `, đọc trong ${v.mat} giây` : ""}` : v.trang_thai === "dung" ? "Đã dừng" : v.loi;
  $("kq-tt").className = v.trang_thai === "loi" ? "loi" : "";
  $("kq-tien").hidden = !d; if (n) $("kq-tien").value = k / n; else $("kq-tien").removeAttribute("value");
  $("kq-dung").hidden = false; $("kq-dung").textContent = d ? "Dừng" : "Đọc tiếp"; if (!d && v.trang_thai === "xong") $("kq-dung").hidden = true;
  $("kq-mo").hidden = v.trang_thai !== "xong";
  const gg = TT?.giong.find(x => x.ten === v.giong), k2 = v.trang_thai === "xong" && gg?.cau_hinh.length;
  $("o-kq-ch").hidden = !k2; if (k2) dienCH($("kq-ch"), gg, v.ten_ch || GOC_CH);
  const ol = $("cau"), khoa = v.ma + JSON.stringify(v.cau || []) + d;
  if (ol.dataset.khoa !== khoa) {
    ol.dataset.khoa = khoa;
    ol.replaceChildren(...(v.cau || []).map((c, i) => h("li", {},
      h("button", { className: "loi-doc", textContent: c, title: "Nghe từ câu này", onclick: () => ngheTu(i) }),
      d ? null : h("button", { className: "nho", textContent: "Sửa", ariaLabel: `Sửa câu ${i + 1}`, onclick: e => suaCau(e.target.closest("li"), i, c) }),
      d ? null : h("button", { className: "nho", textContent: "Đọc lại", ariaLabel: `Đọc lại câu ${i + 1}`, title: "Đọc lại câu này theo cách khác", onclick: lam(() => docLai({ cau: i })) }))));
    toCau();
  }
  const co = new Set(v.xong); [...ol.children].forEach((li, i) => li.classList.toggle("cho", !co.has(i)));
  veThanhPhat();
  if (moi) window.scrollTo({ top: 0 });
}
function suaCau(li, i, c) {
  const o = h("input", { value: c, ariaLabel: `Chữ mới cho câu ${i + 1}` });
  const xong = lam(() => docLai({ cau: i, chu: o.value })), bo = () => { $("cau").dataset.khoa = ""; hienBai(bai); };
  o.onkeydown = e => { if (e.key === "Enter") xong(); if (e.key === "Escape") bo(); };
  li.replaceChildren(o, h("button", { className: "nho", textContent: "Đọc câu mới", onclick: xong }), h("button", { className: "nho", textContent: "Bỏ", onclick: bo }));
  o.focus();
}
async function docLai(d) {
  const ma = bai.ma; ngung(); const v = await goi(`/api/viec/${ma}/doc_lai`, d);
  che = "cau"; dungLai = false; choCau = d.cau ?? 0; hienBai(v);
  if (d.cau != null) choXong = d.cau;     // câu cũ còn đó: đợi bản mới rồi mới phát
  theoDoi(ma);
}
let choXong = -1;
$("kq-dung").onclick = lam(async () => { if (dang(bai)) { ngung(); await goi(`/api/viec/${bai.ma}/dung`, {}); } else await docLai({}); });
$("kq-ch").onchange = lam(async () => {
  const ma = bai.ma; ngung(); const v = await goi(`/api/viec/${ma}/cau_hinh`, { cau_hinh: $("kq-ch").value });
  che = "cau"; dungLai = false; choCau = 0; hienBai(v); theoDoi(ma);
});
$("kq-mo").onclick = lam(() => goi("/api/mo", { cai: "bai", ma: bai.ma }));

// ---------- Nghe: mọi âm thanh của phần mềm đều qua một thẻ <audio> này và thanh ở dưới cùng ----------
const am = $("am"); let le = null;        // le: { khoa, u, ten } của file lẻ đang nằm trên thanh
const nguonCa = v => `/api/viec/${v.ma}/file/${v.ra?.video ? "video" : "wav"}?v=${v.luc}`;
function ngung() { am.pause(); am.removeAttribute("src"); choCau = dangCau = -1; che = ""; le = null; toCau(); veThanhPhat(); }
// Nghe một file lẻ. khoa: tên riêng của nguồn, nút có data-phat trùng khóa thì sáng lên. giay: nghe từ giây này. im: chỉ thay file, chưa phát
function phatLe(khoa, ten, u, giay = 0, im = false) {
  dungLai = true; choCau = dangCau = -1; che = "le"; le = { khoa, ten, u }; toCau();
  am.src = u; am.addEventListener("loadedmetadata", () => { if (giay && le?.u === u && giay < am.duration) am.currentTime = giay; }, { once: true });
  if (!im) am.play().catch(e => { if (e.name === "NotSupportedError") bao("Không mở được âm thanh này. File có thể đã bị xóa hoặc chuyển đi.", false, true); }); veThanhPhat();
}
function veThanhPhat() {
  const coBai = bai && (bai.xong?.length || bai.trang_thai === "xong"); $("phat").hidden = !(che === "le" || coBai);
  $("p-ten").textContent = $("p-ten").title = che === "le" ? le.ten : bai?.ten || ""; veNutPhat();
}
function veNutPhat() {
  const chay = !am.paused; $("p-nut").classList.toggle("chay", chay); $("p-nut").ariaLabel = $("p-nut").title = chay ? "Tạm ngừng" : "Phát"; $("p-dung").disabled = !chay && !am.currentTime && choCau < 0;
  document.querySelectorAll("[data-phat]").forEach(b => b.classList.toggle("dang", chay && che === "le" && b.dataset.phat === le.khoa));
}
function phatTiep(i) {
  if (!bai) return;
  if (bai.trang_thai === "xong") { if (!bai.moc_gio) return; choXong = -1; phatCa(bai.moc_gio[i]?.[0] ?? 0); return; }
  if (!dang(bai)) { choCau = -1; return; }
  if (choXong < 0 && bai.xong?.includes(i)) { choCau = -1; che = "cau"; dangCau = i; am.src = `/api/viec/${bai.ma}/cau/${i}?v=${bai.luc}`; am.play().catch(() => {}); toCau(); veThanhPhat(); }
  else choCau = i;
}
function phatCa(giay) {
  choCau = -1; const u = nguonCa(bai);
  const di = () => { am.currentTime = giay; am.play().catch(() => {}); };
  if (che !== "ca" || !am.src.endsWith(u)) { che = "ca"; le = null; am.src = u; am.addEventListener("loadedmetadata", di, { once: true }); veThanhPhat(); } else di();
}
function ngheTu(i) { dungLai = false; if (bai.trang_thai === "xong") phatCa(bai.moc_gio[i][0]); else phatTiep(i); }
am.onended = () => { if (che === "cau") { const i = dangCau + 1; if (i < bai.cau.length) setTimeout(() => phatTiep(i), 180); else if (dang(bai)) choCau = -1; } };
am.onplay = am.onpause = am.onemptied = veNutPhat;
am.ontimeupdate = () => {
  const t = am.currentTime, d = am.duration || 0;
  if (che === "ca") { const m = bai.moc_gio || []; let i = m.findIndex(x => t < x[1]); if (i !== dangCau) { dangCau = i; toCau(); } }
  if (document.activeElement !== $("p-keo") || !am.paused) $("p-keo").value = t;
  $("p-keo").max = d || 1; $("p-gio").textContent = phut(t); $("p-dai").textContent = phut(isFinite(d) ? d : 0); if (!t || t < 1) veNutPhat();
};
am.onloadedmetadata = am.ontimeupdate;
function toCau() { [...$("cau").children].forEach((li, i) => { const x = i === dangCau; if (x && !li.classList.contains("dang")) li.scrollIntoView({ block: "nearest" }); li.classList.toggle("dang", x); }); }
$("p-keo").oninput = () => { am.currentTime = +$("p-keo").value; };
$("p-nut").onclick = () => {
  if (!am.paused) { dungLai = true; am.pause(); return; }
  if (che === "le") { am.play().catch(() => {}); return; }
  if (!bai) return; dungLai = false; if (che && am.src && !am.ended) am.play().catch(() => {}); else ngheTu(0);
};
// Dừng hẳn: về đầu, và không tự phát câu kế tiếp khi bài đang đọc dở
$("p-dung").onclick = () => { dungLai = true; choCau = -1; am.pause(); if (che === "cau") { am.removeAttribute("src"); che = ""; dangCau = -1; toCau(); } else if (am.src) am.currentTime = 0; veNutPhat(); };
document.addEventListener("keydown", e => { if (e.code === "Space" && !/INPUT|TEXTAREA|BUTTON|SELECT/.test(e.target.tagName) && !$("phat").hidden) { e.preventDefault(); $("p-nut").click(); } });

// ---------- Cấu hình (lưu trong Phòng thu) ----------
const GOC_CH = "Bản gốc";
function dienCH(s, g, chon) {
  const ds = [GOC_CH, ...g.cau_hinh], k = g.ten + "|" + ds.join("|") + g.ch_mac_dinh;
  if (s.dataset.k !== k) { s.dataset.k = k; s.replaceChildren(...ds.map(x => h("option", { value: x, textContent: x + (x === g.ch_mac_dinh && ds.length > 1 ? " (mặc định)" : "") }))); }
  if (document.activeElement !== s) s.value = ds.includes(chon) ? chon : g.ch_mac_dinh;
}
let chuCH = "";      // cấu hình người dùng tự chọn cho lần này; rỗng = theo mặc định của giọng
function veCauHinh() {
  const g = TT?.giong.find(x => x.ten === $("chon-giong").value); $("o-ch").hidden = !g || !g.cau_hinh.length;
  if (g) dienCH($("chon-ch"), g, chuCH || g.ch_mac_dinh);
}
$("chon-ch").onchange = () => { chuCH = $("chon-ch").value; };

// ---------- Bài đã đọc ----------
async function napLichSu() {
  const ds = await goi("/api/lich_su").catch(() => []);
  $("cu").hidden = false;
  const NGAY = / - (\d\d-\d\d \d\dh\d\d)$/;      // ngày giờ ở cuối tên bài, chuyển xuống dòng nhỏ
  $("lich-su").replaceChildren(...(ds.length ? ds.slice(0, 30).map(x => h("li", {}, h("button", {
    ariaCurrent: String(bai?.ma === x.ma), onclick: lam(async () => {
      const v = await goi("/api/viec/" + x.ma); ngung(); chu.value = v.loai === "doc" ? v.chu : chu.value; dem(); hienBai(v); napLichSu(); if (dang(v)) theoDoi(v.ma);
    })
  }, x.ten.replace(NGAY, ""), h("small", { textContent: (x.ten.match(NGAY)?.[1].concat(", ") || "") + ({ xong: (x.loai === "video" ? "Video, " : "") + phut(x.dai || 0), loi: "Bị lỗi", dung: "Đọc dở" }[x.trang_thai] || "Đang đọc") })))) : [h("li", { className: "nhat", textContent: "Các bài bạn đọc sẽ nằm ở đây." })]));
}

// ---------- Giọng ----------
const BUOC = ["Cài phần mềm", "Nghe file và chép lời", "Đọc thử khi chưa train", "Train giọng (lâu nhất)", "Tạo các bản nghe thử"];
const moDs = {};      // phần xếp gọn nào đang mở, để vẽ lại không bị đóng
let chep = {}, chonTrain = {};      // chonTrain: mức đang chọn của giọng chưa train, theo tên
const gioPhut = s => { const p = Math.round(s / 60); return p < 60 ? `${p} phút` : `${Math.floor(p / 60)} giờ${p % 60 ? ` ${p % 60} phút` : ""}`; };
const RO = 0.6;      // đo trên 2 giờ video thật: khoảng 60% thời lượng là giọng rõ dùng được
const MUC_PHUT = [[30, "Ít: 30 phút giọng rõ"], [60, "Đủ: 60 phút giọng rõ (nên dùng)"], [120, "Nhiều: 120 phút giọng rõ"]];
const MUC_BUOC = [[1000, "Nhanh: 1.000 bước"], [1500, "Vừa: 1.500 bước (nên dùng)"], [3000, "Kỹ: 3.000 bước"]];
const gioTrain = n => gioPhut(n / 1000 * 22 * 60);      // máy Radeon 8060S cắm sạc: 100 bước khoảng 2,2 phút

// Thanh "đã đủ chưa" và hai lựa chọn khi tạo giọng
function chonMuc(g, khoa) {
  const ts = chonTrain[g.ten] ??= { ...g.thong_so }, dai = g.video.reduce((t, f) => t + Math.max(0, f.dai || 0), 0), can = ts.phut * 60 / RO, o = [];
  if (g.video.length && !g.da_chot) {
    const cho = g.video.some(f => f.dai === null), ro = dai * RO / 60;
    o.push(h("div", { className: "du" }, h("strong", { textContent: cho ? "Đang đo độ dài các file..." : `Đã có ${gioPhut(dai)} ghi âm` }), h("progress", { max: can, value: Math.min(dai, can), ariaLabel: "Lượng ghi âm so với mức nên có" }),
      cho ? null : h("span", { className: "nhat", textContent: ro < 8 ? "Còn ít quá, có thể không đủ câu để train. Hãy thêm file." : dai < can ? `Tạo giọng được rồi. Muốn đủ mức đang chọn thì thêm khoảng ${gioPhut(can - dai)} nữa.` : "Đủ rồi, không cần thêm. Máy gom đủ giọng rõ thì tự thôi nghe." })));
  }
  const oChon = (nhan, k, muc, ghi) => { const s = h("select", { disabled: khoa, onchange: () => { ts[k] = +s.value; veGiong(); } }, ...muc.map(([v, t]) => h("option", { value: v, textContent: t }))); s.value = ts[k]; return h("label", {}, nhan + " ", s, h("small", { textContent: ghi })); };
  if (!g.da_chot) o.push(h("div", { className: "chon-train" },
    oChon("Dùng bao nhiêu giọng", "phut", MUC_PHUT, `Cần khoảng ${gioPhut(can)} ghi âm, vì chỗ im lặng và chỗ nghe không rõ bị bỏ đi.`),
    oChon("Train kỹ tới đâu", "buoc", MUC_BUOC, `Phần train mất khoảng ${gioTrain(ts.buoc)} trên máy Radeon 8060S cắm sạc. ` + { 1000: "Đã giống gần bằng mức Kỹ.", 1500: "Giống gần bằng mức Kỹ, chỉ mất nửa thời gian.", 3000: "Giống hơn mức Vừa rất ít, tai khó nhận ra." }[ts.buoc])));
  return o;
}
const giaiThich = g => h("details", { open: !!moDs["?" + g.ten], ontoggle: e => { moDs["?" + g.ten] = e.target.open; } }, h("summary", { textContent: "Máy tạo giọng thế nào?" }), h("ol", {},
  ...["Máy nghe các file, chép lời và cắt thành câu 2-12 giây. Câu nào nghe không chắc chữ thì bỏ.",
    "Máy có sẵn một bộ đọc đã biết nói tiếng Việt. Train là cho nó nghe đi nghe lại các câu của bạn để quen cách nói của bạn, mỗi bước khoảng 100 giây tiếng.",
    "Máy giữ riêng vài câu không cho học, dùng để chấm điểm. Bản nào sai ít nhất thì được chọn sẵn, bạn vẫn nghe thử và đổi được."].map(t => h("li", { textContent: t }))),
  h("p", { className: "nhat", textContent: "File tốt quan trọng hơn file nhiều: một người nói, không nhạc, không vang, cùng một micro, nói tự nhiên như lúc bạn muốn máy đọc. Các thông số khác (tốc độ học, cỡ mỗi bước...) máy tự đặt, vì chỉnh sai thì giọng hỏng mà không giống hơn." }));
const nutNghe = (khoa, ten, u, chuNut = "Nghe") => { const b = h("button", { textContent: chuNut, ariaLabel: "Nghe " + ten, onclick: () => phatLe(khoa, ten, u) }); b.dataset.phat = khoa; if (che === "le" && le.khoa === khoa && !am.paused) b.classList.add("dang"); return b; };

function theGiong(g) {
  const t = g.tien_do || {}, chay = TT.train === g.ten, u = "/api/giong/" + encodeURIComponent(g.ten), xong = g.da_train && !chay;
  const nut = (chu, f, lop = "") => h("button", { textContent: chu, className: lop, onclick: lam(f) });
  const the = h("section", { className: "the" }, h("div", { className: "dau" }, h("h3", { textContent: g.ten + (g.tieng ? `, ${g.tieng.replace("T", "t")}` : "") }), h("button", { textContent: "Sửa", ariaLabel: `Sửa giọng ${g.ten}`, onclick: lam(() => moSua(g)) })), g.ghi_chu ? h("p", { className: "nhat ghi-chu", textContent: g.ghi_chu }) : null);
  if (xong) {
    if (g.moc.length > 1) {
      the.append(h("p", { className: "nhat", textContent: "Nghe thử rồi chọn bản giống bạn nhất. Bản được chọn dùng cho cả phần Đọc lẫn AI." }));
      the.append(h("div", { className: "moc" }, ...g.moc.map(m => {
        const chon = String(m) === g.chon, f = `1_da_train_moc_${m}.wav`;
        return h("div", { className: chon ? "chon" : "" }, h("strong", { textContent: "Bản " + m }), g.thu.includes(f) ? nutNghe(`thu ${g.ten} ${m}`, `Bản ${m}, giọng ${g.ten}`, `${u}/thu/${f}`, "Nghe thử") : null,
          chon ? h("span", { textContent: "Đang dùng" }) : nut("Dùng bản này", async () => { await goi(u + "/chon", { moc: String(m) }); await lamMoi(true); }));
      })));
    }
    the.append(h("div", { className: "hang" }, nut("Chỉnh trong Phòng thu", async () => { await moPT(g.ten); sang("phong"); }, "chinh"),
      nut("Đọc thử", () => { $("chon-giong").value = g.ten; $("chon-giong").onchange(); sang("doc"); chu.focus(); }), nut("Mở thư mục kết quả", () => goi("/api/mo", { cai: "ket_qua", giong: g.ten })),
      nut("Xuất ra file zip", async () => { bao("Đang xuất giọng...", true); const r = await goi(u + "/xuat", {}); bao("Đã xuất: " + r.file); })));
    return the;
  }
  const b = +t.buoc || 0;
  if (b) the.append(h("ol", { className: "buoc" }, ...BUOC.map((x, i) => h("li", { textContent: `${i + 1}. ${x}`, className: i + 1 < b ? "roi" : i + 1 === b ? "nay" : "" }))));
  if (chay) { const p = h("progress", { max: 1 }); if (t.tong > 0) p.value = t.xong / t.tong; the.append(p); }
  if (t.chu) the.append(h("p", { textContent: t.chu, className: t.trang_thai === "loi" ? "loi" : "" }));
  if (!chay && b < 4) {
    const c = chep[g.ten];
    const o = h("div", { className: "tha" }, h("p", { textContent: c || "Kéo video, file âm thanh hoặc cả thư mục vào đây. Loại nào cũng nhận. Chỉ dùng file có MỘT người nói, không nhạc nền." }),
      h("button", { textContent: "Chọn file", disabled: !!c, onclick: () => { $("f-video").onchange = () => { themVideo(g.ten, [...$("f-video").files]); $("f-video").value = ""; }; $("f-video").click(); } }),
      h("button", { textContent: "Lấy từ link YouTube", disabled: !!c, onclick: lam(() => moLink(g)) }));
    o.ondragover = e => { e.preventDefault(); o.classList.add("keo"); }; o.ondragleave = () => o.classList.remove("keo");
    o.ondrop = e => { e.preventDefault(); o.classList.remove("keo"); if (!c) layFile(e.dataTransfer).then(ds => themVideo(g.ten, ds, true)); };
    the.append(o); const l = g.link;
    if (l) {
      const loi = l.loi.length ? h("details", {}, h("summary", { className: "loi", textContent: `${l.loi.length} video không tải được` }), h("ul", {}, ...l.loi.map(t => h("li", { textContent: t })))) : null;
      the.append(h("div", { className: "du" }, l.xong < l.tong ? h("strong", { textContent: `${l.dang ? "Đang tải" : "Đã dừng tải"}, xong ${l.xong}/${l.tong} video${l.dang && l.tu_train ? ". Tải xong máy tự tạo giọng" : ""}` }) : null,
        l.xong < l.tong ? h("progress", { max: 1, value: l.phan, ariaLabel: "Tiến độ tải" }) : null, loi,
        l.dang ? nut("Dừng tải", async () => { await goi(u + "/link/dung", {}); await lamMoi(); }) : nut(l.xong < l.tong ? "Tải tiếp" : "Thử tải lại", async () => { await goi(u + "/link/tiep", {}); await lamMoi(); })));
    }
    if (g.video.length) the.append(h("details", { open: moDs[g.ten] ?? g.video.length < 6, ontoggle: e => { moDs[g.ten] = e.target.open; } }, h("summary", { textContent: `${g.video.length} file đã nhận` }),
      h("ul", { className: "ds-file" }, ...g.video.map(f => h("li", {}, `${f.ten} (${f.dai === null ? "đang đo" : f.dai < 0 ? "không có tiếng" : f.dai ? gioPhut(Math.max(60, f.dai)) : "không rõ độ dài"})`, h("button", { className: "nut-nho", textContent: "Bỏ", ariaLabel: `Bỏ file ${f.ten}`, disabled: !!c || !!g.link?.dang, onclick: boFile(g, f) })))),
      nut("Mở thư mục chứa file", () => goi("/api/mo", { cai: "video", giong: g.ten }))));
    the.append(...chonMuc(g, !!c), giaiThich(g));
  }
  const hang = h("div", { className: "hang" });
  if (chay) hang.append(nut("Tạm dừng", async () => { if (await hoi("Tạm dừng? Phần đã làm được giữ lại, chỉ mất vài phút gần nhất.", false, "Tạm dừng")) { await goi("/api/train/dung", {}); await lamMoi(true); } }));
  else { const n = nut(b ? "Chạy tiếp" : "Bắt đầu tạo giọng", async () => { await goi(u + "/train", chonTrain[g.ten] || {}); await lamMoi(true); }, "chinh"); n.disabled = !g.video.length || !!g.link?.dang || !!chep[g.ten] || !!TT.train; hang.append(n); }
  if (b) hang.append(nut("Xem nhật ký", () => goi("/api/mo", { cai: "nhat_ky", giong: g.ten })));
  the.append(hang);
  if (chay) the.append(h("p", { className: "nhat", textContent: "Đóng cửa sổ này máy vẫn chạy. Mất điện hay tắt máy: đăng nhập lại là tự làm tiếp từ chỗ dở." }));
  return the;
}
const gui = (u, f, tien) => new Promise((ok, hong) => {
  const x = new XMLHttpRequest(); x.open("PUT", u); x.upload.onprogress = e => tien(e.loaded / e.total);
  x.onload = () => { const j = JSON.parse(x.responseText || "{}"); x.status < 300 ? ok(j) : hong(new Error(j.detail || "Chép bị lỗi.")); };
  x.onerror = () => hong(Object.assign(new Error("Chép bị ngắt, hãy thử lại."), { ngat: true })); x.send(f);
});
const themVideo = lam(async (ten, ds, tuThuMuc) => {
  const co = new Set(TT.giong.find(g => g.ten === ten).video.map(f => f.ten + "|" + f.co)), nhan = ds.filter(f => TT.duoi.some(d => f.name.toLowerCase().endsWith(d))), loi = [];
  if (!nhan.length) throw new Error("Không thấy file âm thanh hay video nào.");
  if (!tuThuMuc && nhan.length < ds.length) loi.push(`${ds.length - nhan.length} file không phải âm thanh hay video.`);
  ds = nhan.filter(f => !co.has(f.name + "|" + f.size));      // thả lại file đã có thì bỏ qua
  try {
    for (const [i, f] of ds.entries()) try {
      await gui(`/api/giong/${encodeURIComponent(ten)}/video/${encodeURIComponent(f.name)}`, f, t => { chep[ten] = `Đang chép ${i + 1}/${ds.length}: ${f.name} (${Math.round(t * 100)}%)`; veGiong(); });
    } catch (e) { loi.push(e.message); if (e.ngat) break; }
  } finally { delete chep[ten]; await lamMoi(true); }
  if (loi.length) bao(loi.slice(0, 5).join(" "), true, true);
});
async function napTieng(s) {
  const ds = (await goi("/api/cai_dat")).khac.flatMap(m => m.tieng.map(([ma, chu]) => [`${ma}|${m.ten}`, `${chu} (mô hình ${m.ten})`]));      // chưa bỏ thêm mô hình nào thì không hỏi, mặc định tiếng Việt
  s.replaceChildren(...[["", "Tiếng Việt"], ...ds].map(([value, textContent]) => h("option", { value, textContent }))); return ds.length > 0;
}
$("tao").onclick = lam(async () => {
  $("hop-t").hidden = !await napTieng($("hop-tieng"));
  const t = await hoi("Đặt tên cho giọng mới, ví dụ tên người nói:", true, "Tạo"), tieng = $("hop-tieng").value; $("hop-t").hidden = true;
  if (t) { await goi("/api/giong", { ten: t, tieng }); await lamMoi(true); }
});
$("nhap").onclick = () => $("f-zip").click();
$("f-zip").onchange = lam(async () => {
  const f = $("f-zip").files[0]; $("f-zip").value = ""; if (!f) return;
  const t = await hoi("Đặt tên cho giọng vừa nhận:", f.name.replace(/\.zip$/i, "").replace(/^Giong - /, "").replace(/[^\p{L}\p{M}\p{N} _-]/gu, " ").trim(), "Nhận"); if (!t) return;
  await gui("/api/nhap/" + encodeURIComponent(t), f, p => bao(`Đang nhận giọng: ${Math.round(p * 100)}%`)); bao(`Đã nhận giọng ${t}.`); await lamMoi(true);
});
let veCu = "";
function veGiong() {
  const k = JSON.stringify([TT.giong, TT.train, chep, chonTrain]); if (k === veCu) return; veCu = k;
  $("ds-giong").replaceChildren(...(TT.giong.length ? TT.giong.map(theGiong) : [h("p", { textContent: "Chưa có giọng nào. Nhanh nhất là bấm “Tạo giọng từ link YouTube” rồi dán link kênh của bạn. Có sẵn file thì bấm “Tạo giọng từ file”." })]));
}

goi("/api/song").then(s => { $("ban").textContent = s.ban; }).catch(() => {});
$("dong-goi").onclick = lam(async () => { const r = await goi("/api/dong_goi", {}); bao("Đã đóng gói: " + r.file); });

// ---------- Trạng thái chung ----------
async function lamMoi() {
  try { TT = await goi("/api/trang_thai"); } catch (e) { $("may").textContent = ""; if (e.mat) bao(e.message, true, true); return; }
  if ($("bao").textContent.startsWith("Phần mềm đã tắt")) bao("");
  $("may").textContent = TT.train ? "Đang tạo giọng, tạm thời chưa đọc được" : TT.mo_hinh === "dang_nap" ? "Đang nạp mô hình..." : TT.mo_hinh === "dang_doc" ? "Đang đọc" + (TT.nhanh.so_ban > 1 ? `, ${TT.nhanh.so_ban} bản cùng lúc` : "") + (TT.pin ? ". Đang chạy pin nên chậm" : "") : TT.tren === "cpu" ? "Sẵn sàng (không có GPU nên đọc chậm)" : TT.pin ? "Sẵn sàng. Đang chạy pin nên đọc chậm, hãy cắm sạc" : "Sẵn sàng";
  const ds = TT.giong.filter(g => g.san_sang).map(g => g.ten), s = $("chon-giong"), k = ds.join("|");
  if (s.dataset.k !== k) {
    s.dataset.k = k; const cu = s.value || localStorage.giong; s.replaceChildren(...ds.map(x => h("option", { value: x, textContent: x })));
    s.value = ds.includes(cu) ? cu : ds.includes(TT.mac_dinh) ? TT.mac_dinh : ds[0] || ""; $("o-giong").hidden = ds.length < 2;
  }
  veCauHinh(); veGiong(); nutDoc(); document.dispatchEvent(new Event("tt"));
}
(async () => { dem(); await lamMoi(); if (TT && !TT.giong.some(g => g.san_sang)) sang("giong"); else sangKiem(); napLichSu(); setInterval(() => { if (!document.hidden) lamMoi(); }, 2000); })();
