#!/usr/bin/env python3
"""Imposição automática de rótulos: rótulo (PDF) + gabarito (SVG) -> folha com contorno de corte.

Uso: .venv/bin/python imposicao.py [rotulo.pdf] [gabarito.svg] [--gutter 1] [--offset 1.5]
Funciona para qualquer formato de rótulo: o contorno vem da máscara renderizada (só o que aparece).
"""
import argparse, os, re, xml.etree.ElementTree as ET
import cv2, numpy as np, pikepdf, pymupdf
from scipy.ndimage import binary_fill_holes, gaussian_filter1d
from shapely import affinity
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

MM = 72 / 25.4  # pt por mm
SUAVIZAR_MM = 0.15  # sigma do filtro gaussiano no contorno


def ler_gabarito(path):
    """Área útil = polígono 'GuideLine' (mm -> pt). Marcas e demais camadas ficam intactas."""
    root = ET.parse(path).getroot()
    vb = [float(v) for v in root.get("viewBox").split()]
    larg_mm = float(re.match(r"[\d.]+", root.get("width")).group())
    k = larg_mm / vb[2] * MM  # unidade do viewBox -> pt
    el = next((e for e in root.iter() if e.get("id") == "GuideLine"), None)
    if el is None:
        raise ValueError("O gabarito não tem o elemento id=GuideLine: defina a área útil nele.")
    pts = [tuple(float(v) * k for v in p.split(",")) for p in el.get("points").split()]
    poly = Polygon(pts)
    # shortcut: o limite é a linha vertical da aresta superior da GuideLine (ao lado das bolinhas) em toda a altura; as abas laterais da cruz ficam de fora
    ymin = min(y for _, y in pts)
    topo = [x for x, y in pts if abs(y - ymin) < 1e-6]
    # buffer 0,1 pt (~0,03 mm): tolerância de ponto flutuante para o que cabe exatamente
    return poly.intersection(box(min(topo), -1e6, max(topo), 1e6)).buffer(0.1, join_style=2), larg_mm


def contorno(page, offset_mm, dpi, sx=1.0, sy=1.0):
    """Silhueta visível da página + offset, em pt, coordenadas da página (y p/ baixo).
    Silhueta vem da máscara; o offset é geométrico (buffer redondo), não dilatação de pixels."""
    pix = page.get_pixmap(dpi=dpi, alpha=True)
    a = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, 4)
    visivel = (a[..., 3] > 8) & ~(a[..., :3] > 245).all(-1)  # não transparente e não branco
    m = np.pad(visivel, 2).astype(np.uint8)
    cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    sig = SUAVIZAR_MM * dpi / 25.4  # tira o serrilhado dos pixels
    suave = lambda c: gaussian_filter1d(c.reshape(-1, 2).astype(float), sig, axis=0, mode="wrap")
    polys = [Polygon(suave(c) - 2 + 0.5).buffer(0) for c in cs if len(c) > 2]
    k = 72 / dpi
    g = affinity.scale(unary_union(polys), k * sx, k * sy, origin=(0, 0)).buffer(offset_mm * MM, quad_segs=32)
    if g.is_empty:
        raise ValueError("O offset negativo é maior que a arte: o contorno desapareceu. Use um valor menor.")
    partes = g.geoms if g.geom_type == "MultiPolygon" else [g]
    return unary_union([Polygon(p.exterior) for p in partes]).simplify(0.01)  # 0,01 pt ~ 0,004 mm


def melhor_grade(util, shape, gx, gy, rots=(0, 90)):
    """Testa 0° e 90°; devolve (n, rot, cols, rows, w, h, x0, y0) do cenário com mais unidades."""
    melhor = None
    cx, cy = util.centroid.x, util.centroid.y
    for rot in rots:
        s = affinity.rotate(shape, rot, origin=(0, 0))
        w, h = s.bounds[2] - s.bounds[0], s.bounds[3] - s.bounds[1]
        for cols in range(1, 60):
            for rows in range(1, 60):
                bw, bh = cols * w + (cols - 1) * gx, rows * h + (rows - 1) * gy
                if bw > util.bounds[2] or bh > util.bounds[3]:
                    break
                x0, y0 = cx - bw / 2, cy - bh / 2
                if cols * rows > (melhor[0] if melhor else 0) and util.contains(box(x0, y0, x0 + bw, y0 + bh)):
                    melhor = (cols * rows, rot, cols, rows, w, h, x0, y0)
    return melhor


def spot_cutcontour(pdf_in, pdf_out, nome_ocg):
    """Troca o traço CMYK da camada de corte por uma cor Separation /CutContour (spot)."""
    with pikepdf.open(pdf_in) as pdf:
        pg = pdf.pages[0]
        ocg = next(o for o in pdf.Root.OCProperties.OCGs if str(o.Name) == nome_ocg)
        prop = next(k for k, v in pg.Resources.Properties.items() if v.objgen == ocg.objgen)
        tint = pikepdf.Dictionary(FunctionType=2, Domain=[0, 1], C0=[0, 0, 0, 0], C1=[0, 1, 0, 0], N=1)
        pg.Resources.ColorSpace = pikepdf.Dictionary(
            CutContour=pikepdf.Array([pikepdf.Name.Separation, pikepdf.Name.CutContour, pikepdf.Name.DeviceCMYK, tint]))
        ops, dentro, n = [], 0, 0
        for o in pikepdf.parse_content_stream(pg):
            op = str(o.operator)
            if op == "BDC":
                dentro += 1 if (o.operands[0] == pikepdf.Name.OC and str(o.operands[1]) == str(pikepdf.Name(prop))) else 0
            elif op == "EMC":
                dentro = max(0, dentro - 1)
            if dentro and op in ("K", "RG", "G"):
                ops += [pikepdf.ContentStreamInstruction([pikepdf.Name.CutContour], pikepdf.Operator("CS")),
                        pikepdf.ContentStreamInstruction([1], pikepdf.Operator("SCN"))]
                n += 1
            else:
                ops.append(o)
        assert n, "nenhum traço da camada de corte foi convertido para spot"
        pg.Contents = pdf.make_stream(pikepdf.unparse_content_stream(ops))
        pdf.save(pdf_out)


def recortar(doc, dpi=600):
    """Tira o fundo branco externo e recorta a prancheta no tamanho da arte.
    Página com imagem (foto/PNG): vira PNG com transparência. Vetor: só reduz a prancheta (continua vetor)."""
    pg = doc[0]
    dpi = min(dpi, int(72 * (4e7 / (pg.rect.width * pg.rect.height)) ** 0.5))  # limita a ~40 Mpx
    imgs = pg.get_images()
    if imgs:  # não adianta renderizar acima da resolução real da imagem (mín. 150 dpi)
        nativo = 72 * max(max(i[2] / pg.rect.width, i[3] / pg.rect.height) for i in imgs)
        dpi = min(dpi, max(150, int(nativo)))
    pix = pg.get_pixmap(dpi=dpi, alpha=False)  # sobre branco: com alpha, máscaras suaves (smask) expõem cor escondida
    a = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, 3)
    arte = ~(a > 245).all(-1)
    if not arte.any():
        return doc  # página em branco: nada a recortar
    fundo_fora = binary_fill_holes(arte)  # branco cercado pela arte fica; só o branco de fora sai
    ys, xs = np.where(fundo_fora)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    k = 72 / dpi
    if not pg.get_images():  # shortcut: vetor com fundo branco desenhado (retângulo) continua com o fundo
        pg.set_cropbox(pymupdf.Rect(x0 * k, y0 * k, x1 * k, y1 * k) & pg.rect)
        return doc
    bgra = np.dstack([a[y0:y1, x0:x1, ::-1], np.where(fundo_fora[y0:y1, x0:x1], 255, 0).astype(np.uint8)])
    ok, png = cv2.imencode(".png", bgra)
    novo = pymupdf.open()
    p = novo.new_page(width=(x1 - x0) * k, height=(y1 - y0) * k)
    p.insert_image(p.rect, stream=png.tobytes())
    doc.close()
    return novo


def abrir_rotulo(rotulo, tmp_pdf, dpi=600):
    """Abre PDF ou EPS (EPS passa pelo Ghostscript, que usa a prancheta do EPS). Devolve o documento já recortado na arte."""
    return recortar(_abrir(rotulo, tmp_pdf), dpi)


def _abrir(rotulo, tmp_pdf):
    if str(rotulo).lower().endswith(".eps"):
        import subprocess
        subprocess.run(["gs", "-q", "-dNOPAUSE", "-dBATCH", "-dEPSCrop", "-sDEVICE=pdfwrite", f"-sOutputFile={tmp_pdf}", rotulo], check=True)
        doc = pymupdf.open(tmp_pdf)
        doc.close = (lambda f=doc.close: (f(), os.path.exists(tmp_pdf) and os.remove(tmp_pdf))[0])  # apaga o temporário ao fechar
        return doc
    return pymupdf.open(rotulo)


def medida_rotulo(rotulo, tmp_pdf):
    """(largura, altura) da prancheta do rótulo, em mm."""
    d = abrir_rotulo(rotulo, tmp_pdf)
    try:
        return d[0].rect.width / MM, d[0].rect.height / MM
    finally:
        d.close()


def gerar(rotulo, gabarito, saida, gutter=1.0, gutter_y=None, offset=1.5, rot="auto", caixa=False, dpi=600, largura=None, altura=None):
    """Gera `saida` (.pdf) com a diagramação e devolve o relatório (dict, medidas em mm). Levanta ValueError se não couber."""
    util, larg_mm = ler_gabarito(gabarito)
    rot_doc = abrir_rotulo(rotulo, saida + ".rotulo.tmp.pdf", dpi)
    lab = rot_doc[0]
    ow, oh = lab.rect.width, lab.rect.height
    if largura and not altura:
        altura = largura * oh / ow
    elif altura and not largura:
        largura = altura * ow / oh
    sx, sy = (largura * MM / ow, altura * MM / oh) if largura else (1.0, 1.0)
    shape = contorno(lab, offset, dpi, sx, sy)
    g, gy = gutter * MM, (gutter if gutter_y is None else gutter_y) * MM
    pw, ph = ow * sx, oh * sy
    grade = box(*unary_union([box(0, 0, pw, ph), shape]).bounds) if caixa else shape  # o corte (offset) sai da prancheta: a caixa tem que conter os dois
    rots = (0, 90) if rot == "auto" else (int(rot),)
    achou = melhor_grade(util, grade, g, gy, rots)
    if not achou:
        raise ValueError("O rótulo não cabe na área útil do gabarito. Reduza o offset ou o espaço entre rótulos.")
    n, rot, cols, rows, w, h, x0, y0 = achou

    gab = pymupdf.open("pdf", pymupdf.open(gabarito).convert_to_pdf())
    doc = pymupdf.open()
    pg = doc.new_page(width=gab[0].rect.width, height=gab[0].rect.height)
    oc_marcas, oc_arte, oc_corte = (doc.add_ocg(nm) for nm in ("Marcas de Registro", "Arte", "CutContour"))
    pg.show_pdf_page(pg.rect, gab, 0, oc=oc_marcas)

    # canto superior-esquerdo da caixa do contorno rotacionado, em relação à página do rótulo
    rs = affinity.rotate(shape, rot, origin=(0, 0))
    minx, miny = affinity.rotate(grade, rot, origin=(0, 0)).bounds[:2]
    # página do rótulo girada ao redor da origem pelo mesmo ângulo (sentido horário na tela, y p/ baixo)
    corners = affinity.rotate(box(0, 0, pw, ph), rot, origin=(0, 0)).bounds
    celulas = []
    for j in range(rows):
        for i in range(cols):
            dx, dy = x0 + i * (w + g) - minx, y0 + j * (h + gy) - miny
            r = pymupdf.Rect(corners[0] + dx, corners[1] + dy, corners[2] + dx, corners[3] + dy)
            pg.show_pdf_page(r, rot_doc, 0, rotate=-rot, oc=oc_arte, keep_proportion=False)
            c = affinity.translate(rs, dx, dy)
            celulas.append(c)
            for p in getattr(c, 'geoms', [c]):
                pg.draw_polyline(list(p.exterior.coords), color=(0, 1, 0, 0), width=0.25, closePath=True, oc=oc_corte)

    # auto-verificação: contornos dentro da área útil e sem sobreposição
    assert all(util.contains(c) for c in celulas), "contorno fora da área útil"
    assert abs(unary_union(celulas).area - sum(c.area for c in celulas)) < 1, "contornos sobrepostos"

    tmp = saida + ".tmp.pdf"
    doc.save(tmp)
    spot_cutcontour(tmp, saida + ".pdf", "CutContour")
    os.remove(tmp)
    rot_doc.close()

    mm = lambda v: v / MM
    folha = pg.rect.width * pg.rect.height
    return dict(
        rotulo_mm=[mm(pw), mm(ph)], original_mm=[mm(ow), mm(oh)], contorno_mm=[mm(w), mm(h)], offset_mm=offset, rotacao=rot,
        util_mm2=mm(mm(util.area)), util_caixa_mm=[mm(util.bounds[2] - util.bounds[0]), mm(util.bounds[3] - util.bounds[1])],
        folha_mm=[mm(pg.rect.width), mm(pg.rect.height)],
        gutter_mm=gutter, gutter_y_mm=gutter if gutter_y is None else gutter_y,
        colunas=cols, linhas=rows, unidades=n,
        bloco_mm=[mm(cols * w + (cols - 1) * g), mm(rows * h + (rows - 1) * gy)], origem_mm=[mm(x0), mm(y0)],
        aproveitamento_caixas=100 * n * w * h / folha, aproveitamento_real=100 * sum(c.area for c in celulas) / folha)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rotulo", nargs="?", default="rotulo.pdf")
    ap.add_argument("gabarito", nargs="?", default="gabarito.svg")
    ap.add_argument("--gutter", type=float, default=1.0, help="mm entre contornos")
    ap.add_argument("--offset", type=float, default=1.5, help="mm do contorno de corte além da arte (negativo = para dentro da arte; use --offset=-2)")
    ap.add_argument("--gutter-y", type=float, help="mm entre linhas (padrão: igual ao --gutter)")
    ap.add_argument("--rot", default="auto", choices=["auto", "0", "90", "-90"], help="-90 = anti-horário")
    ap.add_argument("--largura", type=float, help="largura do rótulo em mm (sem --altura, mantém a proporção)")
    ap.add_argument("--altura", type=float, help="altura do rótulo em mm (sem --largura, mantém a proporção)")
    ap.add_argument("--caixa", action="store_true", help="grade pela prancheta do rótulo (não pela silhueta)")
    ap.add_argument("--dpi", type=int, default=600)
    ap.add_argument("--saida", default="diagramacao_final_330x483")
    a = ap.parse_args()
    try:
        r = gerar(a.rotulo, a.gabarito, a.saida, a.gutter, a.gutter_y, a.offset, a.rot, a.caixa, a.dpi, a.largura, a.altura)
    except ValueError as e:
        raise SystemExit(str(e))
    print(f"Rótulo (prancheta)    : {r['rotulo_mm'][0]:.2f} x {r['rotulo_mm'][1]:.2f} mm")
    print(f"Contorno de corte     : {r['contorno_mm'][0]:.2f} x {r['contorno_mm'][1]:.2f} mm (offset {a.offset} mm, rotação {r['rotacao']}°)")
    print(f"Área útil do gabarito : {r['util_mm2']:.0f} mm² (caixa {r['util_caixa_mm'][0]:.0f} x {r['util_caixa_mm'][1]:.0f} mm)")
    print(f"Gutter                : {a.gutter} mm")
    print(f"Grade                 : {r['colunas']} colunas x {r['linhas']} linhas = {r['unidades']} unidades")
    print(f"Bloco                 : {r['bloco_mm'][0]:.1f} x {r['bloco_mm'][1]:.1f} mm em x={r['origem_mm'][0]:.2f}, y={r['origem_mm'][1]:.2f} mm")
    print(f"Aproveitamento        : {r['aproveitamento_caixas']:.1f}% (caixas) | {r['aproveitamento_real']:.1f}% (área real dos contornos)")


if __name__ == "__main__":
    main()
