"use strict";
// Hộp "lấy tiếng từ link": dán link, chọn video, tải về để tạo giọng. Dùng chung $, h, goi, lam, lamMoi, gioPhut, RO, chonTrain, napTieng của giao_dien.js.
let HL = null;          // { g: giọng đang thêm (null là giọng mới), ds: video tìm được }

async function moLink(g) {
  HL = { g, ds: [] }; $("hl-ten").textContent = g ? `Lấy tiếng cho giọng ${g.ten}` : "Tạo giọng từ link"; $("hl-link").value = ""; $("hl-tt").textContent = ""; $("hl-tt").className = ""; $("hl-sau").hidden = true; $("hl-giong").value = "";
  $("hl-dy").checked = false; $("o-hl-giong").hidden = !!g; $("o-hl-tieng").hidden = !!g || !await napTieng($("hl-tieng")); veHL(); if (!$("hop-link").open) $("hop-link").showModal(); $("hl-link").focus();
}
$("tao-link").onclick = lam(() => moLink(null));
const canGiay = () => (HL.g ? (chonTrain[HL.g.ten] || HL.g.thong_so).phut : 60) * 60 / RO - (HL.g ? HL.g.video.reduce((t, f) => t + Math.max(0, f.dai || 0), 0) : 0);
const daChon = () => HL.ds.filter(x => x.chon);
function chonDu() { let t = 0; const can = canGiay(); for (const x of HL.ds) { x.chon = t < can && (x.dai == null || x.dai >= 60 || HL.ds.length < 4); if (x.chon) t += x.dai || 600; } }
function veHL() {
  const c = HL ? daChon() : [], t = c.reduce((a, x) => a + (x.dai || 0), 0);
  $("hl-tong").textContent = `Đã chọn ${c.length}/${HL?.ds.length || 0} video, ${gioPhut(t)}. ${t >= canGiay() ? "Đủ rồi" : `Nên có thêm ${gioPhut(Math.max(60, canGiay() - t))}`}`;
  $("hl-tai").disabled = !c.length || !$("hl-dy").checked || !HL.g && !$("hl-giong").value.trim();
}
function veDS() {
  $("hl-ds").replaceChildren(...HL.ds.map(x => h("li", {}, h("label", {}, h("input", { type: "checkbox", checked: x.chon, onchange: e => { x.chon = e.target.checked; veHL(); } }), h("span", { textContent: x.ten }), h("small", { textContent: x.dai ? phut(x.dai) : "" }))))); veHL();
}
$("hl-du").onclick = () => { chonDu(); veDS(); }; for (const [id, v] of [["hl-het", true], ["hl-bo", false]]) $(id).onclick = () => { HL.ds.forEach(x => { x.chon = v; }); veDS(); };
$("hl-dy").onchange = $("hl-giong").oninput = veHL;
const baoHL = (chu, loi) => { $("hl-tt").textContent = chu; $("hl-tt").className = loi ? "loi" : ""; };
$("hl-tim").onclick = async () => {
  const nay = HL; $("hl-tim").disabled = true; baoHL("Đang tìm video. Lần đầu máy tải thêm công cụ, chờ khoảng nửa phút...");
  try {
    const r = await goi("/api/link/xem", { link: $("hl-link").value }); if (HL !== nay) return;
    HL.ds = r.ds; chonDu(); $("hl-sau").hidden = false; baoHL(r.loi.join(" "), r.loi.length > 0);
    if (!HL.g && !$("hl-giong").value) $("hl-giong").value = (r.ds[0].kenh || "").replace(/[^\p{L}\p{M}\p{N} _-]/gu, " ").replace(/\s+/g, " ").trim().slice(0, 40);
    veDS();
  } catch (e) { baoHL(e.message, true); } finally { $("hl-tim").disabled = false; }
};
$("hl-link").onkeydown = e => { if (e.key === "Enter" && e.ctrlKey) { e.preventDefault(); $("hl-tim").click(); } };
$("hl-giong").onkeydown = e => { if (e.key === "Enter") e.preventDefault(); };
$("hl-tai").onclick = async () => {
  $("hl-tai").disabled = true;
  try {
    let ten = HL.g?.ten;
    if (!ten) { ten = $("hl-giong").value.trim(); if (HL.daTao !== ten) { await goi("/api/giong", { ten, tieng: $("o-hl-tieng").hidden ? "" : $("hl-tieng").value }); HL.daTao = ten; } }
    await goi(`/api/giong/${encodeURIComponent(ten)}/link`, { ds: daChon().map(({ id, url, ten, dai }) => ({ id, url, ten, dai })), dong_y: $("hl-dy").checked, tu_train: $("hl-tu").checked });
    $("hop-link").close(); await lamMoi(); bao("Đang tải ở nền, bạn cứ làm việc khác.");
  } catch (e) { baoHL(e.message, true); } finally { veHL(); }
};
