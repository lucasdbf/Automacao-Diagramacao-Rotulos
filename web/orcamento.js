"use strict";
/* Abas, orçamento e configurações. Carregado depois do app.js: usa `orig`, `L`, `A`, `$` e `PT` dele. */
const BRL = v => v.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
const BRL4 = v => v.toLocaleString("pt-BR", { style: "currency", currency: "BRL", minimumFractionDigits: 2, maximumFractionDigits: 4 });
const MM = v => PT(v, v % 1 ? 1 : 0);
const num = el => (el.value === "" ? NaN : +el.value);
const falar = (id, t, erro = false) => { const s = $(id); s.textContent = t; s.classList.toggle("erro", erro); };
async function api(url, metodo = "GET", corpo) {
  const r = await fetch(url, { method: metodo, headers: corpo ? { "Content-Type": "application/json" } : {}, body: corpo && JSON.stringify(corpo) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof j.detail === "string" ? j.detail : "Confira os valores informados e tente de novo.");
  return j;
}

/* ---------- abas ---------- */
const VIEWS = { diag: "#v-diag", orc: "#v-orc", cfg: "#v-cfg" };
function aba(id) {
  for (const [k, sel] of Object.entries(VIEWS)) $(sel).hidden = k !== id;
  document.querySelectorAll(".abas button").forEach(b => (b.dataset.aba === id ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current")));
  if (id === "orc") importar(false);
  if (id === "diag") window.dispatchEvent(new Event("resize"));
  location.hash = id === "diag" ? "" : id;
}
document.querySelectorAll(".abas button").forEach(b => b.addEventListener("click", () => aba(b.dataset.aba)));

/* ---------- configuração (vem do servidor) ---------- */
let cfg = null;
async function carregarCfg() {
  cfg = await api("/api/config");
  desenharTabela(); preencherPapeis();
  [$("#c-fw").value, $("#c-fh").value] = cfg.folha_mm; $("#c-taxa").value = cfg.taxa;
}
function desenharTabela() {
  const lim = cfg.faixas;
  $("#c-cab").innerHTML = `<tr><th>Papel</th>${lim.map((v, i) =>
    `<th><input data-lim="${i}" type="number" min="1" step="1" value="${v}" aria-label="Limite da faixa ${i + 1}"></th>`).join("")}<th>Acima</th></tr>`;
  $("#c-corpo").innerHTML = cfg.papeis.map((p, i) => `<tr><th scope="row">${p.nome}</th>${p.precos.map((v, j) =>
    `<td><input data-p="${i}" data-f="${j}" type="number" min="0" step="0.01" value="${v}" aria-label="${p.nome}, faixa ${j + 1}"></td>`).join("")}</tr>`).join("");
}
function lerForm() {
  const c = JSON.parse(JSON.stringify(cfg));
  c.faixas = [...document.querySelectorAll("[data-lim]")].map(e => num(e));
  document.querySelectorAll("[data-p]").forEach(e => { c.papeis[+e.dataset.p].precos[+e.dataset.f] = num(e); });
  c.folha_mm = [num($("#c-fw")), num($("#c-fh"))]; c.taxa = num($("#c-taxa"));
  return c;
}
$("#f-cfg").addEventListener("submit", async e => {
  e.preventDefault();
  try {
    const c = lerForm();
    if ([...c.faixas, c.taxa, ...c.folha_mm, ...c.papeis.flatMap(p => p.precos)].some(Number.isNaN)) throw new Error("Preencha todos os campos com números.");
    cfg = await api("/api/config", "PUT", c);
    preencherPapeis(); falar("#c-status", "Configurações salvas."); calcularOrc();
  } catch (err) { falar("#c-status", err.message, true); }
});
$("#c-padrao").addEventListener("click", async () => {
  if (!confirm("Voltar todos os preços, faixas, folha e taxa aos valores originais?")) return;
  try { await api("/api/config/padrao", "POST"); await carregarCfg(); falar("#c-status", "Valores originais restaurados."); calcularOrc(); }
  catch (err) { falar("#c-status", err.message, true); }
});
$("#f-cfg").addEventListener("input", () => falar("#c-status", ""));

/* ---------- orçamento ---------- */
function preencherPapeis() {
  const sel = $("#o-papel"), atual = sel.value;
  sel.innerHTML = cfg.papeis.map((p, i) => `<option value="${i}">${p.nome}</option>`).join("");
  if (atual) sel.value = atual;
}
const gerado = () => !!job && document.body.dataset.estado === "gerado";
function tamDiag() {
  if (gerado()) return job.relatorio.rotulo_mm;
  return L.value && A.value ? [+L.value, +A.value] : orig;
}
function atualizarUsar() {
  const tam = tamDiag();
  $("#o-usar").disabled = !tam;
  $("#o-usar-dica").hidden = !!tam;
  $("#o-pf-bloco").hidden = !gerado();
  if (gerado()) $("#o-pf-txt").textContent = `Usar os ${job.relatorio.unidades} rótulos por folha da diagramação gerada`;
}
/* Traz medidas e espaço da diagramação. Campos que você já mexeu no orçamento só mudam com o botão. */
function importar(forcar) {
  const tam = tamDiag();
  if (tam) for (const [id, v] of [["#o-larg", tam[0]], ["#o-alt", tam[1]]]) if (forcar || !$(id).dataset.tocou) { $(id).value = +v.toFixed(2); delete $(id).dataset.tocou; }
  const g = form.gutter.value;
  if (g !== "" && (forcar || !$("#o-esp").dataset.tocou)) { $("#o-esp").value = g; delete $("#o-esp").dataset.tocou; }
  atualizarUsar(); calcularOrc();
}
for (const id of ["#o-larg", "#o-alt", "#o-esp"]) $(id).addEventListener("input", () => { $(id).dataset.tocou = 1; });
$("#o-usar").addEventListener("click", () => importar(true));
$("#o-pf").addEventListener("change", calcularOrc);

let seq = 0;
async function calcularOrc() {
  const d = { papel: +$("#o-papel").value, largura: num($("#o-larg")), altura: num($("#o-alt")), quantidade: num($("#o-qtd")), espaco: num($("#o-esp")) || 0 };
  if (gerado() && $("#o-pf").checked) d.por_folha = job.relatorio.unidades;
  if (!(d.largura > 0 && d.altura > 0 && d.quantidade >= 1)) { $("#o-res").hidden = true; $("#o-vazio").hidden = false; falar("#o-status", ""); return; }
  const eu = ++seq;
  try {
    const r = await api("/api/orcamento", "POST", d);
    if (eu !== seq) return;
    falar("#o-status", ""); mostrar(r);
  } catch (err) {
    if (eu !== seq) return;
    $("#o-res").hidden = true; $("#o-vazio").hidden = false; falar("#o-status", err.message, true);
  }
}
function mostrar(r) {
  const ate = r.faixa_ate ? `faixa de ${r.faixa_de} a ${r.faixa_ate} folhas` : `faixa acima de ${r.faixa_de - 1} folhas`;
  $("#o-vazio").hidden = true; $("#o-res").hidden = false;
  $("#o-data").textContent = new Date().toLocaleDateString("pt-BR");
  $("#o-total").textContent = BRL(r.total);
  $("#o-unit").textContent = `${BRL4(r.por_rotulo)} por rótulo`;
  $("#o-r-papel").textContent = r.papel;
  $("#o-r-rot").textContent = `${MM(r.largura_mm)} × ${MM(r.altura_mm)} mm` + (r.espaco_mm ? ` · espaço ${MM(r.espaco_mm)} mm` : "");
  $("#o-r-qtd").textContent = r.quantidade.toLocaleString("pt-BR");
  $("#o-r-folha").textContent = `${MM(r.folha_mm[0])} × ${MM(r.folha_mm[1])} mm`;
  $("#o-r-pf").textContent = r.por_folha + (r.orientacao === "girada" ? " (rótulo girado)" : r.orientacao === "diagramação" ? " (da diagramação)" : "");
  $("#o-r-folhas").textContent = r.folhas.toLocaleString("pt-BR");
  $("#o-r-pp").textContent = `${BRL(r.preco_folha)} · ${ate}`;
  $("#o-r-sub").textContent = BRL(r.subtotal);
  $("#o-r-taxa").textContent = BRL(r.taxa);
}
$("#f-orc").addEventListener("input", calcularOrc);
$("#f-orc").addEventListener("submit", e => e.preventDefault());
$("#o-imprimir").addEventListener("click", () => window.print());

carregarCfg().then(() => { const h = location.hash.slice(1); if (VIEWS[h]) aba(h); })
  .catch(() => falar("#o-status", "Não consegui carregar os preços. Confirme que o servidor.py está rodando.", true));
