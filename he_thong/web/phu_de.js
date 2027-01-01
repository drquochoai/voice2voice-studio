"use strict";
// Mục Phụ đề: thả file là đọc, theo dõi hàng loạt. Dùng chung $, h, goi, bao, lam, hoi, TT, dienCH, nutNghe, hienBai của giao_dien.js.
const PD = { ds: [], ch: "", dangGui: "" };
const DUOI_PD = /\.(srt|vtt|ass|ssa|sub|sbv|lrc|smi|sami|ttml|dfxp|xml)$/i;
const gPD = () => TT?.giong.find(x => x.ten === $("pd-giong").value);

// Lấy mọi file từ thứ vừa thả, kể cả nằm trong thư mục
async function layFile(dt) {
  const goc = [...dt.items].map(x => x.webkitGetAsEntry?.()).filter(Boolean), ds = []; if (!goc.length) return [...dt.files];
  const di = async e => {
    if (e.isFile) { ds.push(await new Promise((ok, hong) => e.file(ok, hong))); return; }
    const r = e.createReader(); for (;;) { const k = await new Promise((ok, hong) => r.readEntries(ok, hong)); if (!k.length) break; for (const x of k) await di(x); }
  };
  for (const e of goc) await di(e); return ds;
}

const themPD = lam(async ds => {
  if (PD.dangGui) throw new Error("Đang nhận các file trước, chờ chút rồi thả tiếp.");
  ds = ds.filter(f => DUOI_PD.test(f.name) && !/\(khớp giọng\)\.srt$/i.test(f.name)).sort((a, b) => a.name.localeCompare(b.name, "vi", { numeric: true }));
  if (!ds.length) throw new Error("Không thấy file phụ đề nào. Nhận các đuôi .srt .vtt .ass .ssa .sub .sbv .lrc .smi .ttml .dfxp");
  if (!gPD()) throw new Error("Chưa có giọng nào sẵn sàng. Hãy tạo giọng trước ở mục Tạo giọng.");
  const d = new Date(), n2 = x => String(x).padStart(2, "0"), loi = [];
  const q = new URLSearchParams({ giong: $("pd-giong").value, cau_hinh: $("pd-ch").value, toc_do: $("pd-td").value, kieu: $("pd-kieu").value, nhanh: $("pd-nhanh").value, dich: $("pd-dich").value, lo: `${n2(d.getDate())}-${n2(d.getMonth() + 1)} ${n2(d.getHours())}h${n2(d.getMinutes())}` });
  try {
    for (const [i, f] of ds.entries()) {
      PD.dangGui = `Đang nhận file ${i + 1}/${ds.length}`; $("pd-tt").textContent = PD.dangGui;
      const r = await fetch(`/api/phu_de/${encodeURIComponent(f.name)}?${q}`, { method: "PUT", body: f }).catch(() => { throw Object.assign(new Error("Phần mềm đã tắt. Hãy bấm đúp BAM_VAO_DAY để mở lại."), { mat: true }); });
      if (!r.ok) loi.push((await r.json().catch(() => ({}))).detail || `${f.name}: không nhận được`);
    }
  } finally { PD.dangGui = ""; await napPD(); }
  if (loi.length) bao(`${loi.length} file không đọc được. ${loi.slice(0, 5).join(" ")}`, true, true);
});

const dangPD = x => x.trang_thai === "cho" || x.trang_thai === "dang_doc";
function dongPD(x) {
  const d = x.trang_thai === "dang_doc", nut = (t, f) => h("button", { textContent: t, ariaLabel: `${t} ${x.ten}`, onclick: lam(f) });
  const chu = { cho: x.dich ? `Đang dịch ${x.dich[0]}/${x.dich[1]} câu` : (x.chuan_bi != null ? `Đang chuẩn bị chữ${x.chuan_bi ? ` ${x.chuan_bi}` : ""}` : "Đang chờ") + (x.n ? `, ${x.n} câu` : ""), dang_doc: x.ghep ? "Đang ghép thành file..." : `Đang đọc ${x.xong || 0}/${x.n || "?"} câu`, dung: "Đã dừng", loi: x.loi, xong: `${phut(x.dai || 0)}, ${x.n} câu${x.luu_y ? `, ${x.luu_y} chỗ trễ hơn phụ đề` : ""}` }[x.trang_thai];
  return h("div", { className: "dong-pd" }, h("div", { className: "ten" }, x.ten, h("small", { className: x.trang_thai === "loi" ? "loi" : "", textContent: chu })),
    d ? h("progress", { max: 1, value: x.n ? (x.xong || 0) / x.n : 0 }) : null,
    x.trang_thai === "xong" ? nutNghe("pd " + x.ma, x.ten, `/api/viec/${x.ma}/file/mp3?v=${x.luc}`) : null,
    x.trang_thai === "xong" ? nut("Xem từng câu", async () => { const v = await goi("/api/viec/" + x.ma); ngung(); sang("doc"); hienBai(v); }) : null,
    x.trang_thai === "xong" ? nut("Mở thư mục", () => goi("/api/mo", { cai: "bai", ma: x.ma })) : null,
    dangPD(x) ? nut("Dừng", async () => { await goi(`/api/viec/${x.ma}/dung`, {}); await napPD(); }) : null,
    ["dung", "loi"].includes(x.trang_thai) ? nut("Đọc tiếp", async () => { await goi(`/api/viec/${x.ma}/doc_lai`, {}); await napPD(); }) : null,
    ["dung", "loi"].includes(x.trang_thai) ? nut("Bỏ", async () => { if (await hoi(`Bỏ “${x.ten}” khỏi danh sách? Phần đã đọc của file này sẽ mất, muốn đọc thì phải làm lại từ đầu.`, false, "Bỏ file này")) { await goi(`/api/viec/${x.ma}/bo`, {}); await napPD(); } }) : null);
}
let vePDcu = "";
function vePD() {
  const ds = PD.ds, k = JSON.stringify(ds), dang = ds.filter(dangPD);
  // tiến độ tính trên các lô còn file đang chạy
  const lo = new Set(dang.map(x => x.giong + x.lo)), nhom = ds.filter(x => lo.has(x.giong + x.lo)), xong = nhom.filter(x => !dangPD(x)).length;
  $("pd-tt").textContent = PD.dangGui || (dang.length ? `Xong ${xong}/${nhom.length} file` : ""); $("pd-dung").hidden = !dang.length; $("pd-tiep").hidden = !ds.some(x => x.trang_thai === "dung" || x.trang_thai === "loi");
  $("pd-tien").hidden = !dang.length; if (dang.length) $("pd-tien").value = (xong + dang.reduce((t, x) => t + (x.n ? (x.xong || 0) / x.n : 0), 0)) / nhom.length;
  if (k === vePDcu) return; vePDcu = k;
  const cac = new Map(); for (const x of ds) { const t = x.giong + "|" + x.lo; cac.has(t) ? cac.get(t).push(x) : cac.set(t, [x]); }
  $("pd-ds").replaceChildren(...(ds.length ? [...cac.values()].map(l => h("section", { className: "the lo" }, h("h3", { textContent: `${l[0].lo}, giọng ${l[0].giong}, ${l.length} file` }), ...l.reverse().map(dongPD))) : [h("p", { className: "nhat", textContent: "Chưa có file nào." })]));
}
async function napPD() { PD.ds = await goi("/api/phu_de"); vePD(); }

$("pd-chon").onclick = () => $("f-pd").click(); $("pd-chon-tm").onclick = () => $("f-pd-tm").click();
for (const id of ["f-pd", "f-pd-tm"]) $(id).onchange = () => { const ds = [...$(id).files]; $(id).value = ""; if (ds.length) themPD(ds); };
$("phude").ondragover = e => { if (e.dataTransfer.types.includes("Files")) { e.preventDefault(); $("pd-tha").classList.add("keo"); } };
$("phude").ondragleave = e => { if (!$("phude").contains(e.relatedTarget)) $("pd-tha").classList.remove("keo"); };
$("phude").ondrop = lam(async e => { e.preventDefault(); $("pd-tha").classList.remove("keo"); const ds = await layFile(e.dataTransfer); await themPD(ds); });
// thả trượt ra ngoài khung thì trình duyệt không được mở file đó thay cho phần mềm
for (const s of ["dragover", "drop"]) window.addEventListener(s, e => { if (e.dataTransfer?.types.includes("Files")) e.preventDefault(); });

$("pd-dung").onclick = lam(async () => { if (await hoi("Dừng tất cả file đang chờ và đang đọc? Phần đã đọc được giữ lại.", false, "Dừng tất cả")) { await goi("/api/phu_de/dung", {}); await napPD(); } });
$("pd-tiep").onclick = lam(async () => { await goi("/api/phu_de/tiep", {}); await napPD(); });
$("pd-mo").onclick = lam(() => goi("/api/mo", { cai: "phu_de", giong: $("pd-giong").value }));
$("pd-chep").onclick = lam(async () => { await navigator.clipboard.writeText($("pd-lenh").textContent); $("pd-chep").textContent = "Đã chép"; setTimeout(() => $("pd-chep").textContent = "Chép lệnh", 2000); });

function veChonPD() {
  const ds = TT.giong.filter(g => g.san_sang).map(g => g.ten), s = $("pd-giong"), k = ds.join("|");
  if (s.dataset.k !== k) { s.dataset.k = k; const cu = s.value || $("chon-giong").value; s.replaceChildren(...ds.map(x => h("option", { value: x, textContent: x }))); s.value = ds.includes(cu) ? cu : ds[0] || ""; }
  $("o-pd-giong").hidden = ds.length < 2; const g = gPD(); $("o-pd-ch").hidden = !g?.cau_hinh.length; if (g) dienCH($("pd-ch"), g, PD.ch || g.ch_mac_dinh);
  $("o-pd-nhanh").hidden = $("pd-kieu").value === "lien";
  const bat = TT.goc + "\\DOC_PHU_DE.bat", p = [`${bat.includes(" ") ? `"${bat}"` : bat} "D:\\Phu de"`, `-Giong "${s.value}"`]; if (g?.cau_hinh.length) p.push(`-CauHinh "${$("pd-ch").value}"`);
  if ($("pd-td").value !== "1") p.push(`-TocDo ${$("pd-td").value}`); if ($("pd-kieu").value === "lien") p.push("-DocLien"); else p.push(`-Nhanh ${$("pd-nhanh").value}`); if ($("pd-dich").value) p.push("-KhongDich");
  $("pd-may-dich").textContent = TT.may_dich ? `Phụ đề khác tiếng với giọng thì ${TT.may_dich} dịch trước rồi mới đọc.` : "Phụ đề tiếng nước ngoài: chọn máy dịch ở Cài đặt, mục Dịch phụ đề, rồi thả vào đây là được.";
  p.push(`-Ra "D:\\Am thanh"`); $("pd-lenh").textContent = p.join(" ");
}
for (const [id, k] of [["pd-td", "pdTd"], ["pd-kieu", "pdKieu"], ["pd-nhanh", "pdNhanh"], ["pd-dich", "pdDich"]]) { if (localStorage[k]) $(id).value = localStorage[k]; $(id).onchange = () => { localStorage[k] = $(id).value; veChonPD(); }; }
$("pd-ch").onchange = () => { PD.ch = $("pd-ch").value; veChonPD(); }; $("pd-giong").onchange = () => { PD.ch = ""; veChonPD(); };
document.addEventListener("tt", lam(async () => { veChonPD(); if (!$("phude").hidden && !PD.dangGui) await napPD(); }));
document.addEventListener("sang", e => { if (e.detail === "phude" && TT) lam(napPD)(); });
