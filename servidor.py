#!/usr/bin/env python3
"""Backend do app web: recebe o rótulo, chama imposicao.gerar, serve preview (PNG) e o PDF final.

Uso: .venv/bin/python servidor.py  ->  http://127.0.0.1:8000
"""
import re, shutil, tempfile, time, uuid
from pathlib import Path

import pymupdf
import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

import imposicao, orcamento

AQUI = Path(__file__).parent
GABARITO_PADRAO = AQUI / "gabarito.svg"
JOBS = Path(tempfile.gettempdir()) / "imposicao-jobs"
JOBS.mkdir(exist_ok=True)
LIMITE = 80 * 1024 * 1024  # bytes por upload
VALIDADE = 2 * 3600  # s até apagar um trabalho

app = FastAPI(title="Imposição de rótulos")


def limpar():
    for d in JOBS.iterdir():
        if d.is_dir() and time.time() - d.stat().st_mtime > VALIDADE:
            shutil.rmtree(d, ignore_errors=True)


def salvar(up: UploadFile, destino: Path):
    dados = up.file.read(LIMITE + 1)
    if len(dados) > LIMITE:
        raise HTTPException(413, "Arquivo maior que 80 MB.")
    destino.write_bytes(dados)


def job(id_: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", id_) or not (JOBS / id_ / "saida.pdf").exists():
        raise HTTPException(404, "Diagramação não encontrada. Gere de novo.")
    return JOBS / id_


@app.post("/api/gerar")
def gerar(
    rotulo: UploadFile = File(...),
    gabarito: UploadFile | None = File(None),
    offset: float = Form(1.5),
    gutter: float = Form(1.0),
    gutter_y: float | None = Form(None),
    dpi: int = Form(600),
    rot: str = Form("auto"),
    caixa: bool = Form(False),
    largura: float | None = Form(None),
    altura: float | None = Form(None),
):
    limpar()
    ext = Path(rotulo.filename or "").suffix.lower()
    if ext not in (".pdf", ".eps"):
        raise HTTPException(400, "Envie o rótulo em PDF ou EPS.")
    if rot not in ("auto", "0", "90", "-90"):
        raise HTTPException(400, "Rotação inválida.")
    if not (-20 <= offset <= 20):
        raise HTTPException(400, "A distância do corte deve ficar entre -20 e 20 mm.")
    if not (0 <= gutter <= 20 and (gutter_y is None or 0 <= gutter_y <= 20)):
        raise HTTPException(400, "Os espaços entre rótulos devem ficar entre 0 e 20 mm.")
    if any(v is not None and not 1 <= v <= 320 for v in (largura, altura)):
        raise HTTPException(400, "Largura e altura devem ficar entre 1 e 320 mm.")
    if dpi not in (150, 300, 600, 1200):
        raise HTTPException(400, "Resolução inválida.")

    id_ = uuid.uuid4().hex
    d = JOBS / id_
    d.mkdir()
    entrada = d / f"rotulo{ext}"
    salvar(rotulo, entrada)
    gab = GABARITO_PADRAO
    if gabarito is not None and gabarito.filename:
        gab = d / "gabarito.svg"
        salvar(gabarito, gab)
    try:
        r = imposicao.gerar(str(entrada), str(gab), str(d / "saida"), gutter, gutter_y, offset, rot, caixa, dpi, largura, altura)
    except ValueError as e:
        shutil.rmtree(d, ignore_errors=True)
        raise HTTPException(422, str(e))
    except Exception as e:  # PDF corrompido, Ghostscript ausente etc.
        shutil.rmtree(d, ignore_errors=True)
        raise HTTPException(422, f"Não consegui ler o rótulo: {e}")
    (d / "nome.txt").write_text(Path(rotulo.filename).stem)
    return {"id": id_, "relatorio": r}


@app.post("/api/medida")
def medida(rotulo: UploadFile = File(...)):
    """Tamanho original da prancheta do rótulo (mm), para o app mostrar antes de gerar."""
    ext = Path(rotulo.filename or "").suffix.lower()
    if ext not in (".pdf", ".eps"):
        raise HTTPException(400, "Envie o rótulo em PDF ou EPS.")
    with tempfile.TemporaryDirectory(dir=JOBS) as t:
        arq = Path(t) / f"rotulo{ext}"
        salvar(rotulo, arq)
        try:
            larg, alt = imposicao.medida_rotulo(str(arq), str(Path(t) / "tmp.pdf"))
        except Exception as e:
            raise HTTPException(422, f"Não consegui ler o rótulo: {e}")
    return {"largura_mm": larg, "altura_mm": alt}


@app.get("/api/jobs/{id_}/preview.png")
def preview(id_: str, dpi: int = 100):
    d = job(id_)
    dpi = max(40, min(400, dpi))
    png = d / f"preview_{dpi}.png"
    if not png.exists():
        pymupdf.open(d / "saida.pdf")[0].get_pixmap(dpi=dpi).save(png)
    return FileResponse(png, media_type="image/png")


@app.get("/api/jobs/{id_}/pdf")
def pdf(id_: str):
    d = job(id_)
    nome = re.sub(r"[^\w.-]+", "_", (d / "nome.txt").read_text() or "rotulo")
    return FileResponse(d / "saida.pdf", media_type="application/pdf", filename=f"diagramacao_{nome}.pdf")


@app.get("/api/config")
def ler_config():
    return orcamento.carregar()


@app.put("/api/config")
def gravar_config(cfg: dict):
    try:
        return orcamento.salvar(cfg)
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.post("/api/config/padrao")
def config_padrao():
    return orcamento.salvar(orcamento.PADRAO)


@app.post("/api/orcamento")
def orcar(dados: dict):
    try:
        return orcamento.calcular(int(dados["papel"]), float(dados["largura"]), float(dados["altura"]),
                                  int(dados["quantidade"]), float(dados.get("espaco") or 0),
                                  int(dados.get("por_folha") or 0) or None)
    except (KeyError, TypeError):
        raise HTTPException(422, "Preencha papel, largura, altura e quantidade.")
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.get("/api/jobs/{id_}/ai")
def ai(id_: str):
    """Mesmo PDF com extensão .ai: o Illustrator abre PDF, mas não é um .ai nativo."""
    d = job(id_)
    nome = re.sub(r"[^\w.-]+", "_", (d / "nome.txt").read_text() or "rotulo")
    return FileResponse(d / "saida.pdf", media_type="application/illustrator", filename=f"diagramacao_{nome}.ai")


@app.get("/api/gabarito.svg")
def gabarito_padrao():
    return Response(GABARITO_PADRAO.read_bytes(), media_type="image/svg+xml")


app.mount("/", StaticFiles(directory=AQUI / "web", html=True), name="web")

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
