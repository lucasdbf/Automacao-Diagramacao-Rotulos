# Imposição e orçamento de rótulos: como rodar em outra máquina

O site tem três abas: **Diagramação** (monta a folha de 330 × 483 mm), **Orçamento** e **Configurações** (preços das folhas).

## 1. Instalar o que a máquina precisa (uma vez só)

**Python 3.10 ou mais novo.** Teste com `python3 --version` (no Windows, `python --version`).

**Ghostscript** (só é usado para rótulos em EPS; com PDF não faz falta):

- Arch: `sudo pacman -S ghostscript`
- Ubuntu/Debian: `sudo apt install ghostscript`
- macOS: `brew install ghostscript`
- Windows: instale o Ghostscript e confira se o comando `gs` funciona no terminal. Se só existir `gswin64c`, o EPS não vai funcionar sem um ajuste no `imposicao.py` (linha 99).

## 2. Criar o ambiente e instalar as bibliotecas (uma vez só)

Abra o terminal dentro da pasta `automacao-prosa-e-verso`.

Linux e macOS:

```
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Windows (PowerShell):

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

## 3. Rodar o site

Linux e macOS: `.venv/bin/python servidor.py` Windows: `.venv\Scripts\python servidor.py`

Abra no navegador: **http://127.0.0.1:8000**

Deixe o terminal aberto enquanto usa o site. Para parar, aperte `Ctrl+C`. Não abra o `index.html` direto da pasta: os cálculos rodam no Python e só funcionam pelo servidor.

## 4. Usar

- **Diagramação:** solte o PDF ou EPS do rótulo, ajuste as medidas, clique em *Gerar diagramação*, confira a prévia (zoom de 100% a 600%) e baixe em PDF ou .ai.
- **Orçamento:** escolha o papel e a quantidade. As medidas e o espaço vêm da Diagramação; o botão *Importar da diagramação* traz de novo.
- **Configurações:** edite os preços, os limites das faixas, o tamanho da folha e a taxa fixa. Clique em *Salvar configurações*.

## Problemas comuns

- **Porta 8000 em uso:** o servidor já está rodando em outro terminal. Feche-o e rode de novo.
- **`ModuleNotFoundError`:** você rodou com o Python do sistema. Use o `.venv` como nos passos acima.
- **Erro ao abrir EPS:** o Ghostscript não está instalado ou o comando `gs` não está no PATH.
- **Site mostrando versão antiga:** atualize a página com `Ctrl+Shift+R`.
- **Acessar de outro computador da rede:** não funciona como está, porque o servidor só responde na própria máquina. Dá para mudar (`host="0.0.0.0"` no `servidor.py`), mas isso não foi testado.
