"use strict";
const $ = s => document.querySelector(s);
const form = $("#form"), img = $("#img"), palco = $("#palco"), wrap = $("#wrap");
const CAMPOS = ["offset", "gutter", "gutter_y", "dpi"];
const PT = (v, d = 2) => v.toLocaleString("pt-BR", { minimumFractionDigits: d, maximumFractionDigits: d });
const GABARITO = "/api/gabarito.svg";

let orig = null, arquivo = null, gabarito = null, job = null, zoom = 0, fitMm = 1.5, tempo = null, gabUrl = null;

/* ---------- estado ---------- */
function estado(e) {
  document.body.dataset.estado = e;
  $("#gerar").disabled = !arquivo || e === "gerando";
  const baixar = $("#baixar");
  baixar.setAttribute("aria-disabled", e === "gerado" ? "false" : "true");
  baixar.tabIndex = e === "gerado" ? 0 : -1;
  const ai = $("#baixar-ai"); ai.setAttribute("aria-disabled", e === "gerado" ? "false" : "true"); ai.tabIndex = baixar.tabIndex;
  $("#prova").hidden = !job || e === "vazio" || e === "pronto";
  $("#selo").textContent = { gerado: "Prévia atual", velho: "Medidas alteradas. Gere de novo para aprovar." }[e] || "";
  const [t, s] = e === "vazio" ? ["A folha aparece aqui.", "Solte um rótulo e gere a diagramação."]
    : ["Rótulo carregado.", "Ajuste as medidas e gere a diagramação."];
  const ps = $("#vazio-msg").children; ps[0].textContent = t; ps[1].textContent = s;
}
const msg = (t, erro = false) => { const s = $("#status"); s.textContent = t; s.classList.toggle("erro", erro); };

/* ---------- configurações lembradas ---------- */
const CH = "imposicao.v1";
function salvar() {
  const d = Object.fromEntries(CAMPOS.map(c => [c, form[c].value]));
  d.rot = form.rot.value; d.caixa = form.caixa.value;
  localStorage.setItem(CH, JSON.stringify(d));
}
function restaurar() {
  try {
    const d = JSON.parse(localStorage.getItem(CH) || "{}");
    CAMPOS.forEach(c => { if (d[c] !== undefined) form[c].value = d[c]; });
    for (const k of ["rot", "caixa"]) if (d[k] !== undefined) { const r = form.querySelector(`[name=${k}][value="${d[k]}"]`); if (r) r.checked = true; }
  } catch { /* configuração antiga ou corrompida: usa os padrões */ }
}
form.addEventListener("input", () => { salvar(); if (document.body.dataset.estado === "gerado") estado("velho"); });

/* ---------- arquivo do rótulo ---------- */
function escolher(f) {
  if (!f) return;
  if (!/\.(pdf|eps)$/i.test(f.name)) { msg("Envie o rótulo em PDF ou EPS.", true); return; }
  arquivo = f; msg("");
  const al = $("#alvo"); al.classList.remove("travado"); void al.offsetWidth; al.classList.add("travado");
  $("#alvo-titulo").textContent = f.name;
  $("#alvo-sub").textContent = `${f.size < 1048576 ? Math.max(1, Math.round(f.size / 1024)) + " KB" : PT(f.size / 1048576, 1) + " MB"} · solte outro para trocar`;
  estado(job ? "velho" : "pronto");
  medir(f);
}

/* ---------- tamanho do rótulo ---------- */
const L = $("#largura"), A = $("#altura");
async function medir(f) {
  orig = null; L.value = A.value = ""; L.placeholder = A.placeholder = "original"; $("#tam-reset").hidden = true;
  try {
    const fd = new FormData(); fd.append("rotulo", f);
    const r = await fetch("/api/medida", { method: "POST", body: fd });
    if (!r.ok || f !== arquivo) return;
    const m = await r.json(); orig = [m.largura_mm, m.altura_mm];
    L.placeholder = PT(orig[0]); A.placeholder = PT(orig[1]);
    $("#tam-dica").firstChild.textContent = `Tamanho do arquivo: ${PT(orig[0])} × ${PT(orig[1])} mm. Vazio mantém esse tamanho. `;
  } catch { /* sem medida: os campos continuam aceitando valores */ }
}
const par = (de, para, i) => {
  if (!$("#prop").checked || !orig || de.value === "" || !(+de.value > 0)) return;
  para.value = +(+de.value * orig[1 - i] / orig[i]).toFixed(2);
};
L.addEventListener("input", () => { par(L, A, 0); $("#tam-reset").hidden = false; });
A.addEventListener("input", () => { par(A, L, 1); $("#tam-reset").hidden = false; });
$("#tam-reset").addEventListener("click", () => {
  L.value = A.value = ""; $("#tam-reset").hidden = true;
  if (document.body.dataset.estado === "gerado") estado("velho");
});
$("#rotulo").addEventListener("change", e => escolher(e.target.files[0]));
for (const t of ["dragenter", "dragover"]) document.addEventListener(t, e => { e.preventDefault(); $("#alvo").classList.add("sobre"); });
for (const t of ["dragleave", "drop"]) document.addEventListener(t, e => { e.preventDefault(); if (t === "drop" || !e.relatedTarget) $("#alvo").classList.remove("sobre"); });
document.addEventListener("drop", e => escolher(e.dataTransfer.files[0]));

/* ---------- gabarito ---------- */
function mostrarGabarito(url) { if (!job) img.src = url; }
$("#gabarito").addEventListener("change", e => {
  const f = e.target.files[0]; if (!f) return;
  gabarito = f; $("#gab-nome").textContent = f.name; $("#gab-reset").hidden = false;
  if (gabUrl) URL.revokeObjectURL(gabUrl); gabUrl = URL.createObjectURL(f); mostrarGabarito(gabUrl);
  if (document.body.dataset.estado === "gerado") estado("velho");
});
$("#gab-reset").addEventListener("click", () => {
  gabarito = null; $("#gabarito").value = ""; $("#gab-nome").textContent = "gabarito.svg (padrão)"; $("#gab-reset").hidden = true;
  mostrarGabarito(GABARITO); if (document.body.dataset.estado === "gerado") estado("velho");
});

/* ---------- gerar ---------- */
form.addEventListener("submit", async e => {
  e.preventDefault();
  if (!arquivo) return;
  const fd = new FormData();
  fd.append("rotulo", arquivo);
  if (gabarito) fd.append("gabarito", gabarito);
  for (const c of ["offset", "gutter", "dpi"]) fd.append(c, form[c].value || (c === "gutter" ? "1" : "0"));
  if (form.gutter_y.value !== "") fd.append("gutter_y", form.gutter_y.value);
  for (const c of ["largura", "altura"]) if (form[c].value !== "") fd.append(c, form[c].value);
  fd.append("rot", form.rot.value); fd.append("caixa", form.caixa.value);

  estado("gerando");
  const t0 = Date.now();
  const tique = () => msg(`Lendo o rótulo e calculando o contorno a ${form.dpi.value} dpi… ${Math.round((Date.now() - t0) / 1000)} s`);
  tique(); tempo = setInterval(tique, 1000);
  try {
    const r = await fetch("/api/gerar", { method: "POST", body: fd });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof j.detail === "string" ? j.detail : "Confira os valores informados e tente de novo.");
    job = j; preencher(j.relatorio);
    $("#baixar").href = `/api/jobs/${j.id}/pdf`; $("#baixar-ai").href = `/api/jobs/${j.id}/ai`;
    estado("gerado"); carregarImg(true);
    msg(`Pronto em ${Math.round((Date.now() - t0) / 1000)} s. Confira a folha e aprove.`);
  } catch (err) {
    estado(job ? "velho" : "pronto");
    msg(err instanceof TypeError ? "Não consegui falar com o servidor. Confirme que o servidor.py está rodando." : err.message, true);
  } finally { clearInterval(tempo); }
});

function preencher(r) {
  const mm = (a, d = 2) => `${PT(a[0], d)} × ${PT(a[1], d)} mm`;
  $("#p-n").textContent = r.unidades;
  $("#p-grade").textContent = `${r.colunas} colunas × ${r.linhas} linhas · ${r.rotacao}°`;
  $("#p-rot-mm").textContent = mm(r.rotulo_mm);
  $("#p-cont").textContent = mm(r.contorno_mm);
  $("#p-bloco").textContent = mm(r.bloco_mm, 1);
  $("#p-aprov").textContent = `${PT(r.aproveitamento_caixas, 1)}% · ${PT(r.aproveitamento_real, 1)}%`;
}

$("#descartar").addEventListener("click", () => {
  job = null; $("#baixar").removeAttribute("href"); $("#baixar-ai").removeAttribute("href"); img.src = gabUrl && gabarito ? gabUrl : GABARITO;
  msg(""); estado(arquivo ? "pronto" : "vazio");
});
for (const b of [$("#baixar"), $("#baixar-ai")]) b.addEventListener("click", e => { if (b.getAttribute("aria-disabled") === "true") e.preventDefault(); });

/* ---------- folha: escala, zoom, réguas ---------- */
function ajustar() {
  const cs = getComputedStyle(palco);
  const w = palco.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight) - 30;
  const h = palco.clientHeight - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom) - 22;
  fitMm = Math.max(0.6, Math.min(w / 330, h / 483));
  const mm = fitMm * (zoom || 1);
  wrap.style.setProperty("--mm", mm.toFixed(4));
  wrap.classList.toggle("denso", mm < 2.2);
  carregarImg();
}
let pedido = null;
function carregarImg(forcar) {
  if (!job) return;
  clearTimeout(pedido);
  pedido = setTimeout(() => {
    const mm = fitMm * (zoom || 1), preciso = mm * (devicePixelRatio || 1) * 25.4;
    const dpi = [100, 150, 200, 300, 400].find(d => d >= preciso) || 400;
    const url = `/api/jobs/${job.id}/preview.png?dpi=${dpi}`;
    if (!img.src.endsWith(url)) img.src = url;
  }, forcar ? 0 : 160);
}
function definirZoom(z) {
  z = Math.min(6, Math.max(1, z || 1)); zoom = z === 1 ? 0 : z;
  $("#zoom-r").value = $("#zoom-n").value = Math.round(z * 100);
  document.querySelectorAll(".zoom button").forEach(x => x.setAttribute("aria-pressed", +x.dataset.z === z));
  ajustar();
}
document.querySelectorAll(".zoom button").forEach(b => b.addEventListener("click", () => definirZoom(+b.dataset.z)));
$("#zoom-r").addEventListener("input", e => definirZoom(e.target.value / 100));
$("#zoom-n").addEventListener("change", e => definirZoom(e.target.value / 100));
new ResizeObserver(ajustar).observe(palco);

function reguas() {
  for (const [el, n, cls] of [[$("#r-x"), 330, "x"], [$("#r-y"), 483, "y"]])
    for (let v = 0; v <= n; v += 50) {
      const s = document.createElement("span"); s.textContent = v;
      s.style[cls === "x" ? "left" : "top"] = `calc(var(--mm) * ${v}px)`; el.append(s);
    }
}

/* ---------- início ---------- */
restaurar(); reguas(); ajustar(); estado("vazio");
if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
