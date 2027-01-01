"use strict";
// Mục Cài đặt, việc dở từ lần trước, chạy nhiều bản, tắt phần mềm. Dùng chung $, goi, bao, lam, gioPhut, TT của giao_dien.js.

// Giữ một đường nối với máy chủ: đường này đứt là máy chủ biết cửa sổ đã đóng. Khóa bên dưới để trình duyệt không cho cửa sổ thu nhỏ "ngủ".
new EventSource("/api/cua_so");
navigator.locks?.request("dang-mo-" + Math.random(), () => new Promise(() => {}));

const gb = b => (b / 2 ** 30).toLocaleString("vi", { maximumFractionDigits: 1 });
let CD = null;
async function napCD() {
  CD = await goi("/api/cai_dat");
  if (document.activeElement !== $("cd-nghi")) $("cd-nghi").value = CD.nghi; if (document.activeElement !== $("cd-nhanh")) $("cd-nhanh").value = CD.nhanh ? "1" : "";
  $("cd-vram").textContent = CD.vram ? `Khoảng ${gb(CD.vram)} GB bộ nhớ card (đo thật trên máy này)` : "Khoảng 2 đến 5 GB bộ nhớ card (ước tính, đọc thử một bài thì có số đo thật)";
  veKhac();
}
function veKhac() {
  $("cd-khac").replaceChildren(...CD.khac.map(m => h("p", { className: m.loi ? "do" : "" }, h("b", { textContent: m.ten }), m.loi ? `: ${m.loi}`
    : `: Dùng được, ${m.tieng.map(t => t[1].replace("T", "t")).join(" và ")}. Tốn khoảng ${m.vram ? gb(m.vram) + " GB bộ nhớ card (đo thật)" : "2 đến 5 GB bộ nhớ card (ước tính)"}.`)));
}
$("cd-kho").onclick = lam(() => goi("/api/mo", { cai: "mo_hinh" }));
$("cd-kiem").onclick = lam(async () => { await napCD(); bao(CD.khac.length ? (CD.khac.some(m => m.loi) ? "Có mô hình chưa dùng được, xem dòng chữ đỏ." : "Mô hình dùng được.") : `Chưa có mô hình nào trong ${CD.kho}.`); });
const themMoHinh = lam(async ds => {
  const hop = [".pt", ".json", ".txt"].map(d => ds.find(f => f.name.toLowerCase().endsWith(d))).filter(Boolean), o = $("cd-tha");
  if (!hop[0]?.name.toLowerCase().endsWith(".pt")) throw new Error("Hãy chọn file model.pt bạn vừa tải.");
  if (o.classList.contains("ban")) return;
  o.classList.add("ban"); $("cd-chon").disabled = true;
  try {
    for (const [i, f] of hop.entries()) await gui(`/api/mo_hinh/${encodeURIComponent(f.name)}${i ? "" : "?dau=1"}`, f, t => { $("cd-chep").textContent = `Đang chép ${f.name}: ${Math.round(t * 100)}%`; });
    $("cd-chep").textContent = "Đang kiểm tra..."; const r = await goi("/api/mo_hinh", {}); await napCD();
    bao(r.co ? "Mô hình này có sẵn rồi, dùng được ngay." : "Đã thêm mô hình. Sang mục Tạo giọng để tạo giọng tiếng đó.");
  } finally { o.classList.remove("ban"); $("cd-chon").disabled = false; $("cd-chep").textContent = ""; }
});
$("cd-chon").onclick = () => $("f-mh").click();
$("f-mh").onchange = () => { const ds = [...$("f-mh").files]; $("f-mh").value = ""; if (ds.length) themMoHinh(ds); };
$("cd-tha").ondragover = e => { e.preventDefault(); $("cd-tha").classList.add("keo"); }; $("cd-tha").ondragleave = () => $("cd-tha").classList.remove("keo");
$("cd-tha").ondrop = async e => { e.preventDefault(); $("cd-tha").classList.remove("keo"); themMoHinh(await layFile(e.dataTransfer)); };
let trongCu = 0;
async function xemTrong() {
  if (Date.now() - trongCu < 10000) return; trongCu = Date.now(); const b = await goi("/api/bo_nho"); if (!b.ram_tong) { $("cd-trong").textContent = "Không xem được trên máy này"; return; }
  const ram = `RAM ${gb(b.ram_trong)}/${gb(b.ram_tong)} GB`;
  $("cd-trong").textContent = b.card_tong ? `Bộ nhớ riêng của card ${gb(Math.max(0, b.card_tong - b.card_dung))}/${gb(b.card_tong)} GB, ${ram}. Bộ nhớ card hết thì Windows lấy thêm từ RAM.` : ram;
}
$("cd-nghi").onchange = lam(async () => { await goi("/api/cai_dat", { nghi: +$("cd-nghi").value }); bao("Đã lưu."); });
$("cd-nhanh").onchange = lam(async () => { await goi("/api/cai_dat", { nhanh: !!$("cd-nhanh").value }); bao("Đã lưu."); });
$("cd-nha").onclick = lam(async () => { await goi("/api/nha", {}); bao("Đã giải phóng mô hình. Lần đọc tới máy sẽ nạp lại."); setTimeout(lam(async () => { trongCu = 0; await lamMoi(); await xemTrong(); }), 1500); });

function veCD() {
  $("cd-tt").textContent = { chua_nap: "Đang không nạp, không tốn bộ nhớ.", dang_nap: "Đang nạp...", dang_doc: "Đang đọc.", cho: "Đang nạp sẵn" + (TT.con_giu == null ? ", giữ đến khi đóng cửa sổ." : `, ${TT.con_giu > 60 ? Math.ceil(TT.con_giu / 60) + " phút" : TT.con_giu + " giây"} nữa tự gỡ.`) }[TT.mo_hinh];
  $("cd-nha").disabled = TT.mo_hinh !== "cho";
  $("do-dang").hidden = !TT.do_dang || !!TT.train; $("dd-chu").textContent = `Lần trước bạn dừng khi còn ${TT.do_dang} bài chưa đọc xong.`;
  const n = TT.nhanh, d = n.do, con = TT.con_lai >= 60 ? `Còn khoảng ${gioPhut(TT.con_lai)}.` : "";
  document.querySelectorAll(".nhanh").forEach(o => {
    o.hidden = !TT.so_bai || !(n.duoc || con); const b = o.firstElementChild; b.hidden = !n.duoc && !n.bat; b.textContent = n.bat ? "Trở về một bản" : "Thử chạy nhanh hơn";
    o.lastElementChild.textContent = con + (!n.bat || !d ? "" : !d.xong ? ` Đang thử ${d.n} bản, đo khoảng một phút mỗi mức.` : d.n > 1 ? ` Đang chạy ${d.n} bản, nhanh nhất trên máy này.` : ` Máy này chạy một bản là tốt nhất${d.ly_do ? " (" + d.ly_do + ")" : ""}.`);
  });
}
document.querySelectorAll(".nhanh button").forEach(b => b.onclick = lam(async () => {
  const bat = !TT.nhanh.bat; if (!bat && CD?.nhanh) await goi("/api/cai_dat", { nhanh: false }); await goi("/api/nhanh", { bat }); await lamMoi();
}));
$("dd-tiep").onclick = lam(async () => { await goi("/api/lam_tiep", {}); await lamMoi(); napLichSu(); bao("Đang đọc tiếp từ chỗ dở."); });
$("dd-bo").onclick = lam(async () => { await goi("/api/lam_tiep", { bo: true }); await lamMoi(); bao("Đã để lại. Khi nào cần thì bấm Đọc tiếp ở bài đó, phần đã đọc vẫn còn."); });

$("tat").onclick = lam(async () => {
  let cach = "";
  if (TT.train) throw new Error("Đang tạo giọng, hãy tạm dừng trước khi tắt.");
  if (TT.so_bai || TT.du_an) {
    const o = $("hop-tat"); $("ht-chu").textContent = TT.du_an ? "Máy đang lồng tiếng dở. Bạn muốn làm gì?" : `Máy đang đọc dở, còn ${TT.so_bai} bài${TT.con_lai >= 60 ? `, khoảng ${gioPhut(TT.con_lai)} nữa` : ""}. Bạn muốn làm gì?`; o.returnValue = ""; o.showModal();
    cach = await new Promise(ok => o.addEventListener("close", () => ok(o.returnValue), { once: true })); if (!cach) return;
  }
  await goi("/api/tat", { cach }); window.close();
  setTimeout(() => bao(cach === "xong" ? "Bạn đóng cửa sổ này được rồi. Máy đọc cho xong rồi tự tắt." : "Đã tắt. Bạn đóng cửa sổ này được rồi.", true), 400);
});
document.addEventListener("tt", lam(async () => { veCD(); if (!$("caidat").hidden) { await napCD(); await xemTrong(); } }));
document.addEventListener("sang", e => { if (e.detail === "caidat" && TT) lam(async () => { await napCD(); await xemTrong(); })(); });
lam(napCD)();
