"use strict";
// Cài đặt: Dịch phụ đề, Kết nối AI, API. Dùng chung $, h, goi, bao, lam, hoi, TT của giao_dien.js.

const chepChu = (b, chu) => lam(async () => { const cu = b.textContent; await navigator.clipboard.writeText(chu()); b.textContent = "Đã chép"; setTimeout(() => { b.textContent = cu; }, 2000); })();
document.querySelectorAll("[data-chep]").forEach(b => b.onclick = () => chepChu(b, () => $(b.dataset.chep).textContent));
$("chep").onclick = () => chepChu($("chep"), () => $("ma-mcp").textContent);
document.querySelectorAll("[data-app]").forEach(b => b.onclick = lam(async () => {
  b.disabled = true; $("kn").textContent = "Đang kết nối...";
  try { $("kn").textContent = (await goi("/api/ket_noi", { app: b.dataset.app })).chu; } catch (e) { $("kn").textContent = ""; throw e; } finally { b.disabled = false; }
}));

// ---------- Máy dịch ----------
let MD = null, mayChon = "";
const CAC_MAY = [["", "Không dịch", "Phụ đề nước ngoài thì báo cho bạn biết, không đọc sai tiếng."], ["claude", "Claude Code", "Dùng tài khoản Claude đã đăng nhập trên máy này."], ["codex", "Codex", "Dùng tài khoản ChatGPT đã đăng nhập trên máy này."],
  ["gemini", "Gemini CLI", "Dùng tài khoản Google đã đăng nhập trên máy này."], ["api", "DeepSeek, OpenAI, Gemini hoặc nơi khác, bằng khóa API", "Nhanh nhất với phụ đề dài. Trả tiền theo lượng chữ cho nơi bạn chọn."]];
async function napMD() {
  MD = await goi("/api/may_dich"); mayChon = MD.may;
  $("md-may").replaceChildren(...CAC_MAY.map(([v, ten, ghi]) => {
    const thieu = v in MD.co && !MD.co[v], o = h("input", { type: "radio", name: "md", value: v, checked: v === MD.may, disabled: thieu, onchange: () => { mayChon = v; $("md-tt").textContent = ""; veMD(); } });
    return h("label", {}, o, h("span", {}, ten + " ", h("small", { textContent: thieu ? "Chưa thấy trên máy này." : ghi })));
  }));
  $("md-noi").replaceChildren(...Object.entries(MD.cac_noi).map(([value, [textContent]]) => h("option", { value, textContent })));
  $("md-noi").value = MD.noi; $("md-url").value = MD.url; $("md-model").value = MD.model; $("md-khoa").value = ""; veMD();
}
function veMD() {
  const api = mayChon === "api", cli = mayChon && !api; $("md-api").hidden = !api; $("md-cli").hidden = !cli; if (cli) $("md-model-cli").value = MD["model_" + mayChon] || "";
  $("o-md-url").hidden = $("md-noi").value !== "khac"; $("md-xem").hidden = !api; $("md-xoa").hidden = !api || !MD.co_khoa; $("md-khoa").placeholder = MD.co_khoa ? "đã lưu, để trống là giữ nguyên" : "dán khóa vào đây";
  $("md-luu").textContent = mayChon ? "Lưu và dịch thử" : "Lưu";
}
$("md-noi").onchange = () => { const [, url, model] = MD.cac_noi[$("md-noi").value]; $("md-url").value = url; $("md-model").value = model; $("md-ds").replaceChildren(); veMD(); };
async function luuMD() {
  const d = { may: mayChon };
  if (mayChon === "api") Object.assign(d, { noi: $("md-noi").value, url: $("md-url").value, model: $("md-model").value, khoa: $("md-khoa").value.trim() }); else if (mayChon) d["model_" + mayChon] = $("md-model-cli").value;
  MD = await goi("/api/may_dich", d); $("md-khoa").value = ""; veMD();
}
const ban = (nut, chu, f) => lam(async () => {
  nut.disabled = true; $("md-tt").className = ""; $("md-tt").textContent = chu;
  try { await f(); } catch (e) { $("md-tt").className = "loi"; $("md-tt").textContent = e.message; } finally { nut.disabled = false; }
});
$("md-luu").onclick = ban($("md-luu"), "Đang thử, chờ vài giây...", async () => {
  await luuMD(); if (!mayChon) { $("md-tt").textContent = "Đã lưu."; await lamMoi(); return; }
  const r = await goi("/api/may_dich/thu", {}); $("md-tt").textContent = `Dùng được, ${r.giay.toLocaleString("vi")} giây: “${r.chu}”`; await lamMoi();
});
$("md-xem").onclick = ban($("md-xem"), "Đang hỏi...", async () => {
  await luuMD(); const ds = await goi("/api/may_dich/model"); $("md-ds").replaceChildren(...ds.map(value => h("option", { value }))); $("md-tt").textContent = ds.length ? `Có ${ds.length} model. Bấm vào ô Model để chọn.` : "Nơi này không cho xem danh sách, hãy gõ tên model."; $("md-model").focus();
});
$("md-xoa").onclick = ban($("md-xoa"), "", async () => { MD = await goi("/api/may_dich", { xoa_khoa: true }); veMD(); $("md-tt").textContent = "Đã xóa khóa."; await lamMoi(); });

// ---------- API ----------
let API = null;
async function napAPI() { API = await goi("/api/api"); veAPI(); }
function veAPI() {
  const url = location.origin + "/v1", khoa = API.khoa || "khong-can", giong = TT?.mac_dinh || "Tên giọng";
  $("api-url").textContent = url; $("api-khoa").textContent = API.khoa || "chưa đặt, ghi gì cũng được"; $("api-chep").hidden = !API.khoa; $("api-tao").textContent = API.khoa ? "Bỏ khóa" : "Tạo khóa";
  $("api-giong").textContent = TT?.giong.filter(g => g.san_sang).map(g => g.ten).join(", ") || "Chưa có giọng nào sẵn sàng"; if (document.activeElement !== $("api-luon")) $("api-luon").value = API.luon ? "1" : "";
  $("api-py").textContent = `from openai import OpenAI\n\nclient = OpenAI(base_url="${url}", api_key="${khoa}")\nclient.audio.speech.create(model="tts-1", voice="${giong}", input="Xin chào").write_to_file("xin-chao.mp3")`;
  $("api-curl").textContent = `curl ${url}/audio/speech -H "Authorization: Bearer ${khoa}" -H "Content-Type: application/json" -d "{\\"model\\":\\"tts-1\\",\\"voice\\":\\"${giong}\\",\\"input\\":\\"Xin chao\\"}" -o xin-chao.mp3`;
}
$("api-tao").onclick = lam(async () => {
  if (API.khoa && !await hoi("Bỏ khóa? Phần mềm trên máy này gọi không cần khóa nữa. Trang web và Docker sẽ không gọi được.", false, "Bỏ khóa")) return;
  API = await goi("/api/api", { co_khoa: !API.khoa }); veAPI(); bao(API.khoa ? "Đã tạo khóa. Từ giờ phần mềm nào gọi API cũng phải có khóa này." : "Đã bỏ khóa.");
});
$("api-luon").onchange = lam(async () => { try { API = await goi("/api/api", { luon: !!$("api-luon").value }); bao("Đã lưu."); } finally { veAPI(); } });
document.addEventListener("sang", e => { if (e.detail === "caidat") lam(async () => { await napMD(); await napAPI(); })(); });
