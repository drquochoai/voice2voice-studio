"use strict";
// Hộp sửa thông tin một giọng. Dùng chung $, h, goi, lam, hoi, bao, lamMoi, sang, napTieng, MUC_BUOC, chonTrain của giao_dien.js.
let HS = null;          // giọng đang sửa
const uGiong = g => "/api/giong/" + encodeURIComponent(g.ten);
const baoHS = (chu, loi) => { $("hs-tt").textContent = chu; $("hs-tt").className = loi ? "loi" : ""; };
async function moSua(g) {
  HS = g; const chay = TT.train === g.ten, t = g.tien_do || {}, dangTrain = g.da_chot && !g.da_train;
  $("hs-ten").value = g.ten; $("hs-ten").disabled = chay; $("hs-ghi").value = g.ghi_chu; baoHS(chay ? "Giọng đang được tạo nên lúc này chỉ sửa được ghi chú. Muốn sửa phần khác, hãy bấm Tạm dừng trước." : "");
  const coTieng = !chay && !g.da_chot && !g.da_train && await napTieng($("hs-tieng")); $("o-hs-tieng").hidden = !coTieng; if (coTieng) $("hs-tieng").value = g.mo_hinh ? `${g.ma_tieng}|${g.mo_hinh}` : "";
  $("o-hs-buoc").hidden = chay || !dangTrain;
  $("hs-buoc").replaceChildren(...MUC_BUOC.filter(([v]) => v === g.thong_so.buoc || v >= (+t.buoc === 4 ? t.xong : 0)).map(([value, textContent]) => h("option", { value, textContent }))); $("hs-buoc").value = g.thong_so.buoc;
  $("o-hs-lai").hidden = chay || !dangTrain; $("o-hs-moi").hidden = chay || !g.co_file || !(g.da_chot || g.da_train); $("o-hs-xoa").hidden = chay;
  $("hop-sua").showModal(); $(chay ? "hs-ghi" : "hs-ten").focus();
}
const lamHS = f => async () => { const nut = [...$("hop-sua").querySelectorAll("button")]; nut.forEach(b => { b.disabled = true; }); try { await f(HS); } catch (e) { baoHS(e.message, true); } finally { nut.forEach(b => { b.disabled = false; }); } };
// Tên đổi thì những chỗ đang nhớ tên cũ cũng đổi theo
function theoTen(cu, moi) { if (cu === moi) return; if (localStorage.giong === cu) localStorage.giong = moi; for (const d of [chonTrain, moDs]) { if (cu in d) { d[moi] = d[cu]; delete d[cu]; } } if (bai?.giong === cu) bai.giong = moi; }
$("hs-luu").onclick = lamHS(async g => {
  const d = { ghi_chu: $("hs-ghi").value }; if (!$("hs-ten").disabled) d.ten = $("hs-ten").value;
  if (!$("o-hs-buoc").hidden) d.buoc = +$("hs-buoc").value; if (!$("o-hs-tieng").hidden) d.tieng = $("hs-tieng").value;
  const r = await goi(uGiong(g) + "/sua", d), chon = $("chon-giong").value === g.ten; theoTen(g.ten, r.ten); $("hop-sua").close(); await lamMoi();
  if (chon && r.ten !== g.ten) { $("chon-giong").value = r.ten; $("chon-giong").onchange(); } napLichSu(); bao("Đã lưu.");
});
$("hs-ten").onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); $("hs-luu").click(); } };
$("hs-lai").onclick = lamHS(async g => {
  if (!await hoi("Làm lại từ khâu chọn file? Phần train dở bị bỏ và phải train lại từ đầu. Lời máy đã chép vẫn được giữ.", false, "Làm lại")) return;
  await goi(uGiong(g) + "/mo_chot", {}); delete chonTrain[g.ten]; $("hop-sua").close(); await lamMoi(); bao("Xong. Giờ bạn thêm bớt file và chọn lại mức train được.");
});
$("hs-moi").onclick = lamHS(async g => {
  const ten = await hoi("Đặt tên cho bản mới:", (g.ten.slice(0, 34) + " ban 2").trim(), "Tạo bản mới"); if (!ten) return;
  baoHS("Đang chuẩn bị bản mới..."); await goi(uGiong(g) + "/ban_moi", { ten }); $("hop-sua").close(); await lamMoi(); bao(`Đã tạo ${ten}. Thêm bớt file, chọn mức train rồi bấm Bắt đầu tạo giọng.`);
});
$("hs-xoa").onclick = lamHS(async g => {
  if (!await hoi(`Xóa giọng ${g.ten}? Giọng được chuyển vào thư mục DA_XOA của phần mềm, lấy lại được. Các bài đã đọc vẫn còn.`, false, "Xóa giọng")) return;
  await goi(uGiong(g) + "/xoa", { ten: g.ten }); $("hop-sua").close(); if (bai?.giong === g.ten) { ngung(); bai = null; $("ket-qua").hidden = true; } await lamMoi(); napLichSu(); bao("Đã chuyển giọng vào thư mục DA_XOA. Muốn lấy lại thì kéo nó về thư mục CAC_GIONG. Xóa thư mục trong DA_XOA để trống ổ đĩa.");
});
const boFile = (g, f) => lam(async () => {
  if (!await hoi(`Bỏ file ${f.ten}? File được chuyển vào thư mục DA_XOA, file gốc của bạn ở chỗ khác không bị đụng tới.`, false, "Bỏ file")) return;
  await goi(uGiong(g) + "/bo_file", { file: f.ten }); await lamMoi();
});
