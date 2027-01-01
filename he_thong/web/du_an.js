"use strict";
// Mục Lồng tiếng: mỗi dự án gom nhiều video nhỏ, ghép thành một video. Dùng chung $, h, goi, bao, lam, hoi, gui, TT, dienCH, phut của giao_dien.js và layFile của phu_de.js.
const DA = { ds: [], ma: localStorage.duAn || "", gui: "", hen: 0, dong: new Map() };
const DUOI_VIDEO = /\.(mp4|m4v|mkv|webm|mov|avi|wmv|flv|3gp|3g2|mpe?g|m?ts|m2ts|vob|ogv|asf|rmvb|rm|f4v)$/i;
const daNay = () => DA.ds.find(x => x.ma === DA.ma), uDA = d => `/api/du_an${d ? "/" + d : ""}`;
const tenTieng = ma => { try { return new Intl.DisplayNames(["vi"], { type: "language" }).of(ma); } catch { return ma; } };
function nhanDA(p) { const i = DA.ds.findIndex(x => x.ma === p.ma); if (i < 0) DA.ds.unshift(p); else DA.ds[i] = p; veDA(); }

async function napDA() {
  clearTimeout(DA.hen); DA.ds = await goi(uDA()); veDA();
  if (!$("long").hidden) DA.hen = setTimeout(lam(napDA), DA.ds.some(x => x.chay || x.dang_ghep) ? 1000 : 5000);
}
const caiDA = () => ({ giong: $("da-giong").value, cau_hinh: $("da-ch").value, am_goc: +$("da-goc").value, duyet: $("da-duyet").value === "1", ghep: $("da-ghep").value === "1" });
/** Chưa có dự án thì thả video vào là tự tạo. */
async function canDA(ten) { if (!daNay()) { const p = await goi(uDA(), { ten, ...caiDA() }); DA.ma = localStorage.duAn = p.ma; nhanDA(p); } return daNay(); }

const themDA = lam(async ds => {
  if (DA.gui) throw new Error("Đang nhận các video trước, chờ chút rồi thả tiếp.");
  // phụ đề gửi sau video, vì phải khớp tên với video đã có
  const xep = (a, b) => DUOI_PD.test(a.name) - DUOI_PD.test(b.name) || a.name.localeCompare(b.name, "vi", { numeric: true });
  ds = ds.filter(f => DUOI_VIDEO.test(f.name) || DUOI_PD.test(f.name)).sort(xep); if (!ds.length) throw new Error("Không thấy video nào. Nhận các đuôi .mp4 .mkv .mov .webm .avi .wmv .ts và nhiều loại khác.");
  const p = await canDA(""), loi = [];
  try {
    for (const [i, f] of ds.entries()) {
      const chu = `Đang nhận ${i + 1}/${ds.length}: ${f.name}`; DA.gui = chu; veDA();
      try { await gui(`${uDA(p.ma)}/file/${encodeURIComponent(f.name)}`, f, x => { DA.gui = `${chu}, ${Math.round(x * 100)}%`; $("da-tt").textContent = DA.gui; }); await napDA(); } catch (e) { loi.push(e.message); if (e.ngat) break; }
    }
  } finally { DA.gui = ""; await napDA(); }
  if (loi.length) bao(`${loi.length} file không nhận được. ${loi.slice(0, 5).join(" ")}`, true, true);
});

// ---------- Danh sách ----------
function dongDA(p, x, i, n) {
  const k = JSON.stringify([x.ten, x.tt, x.co_loi, x.xem, i, n, p.chay]), cu = DA.dong.get(x.id); let o = cu?.k === k ? cu : null;
  if (!o) {
    const nut = (t, f, them) => h("button", { textContent: t, ariaLabel: `${t} ${x.ten}`, onclick: lam(f), ...them }), viec = (d, b = {}) => async () => nhanDA(await goi(`${uDA(p.ma)}/clip/${x.id}/${d}`, b));
    const doi = b => async () => { const ds = daNay().ds.map(y => y.id), j = ds.indexOf(x.id); [ds[j], ds[j + b]] = [ds[j + b], ds[j]]; nhanDA(await goi(uDA(p.ma), { ds })); };
    const chu = h("small", { className: x.tt === "loi" ? "loi" : "" }), tien = h("progress", { max: 1, hidden: true });
    o = { k, chu, tien, e: h("li", { className: "dong-pd" }, h("span", { className: "da-so", textContent: i + 1 }), h("div", { className: "ten" }, x.ten, chu), tien,
      x.tt === "loi" ? nut("Làm lại", viec("lai")) : null,
      x.co_loi ? nut(x.tt === "duyet" ? "Xem và duyệt lời" : "Sửa lời", () => moLoi(p.ma, x.id), { className: x.tt === "duyet" ? "chinh" : "" }) : null,
      x.xem ? nut("Xem", () => goi(`${uDA(p.ma)}/mo`, { cai: "clip", clip: x.id })) : null,
      n > 1 ? nut("↑", doi(-1), { disabled: !i, title: "Đưa lên trước", ariaLabel: `Đưa ${x.ten} lên trước` }) : null, n > 1 ? nut("↓", doi(1), { disabled: i === n - 1, title: "Đưa xuống sau", ariaLabel: `Đưa ${x.ten} xuống sau` }) : null,
      nut("Bỏ", async () => { if (await hoi(`Bỏ “${x.ten}” khỏi dự án? File gốc trên máy bạn không bị đụng tới.`, false, "Bỏ video này")) await viec("bo")(); })) };
    DA.dong.set(x.id, o);
  }
  o.chu.textContent = [x.dai ? phut(x.dai) : "", x.tieng ? tenTieng(x.tieng) : "", x.chu + (x.phan != null && x.tt !== "doc" ? ` ${Math.round(x.phan * 100)}%` : "")].filter(Boolean).join(", ");
  o.tien.hidden = x.phan == null; if (x.phan != null) o.tien.value = x.phan; return o.e;
}
function veDA() {
  if (!TT) return;
  const s = $("da-chon"), k = JSON.stringify(DA.ds.map(x => [x.ma, x.ten])); if (!daNay() && DA.ma !== "moi") DA.ma = DA.ds[0]?.ma || "";
  if (s.dataset.k !== k) { s.dataset.k = k; s.replaceChildren(...DA.ds.map(x => h("option", { value: x.ma, textContent: x.ten })), h("option", { value: "moi", textContent: "Dự án mới" })); }
  const p = daNay(), g = TT.giong.filter(x => x.san_sang); s.value = p ? p.ma : "moi"; $("da-ten").hidden = $("da-xoa").hidden = !p;
  const o = $("da-giong"), kg = g.map(x => x.ten).join("|"), doi = o.dataset.k !== kg || o.dataset.p !== DA.ma;
  if (o.dataset.k !== kg) { const cu = o.value; o.replaceChildren(...g.map(x => h("option", { value: x.ten, textContent: x.ten }))); o.value = g.some(x => x.ten === cu) ? cu : TT.mac_dinh || g[0]?.ten || ""; }
  if (p && (doi || !document.activeElement?.closest("#da-cai"))) { o.value = p.giong; $("da-goc").value = String(p.am_goc); $("da-duyet").value = +p.duyet; $("da-ghep").value = +p.ghep; }
  o.dataset.k = kg; o.dataset.p = DA.ma; const gn = g.find(x => x.ten === o.value); $("o-da-ch").hidden = !gn?.cau_hinh.length; if (gn) dienCH($("da-ch"), gn, p?.cau_hinh || gn.ch_mac_dinh);
  $("da-dich").hidden = !!TT.may_dich;
  const ds = p?.ds || [], xong = ds.filter(x => x.tt === "xong").length, lam_ = p?.chay || p?.dang_ghep;
  for (const id of [...DA.dong.keys()]) if (!ds.some(x => x.id === id)) DA.dong.delete(id);
  const moi = ds.map((x, i) => dongDA(p, x, i, ds.length)), ol = $("da-ds"); if (moi.length !== ol.children.length || moi.some((e, i) => e !== ol.children[i])) ol.replaceChildren(...moi);
  $("da-duoi").hidden = !ds.length && !DA.gui; $("da-trong").hidden = !!ds.length;
  $("da-chay").hidden = !!lam_ || !p?.can; $("da-chay").textContent = ds.some(x => x.tt !== "cho") ? "Làm tiếp" : "Bắt đầu"; $("da-chay").disabled = !!DA.gui; $("da-dung").hidden = !lam_;
  const coRa = p?.ghep && p.ra.video; $("da-xem").hidden = !coRa; $("da-xem").className = p?.can ? "" : "chinh"; $("da-xem").textContent = p?.cu ? "Xem bản ghép cũ" : "Xem video"; $("da-mo").hidden = !xong;
  const tong = ds.reduce((t, x) => t + (x.dai || 0), 0); $("da-tt").className = p?.loi && !DA.gui ? "loi" : "";
  $("da-tt").textContent = DA.gui || p?.loi || (p?.dang_ghep ? `Đang ghép ${ds.length} video${p.phan != null ? ` ${Math.round(p.phan * 100)}%` : ""}` : p?.cho_nguoi ? "Máy đã dịch xong, chờ bạn xem và duyệt lời." : p?.chay ? `Xong ${xong}/${ds.length} video` : coRa && !p.can ? `Đã ghép xong, ${phut(p.dai)}` : `${ds.length} video, tổng ${phut(tong)}`);
  $("da-tien").hidden = !lam_ || p.cho_nguoi; if (lam_) $("da-tien").value = p.dang_ghep ? p.phan || 0 : ds.reduce((t, x) => t + (x.tt === "xong" ? 1 : ({ nghe: .1, dich: .3, duyet: .45, doc: .5 }[x.tt] || 0) + (x.phan || 0) * ({ nghe: .2, dich: .15, doc: .45 }[x.tt] || .1)), 0) / (ds.length || 1);
}

// ---------- Nút ----------
$("da-chon").onchange = () => { DA.ma = $("da-chon").value; localStorage.duAn = DA.ma; veDA(); };
$("da-moi").onclick = lam(async () => { const ten = await hoi("Tên dự án, cũng là tên của video ghép.", true, "Tạo"); if (!ten) return; const p = await goi(uDA(), { ten, ...caiDA() }); DA.ma = localStorage.duAn = p.ma; nhanDA(p); });
$("da-ten").onclick = lam(async () => { const p = daNay(), ten = await hoi("Tên mới của dự án", p.ten, "Lưu"); if (ten && ten !== p.ten) nhanDA(await goi(uDA(p.ma), { ten })); });
$("da-xoa").onclick = lam(async () => { const p = daNay(); if (!await hoi(`Xóa dự án “${p.ten}”? Cả thư mục được chuyển vào DA_XOA, lấy lại được.`, false, "Xóa dự án")) return; await goi(uDA(p.ma) + "/xoa", {}); DA.ma = ""; await napDA(); });
for (const id of ["da-giong", "da-ch", "da-goc", "da-duyet", "da-ghep"]) $(id).onchange = lam(async () => {
  const p = daNay(), d = caiDA(); if (id === "da-giong") delete d.cau_hinh; else if (id !== "da-ch") { delete d.giong; delete d.cau_hinh; } else delete d.giong; if (p) nhanDA(await goi(uDA(p.ma), d)); else veDA();
});
$("da-file").onclick = () => $("f-da").click(); $("da-tm").onclick = () => $("f-da-tm").click();
for (const id of ["f-da", "f-da-tm"]) $(id).onchange = () => { const ds = [...$(id).files]; $(id).value = ""; if (ds.length) themDA(ds); };
$("long").ondragover = e => { if (e.dataTransfer.types.includes("Files")) { e.preventDefault(); $("da-tha").classList.add("keo"); } };
$("long").ondragleave = e => { if (!$("long").contains(e.relatedTarget)) $("da-tha").classList.remove("keo"); };
$("long").ondrop = lam(async e => { e.preventDefault(); $("da-tha").classList.remove("keo"); await themDA(await layFile(e.dataTransfer)); });
$("da-chay").onclick = lam(async () => { nhanDA(await goi(uDA(DA.ma) + "/chay", {})); await napDA(); });
$("da-dung").onclick = lam(async () => nhanDA(await goi(uDA(DA.ma) + "/dung", {})));
$("da-xem").onclick = lam(() => goi(uDA(DA.ma) + "/mo", { cai: "xem" })); $("da-mo").onclick = lam(() => goi(uDA(DA.ma) + "/mo", {}));
$("da-toi-dich").onclick = () => sang("caidat", "dich");

// ---------- Dán link ----------
let DL = [];
const baoDL = (chu, loi) => { $("dl-tt").textContent = chu; $("dl-tt").className = loi ? "loi" : ""; };
function demDL() { const c = DL.filter(x => x.chon); $("dl-tong").textContent = `Đã chọn ${c.length}/${DL.length} video, ${phut(c.reduce((t, x) => t + (x.dai || 0), 0))}`; $("dl-them").disabled = !c.length || !$("dl-dy").checked; }
function veDL() { $("dl-ds").replaceChildren(...DL.map(x => h("li", {}, h("label", {}, h("input", { type: "checkbox", checked: x.chon, onchange: e => { x.chon = e.target.checked; demDL(); } }), h("span", { textContent: x.ten }), h("small", { textContent: x.dai ? phut(x.dai) : "" }))))); demDL(); }
$("da-link").onclick = () => { DL = []; $("dl-link").value = ""; $("dl-dy").checked = false; baoDL(""); $("dl-sau").hidden = true; $("hop-da-link").showModal(); $("dl-link").focus(); };
$("dl-tim").onclick = async () => {
  $("dl-tim").disabled = true; baoDL("Đang tìm video. Lần đầu máy tải thêm công cụ, chờ khoảng nửa phút...");
  // link kênh ra hàng trăm video thì không chọn sẵn
  try { const r = await goi("/api/link/xem", { link: $("dl-link").value }); DL = r.ds.map(x => ({ ...x, chon: r.ds.length <= 20 })); $("dl-sau").hidden = false; baoDL(r.loi.join(" "), r.loi.length > 0); veDL(); }
  catch (e) { baoDL(e.message, true); } finally { $("dl-tim").disabled = false; }
};
$("dl-link").onkeydown = e => { if (e.key === "Enter" && e.ctrlKey) { e.preventDefault(); $("dl-tim").click(); } };
$("dl-dy").onchange = demDL; for (const [id, v] of [["dl-het", true], ["dl-bo", false]]) $(id).onclick = () => { DL.forEach(x => { x.chon = v; }); veDL(); };
$("dl-them").onclick = async () => {
  $("dl-them").disabled = true;
  try { const c = DL.filter(x => x.chon), p = await canDA(c.length === 1 ? c[0].ten.slice(0, 60) : ""); nhanDA(await goi(uDA(p.ma) + "/them", { link: c.map(({ url, ten, dai }) => ({ url, ten, dai })) })); $("hop-da-link").close(); }
  catch (e) { baoDL(e.message, true); } finally { demDL(); }
};

// ---------- Xem và sửa lời ----------
let suaLoi = null;
async function moLoi(ma, id) {
  const d = await goi(`${uDA(ma)}/clip/${id}/loi`); suaLoi = { ma, id }; $("dw-ten").textContent = `Lời của ${d.ten}`; $("dw-tt").textContent = ""; $("dw-duyet").textContent = daNay()?.chay ? "Lưu và đọc" : "Lưu";
  $("dw-ds").replaceChildren(...d.doan.map((x, i) => h("li", {}, h("small", { textContent: phut(x.start) }), h("div", {}, d.tieng && x.goc !== x.text ? h("small", { textContent: x.goc }) : null, h("textarea", { value: x.text, rows: Math.max(1, Math.ceil(x.text.length / 75)), spellcheck: false, ariaLabel: `Câu ${i + 1}` })))));
  $("hop-loi").showModal(); $("dw-ds").scrollTop = 0;
}
$("dw-duyet").onclick = async () => {
  $("dw-duyet").disabled = true;
  try { nhanDA(await goi(`${uDA(suaLoi.ma)}/clip/${suaLoi.id}/loi`, { text: [...$("dw-ds").querySelectorAll("textarea")].map(x => x.value) })); $("hop-loi").close(); }
  catch (e) { $("dw-tt").textContent = e.message; } finally { $("dw-duyet").disabled = false; }
};
document.addEventListener("tt", () => { if (!$("long").hidden) veDA(); });
document.addEventListener("sang", e => { if (e.detail === "long" && TT) lam(napDA)(); else clearTimeout(DA.hen); });
