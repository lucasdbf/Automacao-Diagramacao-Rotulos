"""Orçamento de rótulos: porta da lógica do PedidoService.java (PrintGest), com preços editáveis.

Tudo em mm. A tabela fica em config/precos.json; sem o arquivo, valem os valores do Java.
"""
import json, math
from pathlib import Path

ARQ = Path(__file__).parent / "config" / "precos.json"

PADRAO = {
    "folha_mm": [330.0, 483.0],
    "taxa": 10.0,
    # limite superior (em folhas) das 7 primeiras faixas; a 8ª é "acima do último limite"
    "faixas": [20, 50, 100, 200, 300, 400, 500],
    "papeis": [
        {"nome": "Couchê Brilho ADC5420", "precos": [6.4, 6.1, 5.7, 5.0, 4.3, 3.8, 3.5, 3.2]},
        {"nome": "Couchê Brilho ADC6000", "precos": [6.8, 6.5, 6.1, 5.3, 4.6, 4.0, 3.7, 3.4]},
        {"nome": "BOPP Branco", "precos": [9.5, 9.1, 8.5, 7.0, 6.0, 5.4, 4.8, 4.3]},
        {"nome": "BOPP Transparente", "precos": [10.8, 10.3, 9.7, 7.9, 6.9, 6.1, 5.4, 4.9]},
        {"nome": "BOPP Metalizado", "precos": [11.2, 10.7, 10.0, 8.2, 7.1, 6.3, 5.6, 5.1]},
        {"nome": "Vinil Fasson Branco", "precos": [15.6, 14.9, 13.9, 11.4, 9.9, 8.8, 7.8, 7.1]},
        {"nome": "Vinil Fasson Transparente", "precos": [15.6, 14.9, 13.9, 11.4, 9.9, 8.8, 7.8, 7.1]},
    ],
}


def validar(c):
    """Devolve a configuração limpa ou levanta ValueError com a mensagem para o usuário."""
    try:
        folha = [float(v) for v in c["folha_mm"]]
        taxa = float(c["taxa"])
        faixas = [int(v) for v in c["faixas"]]
        papeis = [{"nome": p["nome"], "precos": [float(v) for v in p["precos"]]} for p in c["papeis"]]
    except (KeyError, TypeError, ValueError):
        raise ValueError("Configuração incompleta ou com valores que não são números.")
    if len(folha) != 2 or min(folha) <= 0:
        raise ValueError("O tamanho da folha deve ser maior que zero.")
    if taxa < 0:
        raise ValueError("A taxa fixa não pode ser negativa.")
    if len(faixas) != 7 or faixas[0] < 1 or any(a >= b for a, b in zip(faixas, faixas[1:])):
        raise ValueError("Os limites das faixas devem ser 7 números inteiros, cada um maior que o anterior.")
    if len(papeis) != len(PADRAO["papeis"]) or any(len(p["precos"]) != 8 or min(p["precos"]) < 0 for p in papeis):
        raise ValueError("Cada papel precisa de 8 preços, sem valores negativos.")
    return {"folha_mm": folha, "taxa": taxa, "faixas": faixas, "papeis": papeis}


def carregar():
    try:
        return validar(json.loads(ARQ.read_text()))
    except (OSError, ValueError):  # sem arquivo ou arquivo quebrado: volta aos valores do Java
        return json.loads(json.dumps(PADRAO))


def salvar(c):
    c = validar(c)
    ARQ.parent.mkdir(exist_ok=True)
    ARQ.write_text(json.dumps(c, ensure_ascii=False, indent=2))
    return c


def por_folha(folha, w, h, espaco):
    """Melhor entre rótulo em pé e deitado. O espaço só fica entre rótulos, não nas bordas."""
    def n(f, r):
        return math.floor((f + espaco) / (r + espaco))
    a = n(folha[0], w) * n(folha[1], h)
    b = n(folha[0], h) * n(folha[1], w)
    return (a, "mesma") if a >= b else (b, "girada")


def calcular(papel, largura, altura, quantidade, espaco=0.0, fixo_por_folha=None):
    """fixo_por_folha: usa os rótulos por folha da diagramação em vez da conta de retângulos."""
    c = carregar()
    if not (0 <= papel < len(c["papeis"])):
        raise ValueError("Tipo de papel inválido.")
    if largura <= 0 or altura <= 0:
        raise ValueError("Largura e altura do rótulo devem ser maiores que zero.")
    if quantidade < 1:
        raise ValueError("A quantidade de rótulos deve ser pelo menos 1.")
    if espaco < 0:
        raise ValueError("O espaço entre rótulos não pode ser negativo.")
    n, ori = (fixo_por_folha, "diagramação") if fixo_por_folha else por_folha(c["folha_mm"], largura, altura, espaco)
    if n < 1:
        raise ValueError(f"O rótulo não cabe na folha de {c['folha_mm'][0]:g} × {c['folha_mm'][1]:g} mm.")
    folhas = math.ceil(quantidade / n)
    faixa = next((i for i, lim in enumerate(c["faixas"]) if folhas <= lim), 7)
    p = c["papeis"][papel]["precos"][faixa]
    sub = p * folhas
    total = sub + c["taxa"]
    return {
        "papel": c["papeis"][papel]["nome"], "largura_mm": largura, "altura_mm": altura, "espaco_mm": espaco,
        "quantidade": quantidade, "folha_mm": c["folha_mm"], "por_folha": n, "orientacao": ori,
        "folhas": folhas, "faixa": faixa, "faixa_ate": c["faixas"][faixa] if faixa < 7 else None,
        "faixa_de": (c["faixas"][faixa - 1] + 1) if faixa else 1,
        "preco_folha": p, "subtotal": round(sub, 2), "taxa": c["taxa"], "total": round(total, 2),
        "por_rotulo": round(total / quantidade, 4),
    }


if __name__ == "__main__":  # confere com o Java: 100 rótulos 5×5 cm em Couchê ADC5420
    r = calcular(0, 50, 50, 100)
    assert r["por_folha"] == 6 * 9 and r["folhas"] == 2 and r["total"] == 6.4 * 2 + 10, r
    assert calcular(0, 50, 50, 54 * 21)["folhas"] == 21 and calcular(0, 50, 50, 54 * 21)["preco_folha"] == 6.1
    print("ok", r)
