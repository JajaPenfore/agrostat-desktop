"""AgroStat Desktop — estatística experimental agrícola multi-cultura em código único.

Execute com Python 3.10 ou superior:
    python agrostat.py

Ou baixe o executável para Windows (AgroStat.exe), que não exige Python instalado.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
import csv
from datetime import date, datetime
import gc
import html
import io
import json
import logging
import math
import numbers
import os
from pathlib import Path
import queue
import random
import re
import sys
import tempfile
import threading
import time
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk
from typing import Any, Iterable
import unicodedata
import warnings as python_warnings
import zipfile


def app_directory() -> Path:
    """Pasta de dados do AgroStat (projetos, log e cache do matplotlib).

    Pode ser trocada pela variável de ambiente AGROSTAT_DATA_DIR.
    """
    override = os.environ.get('AGROSTAT_DATA_DIR')
    if override:
        return Path(override).expanduser()
    base = Path(os.environ.get('APPDATA') or os.environ.get('XDG_DATA_HOME') or Path.home() / '.local' / 'share')
    return base / 'AgroStat'


# CORREÇÃO: o matplotlib lê a pasta de configuração e cache (MPLCONFIGDIR) no momento
# em que é importado. Antes, essa pasta era definida só dentro de main(), depois da
# importação, e por isso a configuração não tinha efeito. Agora é definida antes.
try:
    _pasta_matplotlib = app_directory() / 'matplotlib'
    _pasta_matplotlib.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault('MPLCONFIGDIR', str(_pasta_matplotlib))
except OSError:
    pass  # sem permissão de escrita: o matplotlib usa a pasta padrão dele

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure
import numpy as np
from scipy import stats

__version__ = '2.0.1'


# =============================================================================
# 1. TEMA E ESTILOS VISUAIS (TKINTER / TTK)
# =============================================================================

BG = "#f3f5ee"
FOREST = "#193e32"
FOREST_DARK = "#123026"
ACCENT = "#d8ee95"
GREEN = "#426f53"
WHITE = "#ffffff"
INK = "#243b30"
TEXT = "#425248"
MUTED = "#72816f"
BORDER = "#dfe6d8"
SOFT = "#eaf1df"
WARNING = "#9a6a24"
WARNING_BG = "#fbf2df"
DANGER = "#aa513c"
SUCCESS = "#3b6b43"

PALETTE = {
    "bg": BG, "forest": FOREST, "forest_dark": FOREST_DARK,
    "accent": ACCENT, "green": GREEN, "white": WHITE,
    "ink": INK, "text": TEXT, "muted": MUTED,
    "border": BORDER, "soft": SOFT,
    "warning": WARNING, "warning_bg": WARNING_BG,
    "danger": DANGER, "success": SUCCESS,
}


def apply_theme(root: tk.Misc) -> dict[str, tuple]:
    """Aplica o tema nativo da área de trabalho e devolve tuplas de fontes reutilizáveis.

    Usa apenas tkinter/ttk. A fonte Segoe UI existe nas instalações Windows
    suportadas; DejaVu Sans ou Arial servem de alternativa em outros sistemas.
    """
    available = {f.casefold(): f for f in tkfont.families(root)}
    family = next((available[f.casefold()] for f in ("Segoe UI", "DejaVu Sans", "Arial", "Helvetica", "Nimbus Sans L", "Latin Modern Sans") if f.casefold() in available), tkfont.nametofont("TkDefaultFont", root=root).actual()["family"])
    mono = next((available[f.casefold()] for f in ("Consolas", "DejaVu Sans Mono", "Courier New", "Courier") if f.casefold() in available), tkfont.nametofont("TkFixedFont", root=root).actual()["family"])
    fonts = {
        "body": (family, 10), "small": (family, 9),
        "subtitle": (family, 11), "title": (family, 24, "bold"),
        "eyebrow": (family, 9, "bold"), "heading": (family, 13, "bold"),
        "metric": (family, 24, "bold"), "mono": (mono, 10),
    }
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont", "TkCaptionFont"):
        tkfont.nametofont(name, root=root).configure(family=family, size=10)
    tkfont.nametofont("TkFixedFont", root=root).configure(family=mono, size=10)
    root.configure(background=BG)
    # Não defina uma opção curinga *Font: ela vira uma opção explícita do widget
    # e passa a valer sobre a fonte declarada nos estilos ttk de rótulos/botões.
    # As fontes nomeadas do Tk acima já dão o padrão do corpo de texto sem igualar
    # títulos e rótulos de métricas ao mesmo tamanho.
    root.option_add("*Listbox.font", fonts["body"])
    root.option_add("*Listbox.background", WHITE)
    root.option_add("*Listbox.foreground", TEXT)
    root.option_add("*Listbox.selectBackground", FOREST)
    root.option_add("*Listbox.selectForeground", WHITE)
    root.option_add("*Text.background", WHITE)
    root.option_add("*Text.foreground", TEXT)
    root.option_add("*Text.selectBackground", SOFT)
    root.option_add("*Text.selectForeground", INK)

    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", font=fonts["body"], background=BG, foreground=TEXT,
                    bordercolor=BORDER, darkcolor=BORDER, lightcolor=BORDER,
                    troughcolor=SOFT, selectbackground=FOREST,
                    selectforeground=WHITE, focuscolor=GREEN)
    style.configure("TFrame", background=BG)
    style.configure("Main.TFrame", background=BG)
    style.configure("Sidebar.TFrame", background=FOREST)
    style.configure("Card.TFrame", background=WHITE, relief="flat", borderwidth=1)
    style.configure("Toolbar.TFrame", background=WHITE)
    style.configure("TLabel", background=BG, foreground=TEXT)
    style.configure("Title.TLabel", background=BG, foreground=FOREST, font=fonts["title"])
    style.configure("Eyebrow.TLabel", background=BG, foreground=GREEN, font=fonts["eyebrow"])
    style.configure("Subtitle.TLabel", background=BG, foreground=MUTED, font=fonts["subtitle"])
    style.configure("Muted.TLabel", background=BG, foreground=MUTED, font=fonts["small"])
    style.configure("Status.TLabel", background=BG, foreground=MUTED, font=fonts["small"], padding=(10, 6))
    style.configure("Sidebar.TLabel", background=FOREST, foreground="#d8e5d9")
    style.configure("SidebarTitle.TLabel", background=FOREST, foreground=WHITE, font=(family, 22, "bold"))
    style.configure("SidebarMuted.TLabel", background=FOREST, foreground="#a6bca9", font=fonts["small"])
    style.configure("CardTitle.TLabel", background=WHITE, foreground=FOREST, font=fonts["heading"])
    style.configure("CardText.TLabel", background=WHITE, foreground=TEXT)
    style.configure("CardMuted.TLabel", background=WHITE, foreground=MUTED, font=fonts["small"])
    style.configure("Metric.TLabel", background=WHITE, foreground=FOREST, font=fonts["metric"])
    style.configure("Warning.TLabel", background=WARNING_BG, foreground=WARNING, padding=(12, 9), font=fonts["small"])
    style.configure("Danger.TLabel", background=BG, foreground=DANGER)

    style.configure("TButton", background=WHITE, foreground=FOREST,
                    padding=(13, 8), relief="flat", borderwidth=1,
                    bordercolor=BORDER, focusthickness=2, focuscolor=GREEN)
    style.map("TButton", background=[("disabled", "#edf0e8"), ("pressed", "#dde8d0"), ("active", "#edf3e4")],
              foreground=[("disabled", "#98a28f")], bordercolor=[("focus", GREEN)])
    style.configure("Secondary.TButton", background=WHITE, foreground=FOREST)
    style.configure("Primary.TButton", background=FOREST, foreground=WHITE,
                    bordercolor=FOREST, font=(family, 10, "bold"))
    style.map("Primary.TButton", background=[("disabled", "#b1c1aa"), ("pressed", FOREST_DARK), ("active", "#2b5740")],
              foreground=[("disabled", "#eef3e9"), ("!disabled", WHITE)], bordercolor=[("focus", GREEN)])
    style.configure("Danger.TButton", background="#fbefea", foreground=DANGER, bordercolor="#efd7cb")
    style.map("Danger.TButton", background=[("active", "#f3ded4"), ("pressed", "#ebcbbd")])
    style.configure("Nav.TButton", background=FOREST, foreground="#c5d7c9", anchor="w",
                    padding=(15, 12), borderwidth=0, relief="flat", font=fonts["body"])
    style.map("Nav.TButton", background=[("pressed", FOREST_DARK), ("active", "#29513e")],
              foreground=[("disabled", "#738c78"), ("!disabled", "#dbe8dc")])
    style.configure("ActiveNav.TButton", background=ACCENT, foreground=FOREST,
                    anchor="w", padding=(15, 12), borderwidth=0,
                    relief="flat", font=(family, 10, "bold"))
    style.map("ActiveNav.TButton", background=[("pressed", "#c6df7d"), ("active", "#e3f2b5")],
              foreground=[("!disabled", FOREST)])

    style.configure("TEntry", fieldbackground=WHITE, foreground=TEXT,
                    bordercolor=BORDER, padding=(7, 6), insertcolor=FOREST)
    style.map("TEntry", bordercolor=[("focus", GREEN)], fieldbackground=[("disabled", "#edf0e8")])
    style.configure("TCombobox", fieldbackground=WHITE, background=WHITE,
                    foreground=TEXT, arrowcolor=GREEN, padding=(7, 6), bordercolor=BORDER)
    style.map("TCombobox", fieldbackground=[("readonly", WHITE), ("disabled", "#edf0e8")],
              foreground=[("readonly", TEXT), ("disabled", MUTED)],
              selectbackground=[("readonly", WHITE)], selectforeground=[("readonly", TEXT)],
              bordercolor=[("focus", GREEN)])
    style.configure("TSpinbox", fieldbackground=WHITE, background=WHITE,
                    arrowcolor=GREEN, foreground=TEXT, padding=(7, 6))
    style.configure("TCheckbutton", background=BG, foreground=TEXT, padding=(0, 5))
    style.map("TCheckbutton", background=[("active", BG)], foreground=[("disabled", MUTED)])
    style.configure("TRadiobutton", background=BG, foreground=TEXT, padding=(0, 5))
    style.map("TRadiobutton", background=[("active", BG)])
    style.configure("TLabelframe", background=BG, bordercolor=BORDER, relief="solid", borderwidth=1)
    style.configure("TLabelframe.Label", background=BG, foreground=GREEN, font=(family, 10, "bold"))
    style.configure("TSeparator", background=BORDER)
    style.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(0, 0, 0, 0))
    style.configure("TNotebook.Tab", background="#e9eee1", foreground=MUTED,
                    padding=(16, 10), borderwidth=0)
    style.map("TNotebook.Tab", background=[("selected", WHITE), ("active", SOFT)],
              foreground=[("selected", FOREST)])
    style.configure("Treeview", background=WHITE, fieldbackground=WHITE,
                    foreground=TEXT, bordercolor=BORDER, rowheight=30,
                    font=fonts["body"], borderwidth=1, relief="solid")
    style.configure("Treeview.Heading", background="#edf2e6", foreground=GREEN,
                    font=(family, 9, "bold"), padding=(9, 9), relief="flat")
    style.map("Treeview", background=[("selected", FOREST)], foreground=[("selected", WHITE)])
    style.map("Treeview.Heading", background=[("active", "#e1ead4")])
    style.configure("Vertical.TScrollbar", background="#c8d4bc", troughcolor=BG,
                    borderwidth=0, arrowcolor=GREEN, arrowsize=13)
    style.configure("Horizontal.TScrollbar", background="#c8d4bc", troughcolor=BG,
                    borderwidth=0, arrowcolor=GREEN, arrowsize=13)
    style.configure("TProgressbar", background=GREEN, troughcolor=SOFT, borderwidth=0)
    return fonts

# =============================================================================
# 2. GUIA METODOLÓGICO
# =============================================================================

GUIDE_TEXT = """AGROSTAT · GUIA DE ESTATÍSTICA EXPERIMENTAL AGRÍCOLA

1. APLICAÇÃO A QUALQUER CULTURA E ORGANIZAÇÃO POR EXPERIMENTO

O AgroStat Desktop organiza cada ensaio com sua própria base de dados,
cultura, local, período, objetivo, unidade experimental, variáveis e
configuração estatística. Você pode manter vários experimentos no mesmo
projeto — por exemplo: soja, milho, café, sorgo, arroz, feijão, trigo,
algodão, cana-de-açúcar, hortaliças, frutíferas, pastagens, espécies
florestais ou plantas ornamentais — ou digitar qualquer outra espécie.

O termo "tratamento" é geral: pode representar cultivares, híbridos, clones,
doses de fertilizantes, produtos fitossanitários, sistemas de manejo,
espaçamentos, lâminas de irrigação, substratos ou épocas de plantio.

2. COMECE PELA PERGUNTA E PELA UNIDADE EXPERIMENTAL

A unidade experimental é a menor unidade que recebe um tratamento de forma
independente no nível de casualização definido no campo ou na casa de
vegetação. Pode ser uma parcela útil, canteiro, vaso, planta individual,
árvore, touceira ou piquete.

Várias folhas, frutos, colmos ou leituras medidos na mesma parcela são
subamostras (ou leituras técnicas): servem para descrever melhor aquela
parcela, mas não aumentam o número de repetições independentes do
tratamento. Na aba Dados e na Análise, configure o papel de colunas R1–Rn
(subamostras, leituras técnicas ou repetições independentes em formato
largo) e, quando houver várias linhas por unidade, ative o agrupamento
pela média da unidade experimental.

Exemplo ilustrativo (Café · Junho 2026): há 11 identificadores de plantas
(4 de Guará Amarelo, 5 de Arara e 2 de Obatã), com quatro leituras R1–R4
de Brix, galhos, clorofila e temperatura por planta. As coletas ocorreram
em 23 e 26/06/2026 (data e cultivar parcialmente associadas), unidades de
galhos/clorofila/temperatura não constam na fonte e o valor 44 em
Clorofila R3 de Arara-2 deve ser conferido no registro original.

3. MEDIDAS REPETIDAS NO TEMPO E MÚLTIPLAS DATAS

Quando a mesma planta, vaso ou parcela é avaliada em várias datas
sucessivas, essas avaliações apresentam dependência temporal (medidas
repetidas no tempo). A ANOVA comum para DIC ou DBC não deve tratar várias
datas da mesma unidade como repetições independentes.

Se houver coluna de data de avaliação, mapeie-a na conferência das
colunas: o aplicativo verifica automaticamente se a mesma unidade aparece
em várias datas ou se os tratamentos estão desbalanceados entre datas.

4. REPETIÇÃO, CASUALIZAÇÃO E CONTROLE LOCAL

Repetição permite estimar a variabilidade experimental. Casualização sorteia
os tratamentos entre as unidades e reduz tendenciosidade. Controle local
agrupa unidades semelhantes (em blocos, linhas ou colunas) para isolar a
variação que não é causada pelo tratamento.

A cultura estudada não impõe automaticamente o delineamento: a escolha entre
DIC, DBC, Fatorial, Quadrado Latino ou Parcelas Subdivididas deve refletir
como o experimento foi instalado e casualizado.

5. DELINEAMENTOS DISPONÍVEIS

- DIC (Delineamento Inteiramente Casualizado): indicado para condições
  homogêneas (casa de vegetação, laboratório ou área uniforme). Um fator
  de tratamento. Aceita grupos de tamanhos iguais ou diferentes, desde que
  haja graus de liberdade para estimar o resíduo.

- DBC (Delineamento em Blocos Casualizados): indicado quando há uma fonte
  de variação conhecida no terreno. Exige blocos completos e balanceados
  (uma observação por tratamento em cada bloco, ou mesmo número de repetições
  por tratamento em todos os blocos; com repetição dentro do bloco, o modelo
  aditivo reúne no resíduo a variação dentro da parcela e eventual interação
  tratamento × bloco).

- Fatorial de dois fatores (A × B): exclusivo para dois fatores, combinando
  todos os níveis de A e B em estrutura completa e balanceada, em DIC ou em
  blocos completos (DBC). Não suporta três ou mais fatores e não realiza
  desdobramento automático de interações (avalie a interação A × B antes dos
  efeitos principais).

- DQL (Quadrado Latino): controla duas direções de variação (Linhas e
  Colunas). Exige k ≥ 3 tratamentos e o mesmo número de tratamentos, linhas
  e colunas, com cada tratamento aparecendo uma vez por linha e coluna.

- Parcelas Subdivididas em Blocos: exclusivo para dois fatores em blocos
  completos balanceados — Fator A sorteado nas parcelas principais dentro de
  cada bloco e Fator B sorteado nas subparcelas dentro de cada parcela
  principal. O aplicativo testa A contra o Erro da parcela e testa B e A × B
  contra o Erro da subparcela (sem desdobramento automático de interações).

6. VARIÁVEIS, UNIDADES E CONVERSÕES EXPLÍCITAS

Cada experimento pode conter múltiplas variáveis resposta (produtividade,
altura, diâmetro, massa seca/fresca, número de folhas, Brix, clorofila,
temperatura, entre outras). Informe nome, unidade de medida e descrição
sempre que conhecidos.

O AgroStat preserva as unidades originais e não inventa unidades ausentes.
Qualquer conversão de unidade (por exemplo, massa da parcela para kg/ha)
depende de escolha explícita do usuário e dos dados necessários (como a
área útil da parcela), gerando uma nova coluna sem alterar a medição bruta.

7. RESUMOS DESCRITIVOS, CV E COMPARAÇÕES DE MÉDIAS

- Média, mediana, quartis (método linear tipo 7), variância amostral
  (n - 1), desvio padrão (s) e erro padrão da média (s / √n).
- CV descritivo: 100 × s / média (dispersão bruta dos dados).
- CV residual da ANOVA: 100 × √QM_resíduo / média geral (precisão do ensaio
  após descontar tratamentos, blocos ou fatores do modelo).
- Comparações múltiplas: para DIC, DBC (inclusive DBC com repetição dentro do
  bloco) e DQL, o aplicativo executa o Teste de Tukey (HSD para tamanhos iguais
  e Tukey-Kramer para tamanhos desiguais, com DMS exata para n igual ou DMS
  aproximada pela média harmônica e significância par a par com n reais) com
  agrupamento por letras (a, b, c…), além dos testes t bilaterais
  complementares com ajuste sequencial de Holm (distintos do teste de Tukey).
  Para Fatorial e Parcelas Subdivididas, calcula Tukey/Tukey-Kramer das médias
  marginais dos Fatores A e B (sem desdobramento automático de interações).

8. LIMITES DOS MODELOS LINEARES, ESCALAS E MÉTODOS NÃO IMPLEMENTADOS

Os modelos implementados pressupõem erros aproximadamente normais,
variâncias homogêneas e independência entre unidades experimentais.
Os testes de Shapiro–Wilk (até 5.000 observações), Jarque–Bera (aproximação
assintótica para n ≥ 8) e Brown–Forsythe são diagnósticos exploratórios sobre
os resíduos ajustados e têm baixo poder em amostras pequenas.

Escalas que exigem cautela ou outro modelo (sinalizadas automaticamente):
- Respostas binárias (0/1): podem exigir regressão logística ou GLM binomial.
- Proporções ou porcentagens próximas dos extremos (0% ou 100%): podem ter
  variância desigual e exigir GLM (binomial/beta) ou transformação adequada.
- Contagens inteiras pequenas com zeros (ex.: frutos, folhas, insetos):
  frequentemente exigem GLM (Poisson ou Binomial Negativa).
- Escores ou notas ordinais: não garantem espaçamento igual nem normalidade;
  avalie métodos ordinais ou não paramétricos.

Limitações metodológicas atuais (ausentes nesta versão):
- Não há análise específica para medidas repetidas no tempo, modelos mistos
  (REML / efeitos aleatórios gerais) ou Modelos Lineares Generalizados (GLM).
- Não há suporte a fatoriais com 3 ou mais fatores, ANCOVA ou modelos
  desbalanceados fora do DIC.
- Não há desdobramento automático de interações A × B.

Não detectar diferença estatística (p ≥ α) não comprova igualdade entre
tratamentos, e significância estatística não mede importância agronômica.

9. COMPARAÇÃO ENTRE VARIÁVEIS (CORRELAÇÃO E REGRESSÃO LINEAR)

Na aba "4. Comparar variáveis", você pode comparar diretamente uma variável
consolidada (como Brix médio, já resumido a partir das leituras R1–R4) com
altura, diâmetro, comprimento/número de galhos, volume, peso, clorofila e
demais variáveis numéricas do experimento:
- Gráficos de dispersão em grade e detalhado, coloridos por grupo/cultivar,
  com linha de tendência linear.
- Tabela lado a lado das médias e desvios por grupo (quando selecionado).
- Correlação de Pearson (r), coeficiente de determinação (R²), correlação de
  Spearman (ρ) e equação da reta (y = ax + b).
- Independência das unidades: diferencia número de registros da base, pares
  válidos (n) e unidades experimentais distintas. Quando a coluna de unidade
  possui identificadores repetidos ou múltiplas datas na mesma unidade, a
  comparação bloqueia o uso ingênuo das linhas repetidas (exigindo correção,
  filtro de uma data ou agregação explícita de subamostras da mesma ocasião).
- Atenção: correlação mede associação e não comprova relação de causa e efeito;
  em amostras pequenas (n < 15), avalie sempre os pontos no gráfico.

10. LIMITES DE TAMANHO E INTEGRIDADE DOS DADOS

Para manter o processamento local responsivo e seguro contra arquivos corrompidos:
- Tabelas: até 10.000 linhas, 150 colunas e 500.000 células por experimento.
- Arquivos de entrada (.csv, .tsv, .xlsx): até 20 MB (e 150 MB descompactados
  em planilhas Excel).
- Projetos JSON (.agrostat.json): até 30 MB por arquivo.
- Comparações múltiplas (Tukey/Holm) e planejador: até 60 tratamentos por
  análise (ou 60 níveis por fator no sorteio).
- Consequência: qualquer importação, edição, desempilhamento ou salvamento que
  ultrapasse esses limites é recusada com aviso claro antes de modificar o
  experimento ativo. Para bases maiores, divida por ensaio/safra antes de abrir.

REFERÊNCIAS DE ESTUDO

Costa, Paulo Roberto da. Estatística. 3ª ed. Santa Maria: UFSM/CTISM,
e-Tec Brasil, 2011.

Dessaune Filho, Nilton. Noções Básicas de Estatística Experimental.
Vitória: EMCAPA, Documentos 32, 1987.
"""

# =============================================================================
# 3. GERADORES DE RELATÓRIOS (TEXTO E RTF)
# =============================================================================

_DESIGN_TITLES = {
    "dic": "Delineamento Inteiramente Casualizado (DIC)",
    "dbc": "Delineamento em Blocos Casualizados (DBC)",
    "factorial": "Experimento Fatorial de Dois Fatores",
    "dql": "Delineamento em Quadrado Latino (DQL)",
    "split": "Experimento em Parcelas Subdivididas",
}


def _fmt(value, digits: int = 4) -> str:
    if value is None or isinstance(value, bool):
        return "-"
    try:
        num = float(value)
    except (TypeError, ValueError):
        return str(value)
    if not math.isfinite(num):
        return "-"
    return f"{num:,.{digits}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _pfmt(value) -> str:
    if value is None:
        return "-"
    num = float(value)
    if not math.isfinite(num):
        return "-"
    return "< 0,0001" if num < 0.0001 else _fmt(num, 4)


def _format_tukey_block(title: str, tukey: dict, response_label: str) -> list[str]:
    if not tukey or not tukey.get("groups"):
        return []
    lines = [
        title,
        "================================================================================",
        f"  {'Tratamento / Grupo':<28} {'n':>4}  {'Média':>14}  {'EPM':>12}  {'Grupo'}",
        "--------------------------------------------------------------------------------",
    ]
    for g in tukey["groups"]:
        lines.append(
            f"  {str(g['name'])[:28]:<28} {g['n']:>4}  {_fmt(g['mean'], 6):>14}  {_fmt(g.get('modelSE'), 6):>12}  {g['letters']}"
        )
    lines.append("--------------------------------------------------------------------------------")
    if tukey.get("equalN"):
        lines.append(f"  DMS(5%) = {_fmt(tukey['dms5'], 4)}   |   DMS(1%) = {_fmt(tukey['dms1'], 4)}   (alpha ativo: {_fmt(tukey['alpha'] * 100, 0)}%: DMS = {_fmt(tukey['dms'], 4)})")
    else:
        lines.append(
            f"  Grupos desbalanceados (Tukey-Kramer): DMS aprox. (média harmônica): "
            f"5% = {_fmt(tukey['dmsHarmonic5'], 4)} | 1% = {_fmt(tukey['dmsHarmonic1'], 4)}"
        )
    lines.append("  Médias seguidas de pelo menos uma letra igual não diferem estatisticamente pelo teste de Tukey.")
    lines.append("================================================================================")
    return lines


def build_anova_text_report(result: dict, dataset: dict, config: dict) -> str:
    """Monta um relatório agronômico clássico em fonte monoespaçada, inspirado na saída do AgroEstat."""
    design = config.get("design", "dic")
    design_title = _DESIGN_TITLES.get(design, design.upper())
    if design == "dbc" and "repetição dentro do bloco" in str(result.get("method", "")).lower():
        design_title = "Delineamento em Blocos Casualizados com Repetição dentro do Bloco"
    response = config.get("response", result.get("response", "Variável"))
    unit = result.get("responseUnit") or "Não informada"
    lines = [
        "AgroStat Desktop · Relatório Estatístico Experimental",
        "--------------------------------------------------------------------------------",
        f"Experimento : {dataset.get('name', 'Experimento')}",
        f"Cultura     : {dataset.get('crop', 'Cultura agrícola')}",
        f"Delineamento: {design_title}",
        f"Variável    : {response} (Unidade: {unit})",
        f"Gerado em   : {datetime.now().strftime('%d/%m/%Y %H:%M')}",
        "================================================================================",
        "",
        "Estatística Descritiva dos Grupos / Tratamentos:",
        "================================================================================",
        f"  {'Grupo':<20} {'n':>3}  {'Média':>12}  {'Variância':>12}  {'Desv. Pad.':>12}  {'EPM':>11}",
        "--------------------------------------------------------------------------------",
    ]
    for g in result.get("groups", []):
        lines.append(
            f"  {str(g['name'])[:20]:<20} {g['n']:>3}  {_fmt(g['mean'], 6):>12}  "
            f"{_fmt(g.get('variance'), 6):>12}  {_fmt(g.get('sd'), 6):>12}  {_fmt(g.get('se'), 6):>11}"
        )
    lines.extend([
        "================================================================================",
        "",
        f"Análise de Variância (ANOVA) - {response}",
        "================================================================================",
        f"  {'Causas de Variação':<24} {'GL':>4}  {'SQ':>14}  {'QM':>14}  {'F':>11}  {'P':>10}",
        "--------------------------------------------------------------------------------",
    ])
    for r in result.get("table", []):
        f_txt = f"{_fmt(r['f'], 2)}{r.get('sig', '')}" if r.get("f") is not None else "-"
        p_txt = _pfmt(r.get("p")) if r.get("p") is not None else "-"
        ms_txt = _fmt(r.get("ms"), 6) if r.get("ms") is not None else "-"
        lines.append(
            f"  {str(r['source'])[:24]:<24} {r['df']:>4}  {_fmt(r['ss'], 6):>14}  {ms_txt:>14}  {f_txt:>11}  {p_txt:>10}"
        )
    lines.extend([
        "--------------------------------------------------------------------------------",
        "  ** significativo a 1% (p < 0,01); * significativo a 5% (p < 0,05); NS não significativo.",
        "================================================================================",
        "",
        f"Média Geral do Experimento: {_fmt(result.get('grandMean'), 6)}",
        f"Desvio Padrão Residual....: {_fmt(result.get('residualSD'), 6)}",
        f"Erro Padrão da Média......: {_fmt(result.get('residualSE'), 6) if result.get('residualSE') is not None else 'ver EPM por grupo'}",
        f"Coeficiente de Variação...: {_fmt(result.get('cv'), 6) + ' %' if result.get('cv') is not None else '-'}",
        "",
    ])

    if result.get("tukey"):
        lines.append("Comparação entre as Médias de Tratamentos")
        lines.append("================================================================================")
        lines.extend(_format_tukey_block("                             Teste de Tukey", result["tukey"], response))
        lines.append("")
    if result.get("tukeyA"):
        lines.extend(_format_tukey_block(f"Teste de Tukey · {config.get('factorA', 'Fator A')} (médias marginais)", result["tukeyA"], response))
        lines.append("")
    if result.get("tukeyB"):
        lines.extend(_format_tukey_block(f"Teste de Tukey · {config.get('factorB', 'Fator B')} (médias marginais)", result["tukeyB"], response))
        lines.append("")

    if result.get("comparisons"):
        lines.extend([
            "Comparações Múltiplas Complementares (Teste t com Ajuste de Holm)",
            "--------------------------------------------------------------------------------",
            f"  {'Par (A vs B)':<30} {'Dif.':>11}  {'t':>9}  {'p bruto':>10}  {'p Holm':>10}  {'Conclusão'}",
        ])
        for c in result["comparisons"]:
            pair_lbl = f"{c['a']} x {c['b']}"[:30]
            lines.append(
                f"  {pair_lbl:<30} {_fmt(c['diff'], 4):>11}  {_fmt(c['t'], 3):>9}  "
                f"{_pfmt(c['pRaw']):>10}  {_pfmt(c['p']):>10}  {'Signif.' if c['significant'] else 'NS'}"
            )
        lines.append("")

    if result.get("warnings"):
        lines.append("Observações e Limitações:")
        for w in result["warnings"]:
            lines.append(f"  - {w}")
    return "\n".join(lines)


def build_compare_text_report(compare_result: dict, dataset: dict) -> str:
    """Monta um relatório monoespaçado de comparação/correlação, adequado para exportar em RTF."""
    res = compare_result
    if res.get("nUnits") is not None:
        unit_mode = "agregadas pela média" if res.get("aggregatedByUnit") else f"coluna {res.get('unitColumn', '')}"
        unit_line = f"Unidades distintas: {res['nUnits']} ({unit_mode}) | Registros na base: {res['nRows']}"
    else:
        unit_line = f"Registros na base : {res['nRows']} (sem coluna de unidade; 1 linha = 1 observação)"
    lines = [
        "AgroStat Desktop · Relatório de Comparação entre Variáveis",
        "--------------------------------------------------------------------------------",
        f"Experimento       : {dataset.get('name', 'Experimento')}",
        f"Cultura           : {dataset.get('crop', 'Cultura agrícola')}",
        f"Variável em foco  : {res['target']}",
        unit_line,
        f"Gerado em         : {datetime.now().strftime('%d/%m/%Y %H:%M')}",
        "================================================================================",
        "",
    ]
    if res.get("groupSummaries"):
        all_cols = [res["target"], *res["predictors"]]
        lines.append(f"Médias por {res['groupColumn']}:")
        lines.append("--------------------------------------------------------------------------------")
        for g in res["groupSummaries"]:
            parts = [f"{col}: {_fmt(g['variables'][col]['mean'], 3)}" for col in all_cols]
            lines.append(f"  {g['group']} (n={g['n']}): " + " | ".join(parts))
        lines.append("")

    lines.extend([
        f"Correlação e Regressão Linear com {res['target']}:",
        "================================================================================",
        f"  {'Variável':<20} {'n(par)':>6}  {'Pearson r':>10}  {'p':>9}  {'R²(%)':>7}  {'Spearman':>9}  {'p(S)':>9}",
        "--------------------------------------------------------------------------------",
    ])
    for p in res["pairs"]:
        r2_txt = _fmt((p["rSquared"] or 0) * 100, 1) if p["rSquared"] is not None else "-"
        lines.append(
            f"  {str(p['variable'])[:20]:<20} {p['n']:>6}  {_fmt(p['pearsonR'], 4):>10}  {_pfmt(p['pearsonP']):>9}  "
            f"{r2_txt:>7}  {_fmt(p['spearmanRho'], 4):>9}  {_pfmt(p['spearmanP']):>9}"
        )
    lines.append("================================================================================")
    if res.get("warnings"):
        lines.append("")
        lines.append("Observações metodológicas:")
        for w in res["warnings"]:
            lines.append(f"  - {w}")
    return "\n".join(lines)


def _rtf_escape(text: str) -> str:
    out = []
    for ch in text:
        if ch in ("\\", "{", "}"):
            out.append("\\" + ch)
        elif ch == "\t":
            out.append("\\tab ")
        elif ord(ch) < 128:
            out.append(ch)
        else:
            code = ord(ch)
            signed = code if code < 32768 else code - 65536
            out.append(f"\\u{signed}?")
    return "".join(out)


def to_rtf(text: str) -> str:
    """Envolve as linhas de um relatório em texto simples monoespaçado num documento RTF válido."""
    header = (
        r"{\rtf1\ansi\ansicpg1252\deff0\deflang1046"
        r"{\fonttbl{\f0\fmodern\fprq1\fcharset0 Courier New;}}"
        r"{\colortbl ;\red0\green0\blue0;}"
        r"\viewkind4\uc1\pard\cf1\f0\fs20 "
    )
    body = "\\par\r\n".join(_rtf_escape(line) for line in text.splitlines())
    return header + body + "\\par\r\n}\r\n"

# =============================================================================
# 4. DADOS, IMPORTAÇÃO, PROJETOS E SORTEIO EXPERIMENTAL
# =============================================================================

MAX_ROWS = 10_000
MAX_COLS = 150
MAX_CELLS = 500_000
MAX_FILE_BYTES = 20 * 1024 * 1024
FORMAT = "AgroStat Desktop"
VERSION = 2
SUPPORTED_VERSIONS = {1, 2}
DESIGNS = {"dic", "dbc", "factorial", "dql", "split"}

CROP_SUGGESTIONS = [
    "Soja",
    "Milho",
    "Café",
    "Sorgo",
    "Arroz",
    "Feijão",
    "Trigo",
    "Algodão",
    "Cana-de-açúcar",
    "Hortaliças",
    "Frutíferas",
    "Pastagens",
    "Espécies florestais",
    "Plantas ornamentais",
]

EXPERIMENTAL_UNIT_SUGGESTIONS = [
    "Parcela de campo",
    "Planta individual",
    "Vaso",
    "Canteiro",
    "Árvore",
    "Touceira / cova",
    "Subparcela",
    "Unidade amostral",
]

COLUMN_ROLES = {
    "response": "Variável resposta",
    "treatment": "Tratamento",
    "unit": "Identificador da unidade experimental",
    "block": "Bloco / repetição",
    "factorA": "Fator A",
    "factorB": "Fator B",
    "row": "Linha (Quadrado latino)",
    "column": "Coluna (Quadrado latino)",
    "date": "Data de avaliação",
    "reading": "Leitura repetida (R1–Rn)",
    "info": "Informativa / auxiliar",
}

TEXT_ROLES = {"unit", "treatment", "block", "factorA", "factorB", "row", "column", "date", "info"}
NUMERIC_ROLES = {"response", "reading"}

READING_MEANINGS = {
    "subsamples": "Subamostras da mesma unidade experimental (média por linha)",
    "technical": "Leituras técnicas repetidas da mesma amostra (média por linha)",
    "independent_reps": "Repetições independentes em colunas (NÃO resumir em média)",
    "none": "Manter colunas separadas (sem média automática)",
}

MISSING_READING_MODES = {
    "complete": "Exigir todas as leituras válidas (média vazia se faltar leitura)",
    "available": "Usar leituras válidas disponíveis (documentar lacunas)",
}

SCALE_TYPES = {
    "continuous": "Medida contínua (ex.: kg/ha, cm, g, °Brix, °C)",
    "count": "Contagem (ex.: nº de frutos, folhas, insetos)",
    "proportion": "Proporção ou porcentagem (%)",
    "binary": "Binária (ex.: 0 ou 1, presença/ausência)",
    "ordinal": "Nota ou escore ordinal",
}

_UNIT_HEADER_HINTS = {
    "id", "identificador", "codigo", "cod", "parcela", "planta", "vaso", "arvore",
    "unidade", "unidade experimental", "amostra", "canteiro", "talhao",
    "individuo", "animal", "ponto", "etiqueta", "registro", "num", "numero",
    "seq", "sequencia", "lote", "tag",
}
_ID_SECONDARY_TOKENS = {
    "id", "identificador", "codigo", "cod", "num", "numero", "seq", "sequencia",
    "etiqueta", "tag", "registro", "lote",
}
_YEAR_HINTS = {"ano", "year", "safra"}
_TREATMENT_HEADER_HINTS = {
    "tratamento", "trat", "treatment", "cultivar", "variedade", "genotipo",
    "hibrido", "clone", "especie", "produto", "fungicida", "herbicida",
    "inseticida", "manejo", "sistema", "irrigacao", "adubacao", "fertilizante",
    "espacamento", "densidade", "dose", "doses", "substrato", "cobertura",
    "testemunha", "grupo", "epoca de plantio", "epoca",
}
_BLOCK_HEADER_HINTS = {"bloco", "bloc", "block", "repeticao", "repeticoes", "rep", "quadra"}
_FACTORA_HEADER_HINTS = {"fator a", "factor a", "fator 1", "factor 1", "parcela principal"}
_FACTORB_HEADER_HINTS = {"fator b", "factor b", "fator 2", "factor 2", "subparcela"}
_ROW_HEADER_HINTS = {"linha", "row", "fileira"}
_COLUMN_HEADER_HINTS = {"coluna", "column", "col"}
_DATE_HEADER_HINTS = {"data", "date", "data de coleta", "data coleta", "data de avaliacao", "data avaliacao", "avaliacao", "coleta"}
_NON_RESPONSE_ROLES = (
    _UNIT_HEADER_HINTS
    | _TREATMENT_HEADER_HINTS
    | _BLOCK_HEADER_HINTS
    | _FACTORA_HEADER_HINTS
    | _FACTORB_HEADER_HINTS
    | _ROW_HEADER_HINTS
    | _COLUMN_HEADER_HINTS
    | _DATE_HEADER_HINTS
    | {"ano", "year"}
)
_COUNT_NAME_HINTS = (
    "numero", "contagem", "qtd", "quantidade", "nº", "folhas", "frutos",
    "espigas", "vagens", "perfilhos", "brotos", "insetos", "ovos",
    "esporos", "plantas", "ramos", "galhos", "estande",
)
_ORDINAL_NAME_HINTS = ("nota", "notas", "escore", "escores", "score", "scores", "escala")
_LEADING_ZERO_CODE = re.compile(r"^[+-]?0\d+(?:[.,]\d+)?(?:[eE][+-]?\d+)?$")
_LEADING_ZERO_INT = re.compile(r"^[+-]?0\d+$")
_DATE_PATTERNS = (
    re.compile(r"^\d{1,2}/\d{1,2}/\d{2,4}$"),
    re.compile(r"^\d{4}-\d{1,2}-\d{1,2}(?:[ T]\d{2}:\d{2}(?::\d{2})?)?$"),
    re.compile(r"^\d{1,2}-\d{1,2}-\d{2,4}$"),
)
_READING_PATTERNS = (
    re.compile(r"^(.+?)\s+R(\d+)$", re.I),
    re.compile(r"^(.+?)[_-]R(\d+)$", re.I),
    re.compile(r"^(.+?)\s+Rep(?:eti[cç][aã]o)?\s*(\d+)$", re.I),
    re.compile(r"^(.+?)\s+L(\d+)$", re.I),
    re.compile(r"^(.+?)\s+Amostra\s*(\d+)$", re.I),
)


def _clean(value):
    return "" if value is None else str(value).lstrip("\ufeff").strip()


def _fold(value):
    return "".join(c for c in unicodedata.normalize("NFD", _clean(value)) if not unicodedata.combining(c)).lower()


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _id_text(value):
    if value is None or isinstance(value, (bool, np.bool_)):
        return ""
    if isinstance(value, str):
        return _clean(value).replace("\xa0", " ")
    if isinstance(value, numbers.Integral):
        return str(int(value))
    if isinstance(value, numbers.Real):
        f = float(value)
        if not math.isfinite(f):
            return ""
        return str(int(f)) if f.is_integer() else str(f)
    return _clean(value)


def _raw_cell_value(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return value
    if isinstance(value, (date, datetime)):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, (int, float)):
        return value if math.isfinite(value) else ""
    return _clean(value).replace("\xa0", " ")


def _looks_like_date(value):
    if isinstance(value, (date, datetime)):
        return True
    text = _clean(value)
    if not text:
        return False
    return any(p.fullmatch(text) for p in _DATE_PATTERNS)


def extract_unit_from_header(column_name: str) -> str:
    """Extrai a unidade explícita entre parênteses no final do nome, sem inventar unidades."""
    text = _clean(column_name)
    if not text:
        return ""
    match = re.search(r"\(([^()]+)\)\s*$", text)
    if match:
        unit = match.group(1).strip()
        if unit and not re.fullmatch(r"\d+|original\s+\d+", unit, re.I):
            return unit
    return ""


def numeric_value(value, *, allow_leading_zeros: bool = False):
    """Converte números decimais sem ambiguidade, preservando datas, rótulos e códigos com zeros à esquerda."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return value
    if isinstance(value, (date, datetime)):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, (int, float)):
        return value if math.isfinite(value) else ""
    text = _clean(value).replace("\xa0", " ")
    if not text:
        return ""
    if not allow_leading_zeros and _LEADING_ZERO_CODE.fullmatch(text):
        return text
    if re.fullmatch(r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?", text):
        try:
            number = float(text)
            if math.isfinite(number):
                return int(number) if number.is_integer() and abs(number) < 2**53 else number
        except (ValueError, OverflowError):
            pass
    elif re.fullmatch(r"[+-]?\d+,\d+(?:[eE][+-]?\d+)?", text):
        try:
            number = float(text.replace(",", "."))
            return number if math.isfinite(number) else text
        except (ValueError, OverflowError):
            pass
    elif re.fullmatch(r"[+-]?\d{1,3}(?:\.\d{3})+,\d+", text):
        try:
            number = float(text.replace(".", "").replace(",", "."))
            return number if math.isfinite(number) else text
        except (ValueError, OverflowError):
            pass
    return text


def _unique_headers(headers):
    columns, seen = [], set()
    for i, value in enumerate(headers):
        base = _clean(value) or f"Coluna {i + 1}"
        result, n = base, 2
        while result in seen:
            result = f"{base} ({n})"
            n += 1
        columns.append(result)
        seen.add(result)
    return columns


def _matrix_to_dataset(matrix):
    raw = [list(r) for r in matrix if any(_clean(v) for v in r)]
    if len(raw) < 2:
        raise ValueError("A planilha precisa de um cabeçalho e pelo menos uma linha de dados.")
    width = max((i + 1 for r in raw for i, v in enumerate(r) if _clean(v)), default=0)
    if width <= 0:
        raise ValueError("A planilha precisa de um cabeçalho e pelo menos uma linha de dados.")
    if width > MAX_COLS or len(raw) - 1 > MAX_ROWS or width * len(raw) > MAX_CELLS:
        raise ValueError("Importe até 10.000 linhas, 150 colunas e 500.000 células por tabela.")
    header_rows = 2 if sum(bool(re.fullmatch(r"R\d+", _clean(v), re.I)) for v in raw[1]) >= 2 else 1
    headers = [raw[0][i] if i < len(raw[0]) else "" for i in range(width)]
    if header_rows == 2:
        section = ""
        for i, head in enumerate(headers):
            if _clean(head):
                section = _clean(head)
            leaf = _clean(raw[1][i]) if i < len(raw[1]) else ""
            headers[i] = f"{section} {leaf.upper()}" if re.fullmatch(r"R\d+", leaf, re.I) else leaf or _clean(head) or f"Coluna {i + 1}"
    columns = _unique_headers(headers)
    raw_rows = [{col: _raw_cell_value(row[i] if i < len(row) else "") for i, col in enumerate(columns)} for row in raw[header_rows:]]
    rows = [{col: numeric_value(raw_row[col]) for col in columns} for raw_row in raw_rows]
    if not rows:
        raise ValueError("A planilha não possui linhas de dados abaixo do cabeçalho.")
    return {"columns": columns, "rows": rows, "rawRows": raw_rows, "meta": {"headerRows": header_rows, "imported": True}}


def parse_delimited(text):
    """Read CSV/TSV text, detecting delimiters outside quoted fields."""
    if not isinstance(text, str):
        raise ValueError("Informe o conteúdo da tabela como texto.")
    text = text.lstrip("\ufeff")
    if not text.strip():
        raise ValueError("O arquivo está vazio.")
    if len(text.encode("utf-8")) > MAX_FILE_BYTES:
        raise ValueError("O texto excede o limite de 20 MB.")
    candidates = []
    for delimiter in (";", "\t", ","):
        try:
            sample = []
            for row in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True):
                if any(_clean(v) for v in row):
                    sample.append(row)
                    if len(sample) >= 20:
                        break
            lengths = [len(r) for r in sample]
            if not lengths:
                continue
            mode, common = Counter(lengths).most_common(1)[0]
            header_ok = mode > 1 and len(sample[0]) == mode
            uniform_ok = mode > 1 and common == len(lengths)
            score = (150 if header_ok else 100 if mode > 1 else 0) + (40 if uniform_ok else 0) + common * 3 + min(mode, 100)
            candidates.append((score, delimiter))
        except csv.Error:
            pass
    if not candidates:
        raise ValueError("Não foi possível ler o CSV. Confira delimitadores e aspas sem fechamento.")
    delimiter = max(candidates, key=lambda pair: pair[0])[1]
    try:
        raw = []
        for row in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True):
            if any(_clean(v) for v in row):
                raw.append(row)
            if len(raw) > MAX_ROWS + 2:
                raise ValueError("Importe até 10.000 linhas por tabela.")
    except csv.Error as exc:
        raise ValueError("Há uma célula com aspas sem fechamento ou um CSV inválido.") from exc
    return {**_matrix_to_dataset(raw), "delimiter": delimiter}


def _check_file(path, extensions):
    path = Path(path)
    if not path.is_file():
        raise ValueError("O arquivo selecionado não foi encontrado.")
    if path.suffix.lower() not in extensions:
        raise ValueError("Use um arquivo CSV, TSV ou XLSX.")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("O arquivo excede o limite de 20 MB.")
    return path


def _open_excel(path):
    path = _check_file(path, {".xlsx"})
    try:
        with zipfile.ZipFile(path) as archive:
            if sum(info.file_size for info in archive.infolist()) > 150 * 1024 * 1024:
                raise ValueError("O conteúdo descompactado do Excel excede 150 MB. Exporte apenas os dados do ensaio.")
        import openpyxl
        return openpyxl.load_workbook(path, read_only=True, data_only=True)
    except ImportError as exc:
        raise ValueError("O suporte XLSX requer openpyxl. Instale as dependências do aplicativo.") from exc
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Não foi possível abrir o Excel. Confira se o arquivo está íntegro e sem senha.") from exc


def list_excel_sheets(path):
    workbook = _open_excel(path)
    try:
        return list(workbook.sheetnames)
    finally:
        workbook.close()


def read_spreadsheet(path, sheet_name=None):
    path = _check_file(path, {".csv", ".tsv", ".txt", ".xlsx"})
    if path.suffix.lower() != ".xlsx":
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-16") if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252")
        return parse_delimited(text)
    workbook = _open_excel(path)
    try:
        chosen = sheet_name or workbook.sheetnames[0]
        if chosen not in workbook.sheetnames:
            raise ValueError(f"A aba “{chosen}” não existe no arquivo Excel.")
        sheet = workbook[chosen]
        if sheet.max_row > MAX_ROWS + 2 or sheet.max_column > MAX_COLS or sheet.max_row * sheet.max_column > MAX_CELLS:
            raise ValueError("Importe até 10.000 linhas, 150 colunas e 500.000 células por aba.")
        result = _matrix_to_dataset(sheet.iter_rows(values_only=True))
        result["sheetNames"] = list(workbook.sheetnames)
        result["selectedSheet"] = chosen
        result["meta"]["notes"] = ["Fórmulas do Excel usam o último valor salvo pelo Excel; células sem resultado salvo ficam vazias. Nenhuma fórmula é executada."]
        return result
    finally:
        workbook.close()


def _detect_reading_groups(columns, rows):
    """Detect repeated measurement columns such as R1..R4 or Rep1..Rep4."""
    groups = {}
    for column in columns:
        col_str = str(column).strip()
        for pattern in _READING_PATTERNS:
            match = pattern.fullmatch(col_str)
            if match:
                base = match[1].strip()
                idx = int(match[2])
                groups.setdefault(base, []).append((column, idx))
                break
    valid = {}
    for base, readings in groups.items():
        if len(readings) < 2 or len({index for _, index in readings}) != len(readings):
            continue
        readings = sorted(readings, key=lambda item: item[1])
        if not all(any(_is_number(numeric_value(r.get(column))) for r in rows) for column, _ in readings):
            continue
        valid[base] = [column for column, _ in readings]
    return valid


def _folded_header_parts(header: str) -> tuple[str, list[str]]:
    base = re.sub(r"\s*\([^)]*\)\s*$", "", _clean(header)).strip()
    camel_split = re.sub(r"([a-z\u00e0-\u00ff0-9])([A-Z\u00c0-\u00dd])", r"\1 \2", base)
    folded = _fold(camel_split)
    tokens = [t for t in re.split(r"[\s_/-]+", folded) if t]
    return folded, tokens


def _header_matches_hint(folded_header: str, hints: set[str]) -> bool:
    if folded_header in hints:
        return True
    base, tokens = _folded_header_parts(folded_header)
    if base in hints:
        return True
    return bool(tokens and (tokens[0] in hints or base.startswith(tuple(f"{h} " for h in hints)) or base.startswith(tuple(f"{h}_" for h in hints))))


def _suggest_scale_type(col_name: str, num_vals: list[float]) -> str:
    if not num_vals:
        return "continuous"
    distinct = set(num_vals)
    folded = _fold(col_name)
    unit = _fold(extract_unit_from_header(col_name))
    if len(distinct) <= 2 and distinct.issubset({0, 1}):
        return "binary"
    if "%" in unit or "%" in col_name or "propor" in folded or "incid" in folded or "sever" in folded or "germin" in folded:
        if all(0 <= v <= 100 for v in num_vals):
            return "proportion"
    if any(h in folded for h in _ORDINAL_NAME_HINTS) and all(0 <= v <= 10 and float(v).is_integer() for v in num_vals) and len(distinct) >= 2:
        return "ordinal"
    if all(v >= 0 and float(v).is_integer() for v in num_vals) and max(num_vals) <= 30 and len(distinct) >= 3:
        if any(h in folded for h in _COUNT_NAME_HINTS) or any(v == 0 for v in num_vals):
            return "count"
    return "continuous"


def inspect_columns(columns, rows, existing_roles=None, derived_groups=None, reading_cols=None):
    """Inspeciona as colunas para distinguir IDs, datas, tratamentos, fatores e respostas."""
    existing_roles = dict(existing_roles or {})
    derived_groups = dict(derived_groups or {})
    if reading_cols is None:
        reading_cols = {c for cols in derived_groups.values() for c in cols}
    n_rows = len(rows)
    explicit_factor_a_hints = {"fator a", "factor a", "fator 1", "factor 1"}
    explicit_factor_b_hints = {"fator b", "factor b", "fator 2", "factor 2"}
    has_explicit_fa = any(_header_matches_hint(_folded_header_parts(c)[0], explicit_factor_a_hints) for c in columns)
    has_explicit_fb = any(_header_matches_hint(_folded_header_parts(c)[0], explicit_factor_b_hints) for c in columns)
    profiles = []
    for col in columns:
        raw_vals = [r.get(col, "") for r in rows]
        non_empty = [v for v in raw_vals if _clean(v) != ""]
        num_vals = []
        date_count = 0
        text_samples = []
        leading_zero_texts = []
        for v in non_empty:
            if _looks_like_date(v):
                date_count += 1
            else:
                nv = numeric_value(v)
                if _is_number(nv):
                    num_vals.append(nv)
                else:
                    txt = _clean(v)
                    text_samples.append(txt)
                    if _LEADING_ZERO_INT.fullmatch(txt):
                        leading_zero_texts.append(txt)
        n_non_empty = len(non_empty)
        n_num = len(num_vals)
        n_text = len(text_samples)
        camel_folded, header_tokens = _folded_header_parts(col)
        extracted_unit = extract_unit_from_header(col)
        is_code_with_leading_zeros = (
            bool(leading_zero_texts)
            and len(leading_zero_texts) == n_text
            and (n_num == 0 or all(float(v).is_integer() for v in num_vals))
        )
        if n_non_empty == 0:
            dtype = "empty"
        elif date_count >= 0.7 * n_non_empty:
            dtype = "date"
        elif is_code_with_leading_zeros:
            dtype = "text"
        elif n_num == n_non_empty:
            dtype = "integer" if all(float(v).is_integer() for v in num_vals) else "numeric"
        elif n_num > 0 and n_text > 0:
            dtype = "mixed"
        else:
            dtype = "text"

        unique_non_empty = len({_id_text(v) for v in non_empty})
        has_measure_hint = bool(extracted_unit) or any(h in camel_folded for h in _COUNT_NAME_HINTS) or any(h in camel_folded for h in _ORDINAL_NAME_HINTS)
        sorted_ints = sorted(int(v) for v in num_vals) if (dtype == "integer" and len(num_vals) == n_rows and n_rows >= 3) else []
        is_sequential_int = (
            bool(sorted_ints)
            and sorted_ints == list(range(sorted_ints[0], sorted_ints[0] + n_rows))
            and not has_measure_hint
        )
        looks_like_id_tokens = (
            not has_measure_hint
            and bool(set(header_tokens) & _ID_SECONDARY_TOKENS)
            and not _header_matches_hint(camel_folded, _TREATMENT_HEADER_HINTS)
            and not _header_matches_hint(camel_folded, _BLOCK_HEADER_HINTS)
        )
        issues = []
        if 0 < len(non_empty) < n_rows:
            issues.append(f"{n_rows - len(non_empty)} valor(es) ausente(s)")
        if is_code_with_leading_zeros:
            issues.append(f"Contém código(s) com zero à esquerda (ex.: {leading_zero_texts[0]}): preservado como texto para manter distinção")
        elif dtype == "mixed":
            samples_txt = ", ".join(dict.fromkeys(text_samples[:3]))
            issues.append(f"Mistura números e texto ({n_text} texto(s): {samples_txt})")

        if col in existing_roles and existing_roles[col] in COLUMN_ROLES:
            role = existing_roles[col]
        elif col in derived_groups:
            role = "response"
        elif col in reading_cols:
            role = "reading"
        elif _header_matches_hint(camel_folded, explicit_factor_a_hints):
            role = "factorA"
        elif _header_matches_hint(camel_folded, explicit_factor_b_hints):
            role = "factorB"
        elif has_explicit_fa and camel_folded == "parcela principal":
            role = "info"
        elif has_explicit_fb and camel_folded == "subparcela":
            role = "info"
        elif _header_matches_hint(camel_folded, _FACTORA_HEADER_HINTS):
            role = "factorA"
        elif _header_matches_hint(camel_folded, _FACTORB_HEADER_HINTS):
            role = "factorB"
        elif _header_matches_hint(camel_folded, _BLOCK_HEADER_HINTS):
            role = "block"
        elif _header_matches_hint(camel_folded, _ROW_HEADER_HINTS):
            role = "row"
        elif _header_matches_hint(camel_folded, _COLUMN_HEADER_HINTS):
            role = "column"
        elif _header_matches_hint(camel_folded, _DATE_HEADER_HINTS) or dtype == "date":
            role = "date"
        elif _header_matches_hint(camel_folded, _TREATMENT_HEADER_HINTS):
            role = "treatment"
        elif _header_matches_hint(camel_folded, _YEAR_HINTS):
            role = "info"
        elif _header_matches_hint(camel_folded, _UNIT_HEADER_HINTS) or looks_like_id_tokens or is_sequential_int:
            role = "unit"
        elif dtype in ("numeric", "integer", "mixed") and n_num > 0:
            role = "response"
        elif dtype == "text" and 2 <= unique_non_empty < max(3, n_rows):
            role = "treatment"
        elif dtype == "text" and unique_non_empty == n_rows and n_rows >= 3:
            role = "unit"
        else:
            role = "info"

        profiles.append({
            "name": col,
            "dataType": dtype,
            "nonEmptyCount": n_non_empty,
            "missingCount": n_rows - n_non_empty,
            "uniqueCount": unique_non_empty,
            "sampleValues": [_id_text(v) or _clean(v) for v in non_empty[:3]],
            "suggestedRole": role,
            "extractedUnit": extracted_unit,
            "suggestedScaleType": _suggest_scale_type(col, num_vals) if not is_code_with_leading_zeros else "continuous",
            "issues": issues,
        })
    return profiles


def summarize_factor_levels(rows, column):
    """Reúne os níveis distintos e a contagem de linhas de uma coluna de fator/tratamento, preservando zeros à esquerda e hífens."""
    total = len(rows or [])
    if not column:
        return {"column": "", "levels": [], "uniqueCount": 0, "validCount": 0, "missingCount": total, "totalRows": total}
    counts = {}
    missing = 0
    for row in rows or []:
        val = _id_text(row.get(column))
        if not val:
            missing += 1
            continue
        counts[val] = counts.get(val, 0) + 1
    levels = [{"label": label, "count": count} for label, count in counts.items()]
    return {
        "column": column,
        "levels": levels,
        "uniqueCount": len(levels),
        "validCount": total - missing,
        "missingCount": missing,
        "totalRows": total,
    }


def summarize_factorial_combinations(rows, factor_a_col, factor_b_col):
    """Resume as combinações A x B observadas e os níveis marginais diretamente das colunas de fatores."""
    total = len(rows or [])
    if not factor_a_col or not factor_b_col:
        return {
            "levelsA": [], "levelsB": [], "combinations": [],
            "expectedComboCount": 0, "observedComboCount": 0, "missingCount": total, "totalRows": total,
        }
    counts_a = {}
    counts_b = {}
    combos = {}
    missing = 0
    for row in rows or []:
        a_val = _id_text(row.get(factor_a_col))
        b_val = _id_text(row.get(factor_b_col))
        if not a_val or not b_val:
            missing += 1
            continue
        counts_a[a_val] = counts_a.get(a_val, 0) + 1
        counts_b[b_val] = counts_b.get(b_val, 0) + 1
        key = (a_val, b_val)
        combos[key] = combos.get(key, 0) + 1
    return {
        "levelsA": [{"label": lbl, "count": cnt} for lbl, cnt in counts_a.items()],
        "levelsB": [{"label": lbl, "count": cnt} for lbl, cnt in counts_b.items()],
        "combinations": [{"label": f"{a} × {b}", "a": a, "b": b, "count": cnt} for (a, b), cnt in combos.items()],
        "expectedComboCount": len(counts_a) * len(counts_b),
        "observedComboCount": len(combos),
        "missingCount": missing,
        "totalRows": total,
    }


def _normalize_columns_by_role(columns, rows, roles, raw_rows=None, skip_cols=None):
    """Preserve textual codes/categories as strings while keeping response/reading columns numeric."""
    skip = set(skip_cols or ())
    for col in columns:
        if col in skip:
            continue
        role = roles.get(col, "")
        if role in TEXT_ROLES:
            for i, row in enumerate(rows):
                src = raw_rows[i].get(col, "") if (raw_rows is not None and i < len(raw_rows)) else row.get(col, "")
                if src is None or src == "":
                    row[col] = ""
                elif isinstance(src, str):
                    row[col] = _clean(src).replace("\xa0", " ")
                elif isinstance(src, bool):
                    row[col] = str(src)
                elif isinstance(src, (date, datetime)):
                    row[col] = src.strftime("%d/%m/%Y")
                elif isinstance(src, numbers.Integral):
                    row[col] = str(int(src))
                elif isinstance(src, numbers.Real) and math.isfinite(float(src)):
                    f = float(src)
                    row[col] = str(int(f)) if f.is_integer() else str(f)
                else:
                    row[col] = _clean(src)
        elif role in NUMERIC_ROLES:
            for i, row in enumerate(rows):
                src = raw_rows[i].get(col, "") if (raw_rows is not None and i < len(raw_rows)) else row.get(col, "")
                row[col] = numeric_value(src)


def _check_table_limits(columns, rows):
    if len(columns) > MAX_COLS:
        raise ValueError(f"A tabela excede o limite de {MAX_COLS} colunas.")
    if len(rows) > MAX_ROWS:
        raise ValueError(f"A tabela excede o limite de {MAX_ROWS} linhas.")
    if len(rows) * len(columns) > MAX_CELLS:
        raise ValueError(f"A tabela excede o limite de {MAX_CELLS} células.")


def _ensure_variable_defs(columns, rows, meta):
    """Cria ou sincroniza os metadados das variáveis sem inventar unidades."""
    variables = deepcopy(meta.get("variables", {}))
    roles = meta.get("columnRoles", {})
    derived_groups = meta.get("derivedGroups", {})
    reading_cols = {c for cols in derived_groups.values() for c in cols}
    profiles = inspect_columns(columns, rows, existing_roles=roles, derived_groups=derived_groups, reading_cols=reading_cols)
    for prof in profiles:
        col = prof["name"]
        if not roles.get(col):
            roles[col] = prof["suggestedRole"]
        if roles[col] == "response" or col in variables or col in derived_groups:
            entry = dict(variables.get(col, {}))
            entry.setdefault("label", col)
            if "unit" not in entry:
                entry["unit"] = prof["extractedUnit"]
            entry.setdefault("description", "")
            entry.setdefault("scaleType", prof["suggestedScaleType"])
            variables[col] = entry
    # Mantém apenas as definições de colunas que existem
    variables = {k: v for k, v in variables.items() if k in columns}
    roles = {k: v for k, v in roles.items() if k in columns}
    meta["columnRoles"] = roles
    meta["variables"] = variables
    return profiles


def apply_column_mapping(dataset, column_roles=None, variable_defs=None, reading_configs=None, raw_rows=None):
    """Aplica os papéis de coluna revisados pelo usuário, os metadados das variáveis e as configurações dos grupos de leituras."""
    result = deepcopy(dataset)
    columns, rows = result["columns"], result["rows"]
    meta = result.setdefault("meta", {})
    if column_roles is not None:
        if not isinstance(column_roles, dict):
            raise ValueError("O mapeamento de funções das colunas deve ser um dicionário.")
        invalid_roles = [f"{c}: {r}" for c, r in column_roles.items() if c in columns and r not in COLUMN_ROLES]
        if invalid_roles:
            raise ValueError(f"Função de coluna desconhecida: {', '.join(invalid_roles)}.")
        meta["columnRoles"] = {c: r for c, r in column_roles.items() if c in columns and r in COLUMN_ROLES}
    if variable_defs is not None:
        if not isinstance(variable_defs, dict):
            raise ValueError("As definições de variáveis devem ser um dicionário.")
        cleaned_vars = {}
        for col, vdef in variable_defs.items():
            if col not in columns or not isinstance(vdef, dict):
                continue
            scale_type = vdef.get("scaleType", "continuous")
            if scale_type not in SCALE_TYPES:
                raise ValueError(f'Tipo de escala inválido para "{col}": {scale_type}.')
            cleaned_vars[col] = {
                "label": _clean(vdef.get("label")) or col,
                "unit": _clean(vdef.get("unit")),
                "description": _clean(vdef.get("description")),
                "scaleType": scale_type,
            }
        meta["variables"] = cleaned_vars
    if reading_configs is not None:
        if not isinstance(reading_configs, dict):
            raise ValueError("A configuração dos grupos de leitura deve ser um dicionário.")
        existing_derived = set(meta.get("derivedGroups", {}))
        existing_reading_groups = set(meta.get("readingGroups", {}))
        existing_conversions = set(meta.get("derivedConversions", {}))
        reading_groups = deepcopy(meta.get("readingGroups", {}))
        derived_groups = deepcopy(meta.get("derivedGroups", {}))
        pending_new_cols = []
        validated_configs = []
        for raw_out_col, rcfg in reading_configs.items():
            out_col = _clean(raw_out_col)
            if not out_col:
                raise ValueError("Informe um nome válido para a variável resumida do grupo de leituras.")
            if not isinstance(rcfg, dict):
                raise ValueError(f'A configuração do grupo de leituras "{out_col}" é inválida.')
            raw_cols = rcfg.get("columns")
            if not isinstance(raw_cols, (list, tuple)) or len(raw_cols) < 2:
                raise ValueError(f'O grupo "{out_col}" deve selecionar pelo menos duas colunas numéricas.')
            cols_in = [c for c in raw_cols if isinstance(c, str)]
            if len(cols_in) != len(raw_cols) or any(c not in columns for c in cols_in) or len(set(cols_in)) != len(cols_in):
                raise ValueError(f'O grupo "{out_col}" referencia colunas inexistentes ou repetidas.')
            meaning = rcfg.get("meaning", "subsamples")
            if meaning not in READING_MEANINGS:
                raise ValueError(f'Significado inválido para o grupo "{out_col}": {meaning}.')
            missing_mode = rcfg.get("missingMode", "complete")
            if missing_mode not in MISSING_READING_MODES:
                raise ValueError(f'Modo de valores ausentes inválido para o grupo "{out_col}": {missing_mode}.')
            if out_col in cols_in:
                raise ValueError(
                    f'A coluna de saída "{out_col}" não pode fazer parte das próprias leituras agrupadas (autorreferência).'
                )
            if out_col in existing_conversions:
                raise ValueError(f'A coluna "{out_col}" já é usada por uma conversão de unidade. Escolha outro nome.')
            if out_col in columns and out_col not in existing_derived and (
                meaning in {"subsamples", "technical"} or out_col not in existing_reading_groups
            ):
                raise ValueError(
                    f'Já existe uma coluna original chamada "{out_col}". Para preservar os dados originais, escolha um nome exclusivo para o grupo de leituras.'
                )
            if out_col not in columns and out_col not in pending_new_cols:
                pending_new_cols.append(out_col)
            validated_configs.append((out_col, cols_in, meaning, missing_mode, _clean(rcfg.get("base")) or out_col))

        projected_derived = set(derived_groups)
        for out_col, cols_in, meaning, _, _ in validated_configs:
            if meaning in {"subsamples", "technical"}:
                projected_derived.add(out_col)
            else:
                projected_derived.discard(out_col)
        for out_col, cols_in, meaning, _, _ in validated_configs:
            if meaning in {"subsamples", "technical"} and (set(cols_in) & projected_derived):
                raise ValueError(
                    f'O grupo "{out_col}" referencia outra média derivada ({", ".join(sorted(set(cols_in) & projected_derived))}). '
                    'Use apenas colunas de leitura originais.'
                )
        if pending_new_cols:
            new_width = len(columns) + len(pending_new_cols)
            if new_width > MAX_COLS or len(rows) * new_width > MAX_CELLS:
                raise ValueError("A adição dos grupos de leitura ultrapassa o limite de 150 colunas ou 500.000 células.")

        for out_col, cols_in, meaning, missing_mode, base_name in validated_configs:
            reading_groups[out_col] = {
                "columns": cols_in,
                "meaning": meaning,
                "missingMode": missing_mode,
                "base": base_name,
            }
            if meaning in {"subsamples", "technical"}:
                if out_col not in columns:
                    columns.append(out_col)
                    for row in rows:
                        row[out_col] = ""
                derived_groups[out_col] = cols_in
                meta.setdefault("columnRoles", {})[out_col] = "response"
                for c in cols_in:
                    meta["columnRoles"][c] = "reading"
            else:
                derived_groups.pop(out_col, None)
                for c in cols_in:
                    if meta.get("columnRoles", {}).get(c) == "reading":
                        meta["columnRoles"][c] = "response"
        meta["readingGroups"] = reading_groups
        meta["derivedGroups"] = derived_groups
        if any(cfg.get("meaning") in {"subsamples", "technical"} for cfg in reading_groups.values()):
            meta["requiresUnitConfirmation"] = True
    _ensure_variable_defs(columns, rows, meta)
    roles = meta["columnRoles"]
    skip_derived = set(meta.get("derivedGroups", {})) | set(meta.get("derivedConversions", {}))
    _normalize_columns_by_role(columns, rows, roles, raw_rows=raw_rows, skip_cols=skip_derived)
    # Atualiza os padrões a partir dos papéis mapeados
    for role, target in (
        ("response", "defaultResponse"),
        ("treatment", "defaultTreatment"),
        ("block", "defaultBlock"),
        ("factorA", "defaultFactorA"),
        ("factorB", "defaultFactorB"),
        ("row", "defaultRow"),
        ("column", "defaultColumn"),
        ("date", "defaultDate"),
        ("unit", "idColumn"),
    ):
        found = next((c for c in columns if roles.get(c) == role), "")
        if found:
            meta[target] = found
        elif role != "response":
            meta.pop(target, None)
    recompute_derived(result)
    _check_table_limits(columns, rows)
    return result


def reset_column_roles(dataset):
    """Restaura os papéis de coluna detectados automaticamente e os campos padrão da análise, preservando dados e unidades."""
    result = deepcopy(dataset)
    columns, rows = result["columns"], result["rows"]
    meta = result.setdefault("meta", {})
    derived_groups = meta.get("derivedGroups", {})
    reading_cols = {c for cols in derived_groups.values() for c in cols}
    profiles = inspect_columns(columns, rows, existing_roles=None, derived_groups=derived_groups, reading_cols=reading_cols)
    new_roles = {prof["name"]: prof["suggestedRole"] for prof in profiles}
    meta.pop("defaultResponse", None)
    restored = apply_column_mapping(result, column_roles=new_roles)
    first_derived = next((c for c in derived_groups if c in columns and restored["meta"]["columnRoles"].get(c) == "response"), "")
    if first_derived:
        restored["meta"]["defaultResponse"] = first_derived
    return restored


def convert_variable_column(dataset, source_col, new_col, factor, unit="", description="", formula_label=""):
    """Cria uma nova coluna derivada por conversão de unidade aprovada pelo usuário, preservando os dados originais."""
    result = deepcopy(dataset)
    columns, rows = result["columns"], result["rows"]
    if source_col not in columns:
        raise ValueError(f'A coluna de origem "{source_col}" não existe na tabela.')
    new_col = _clean(new_col)
    if not new_col:
        raise ValueError("Informe o nome da nova coluna convertida.")
    if new_col == source_col:
        raise ValueError("A coluna convertida não pode ter o mesmo nome da coluna de origem (autorreferência).")
    if not _is_number(factor) or factor == 0:
        raise ValueError("Informe um fator de conversão numérico válido e diferente de zero.")
    meta = result.setdefault("meta", {})
    if new_col in meta.get("derivedGroups", {}):
        raise ValueError(f'A coluna "{new_col}" já é calculada por um grupo de leituras. Escolha outro nome.')
    existing_conversions = meta.setdefault("derivedConversions", {})
    if new_col in columns and new_col not in existing_conversions:
        raise ValueError(f'Já existe uma coluna chamada "{new_col}". Escolha outro nome para preservar os dados originais.')
    if new_col not in columns:
        if len(columns) + 1 > MAX_COLS or len(rows) * (len(columns) + 1) > MAX_CELLS:
            raise ValueError("A nova coluna excede os limites de 150 colunas ou 500.000 células.")
        columns.append(new_col)
    existing_conversions[new_col] = {
        "source": source_col,
        "factor": float(factor),
        "formula": _clean(formula_label) or f"{source_col} × {factor:g}",
    }
    meta.setdefault("conversions", []).append({
        "source": source_col,
        "target": new_col,
        "factor": float(factor),
        "unit": _clean(unit),
        "formula": existing_conversions[new_col]["formula"],
    })
    meta.setdefault("columnRoles", {})[new_col] = "response"
    meta.setdefault("variables", {})[new_col] = {
        "label": new_col,
        "unit": _clean(unit),
        "description": _clean(description) or f"Conversão explícita de {source_col} ({existing_conversions[new_col]['formula']}).",
        "scaleType": meta.get("variables", {}).get(source_col, {}).get("scaleType", "continuous"),
    }
    return recompute_derived(result)


def unstack_independent_readings(dataset, reading_columns, value_name, rep_column="Repetição", extra_name=None):
    """Transforma colunas largas de repetições independentes (R1..Rn) em um novo conjunto de dados no formato longo."""
    if not isinstance(reading_columns, (list, tuple)) or len(reading_columns) < 2:
        raise ValueError("Selecione pelo menos duas colunas de repetição.")
    if any(not isinstance(c, str) or c not in dataset.get("columns", []) for c in reading_columns) or len(set(reading_columns)) != len(reading_columns):
        raise ValueError("As colunas de repetição selecionadas são inválidas ou repetidas.")
    value_name = _clean(value_name)
    rep_column = _clean(rep_column)
    if not value_name:
        raise ValueError("Informe o nome da coluna da variável resposta no formato longo.")
    if not rep_column:
        raise ValueError("Informe o nome da coluna de repetições no formato longo.")
    if value_name == rep_column:
        raise ValueError("A coluna de repetição e a coluna da variável resposta devem ter nomes diferentes.")
    keep_cols = [c for c in dataset["columns"] if c not in reading_columns and c not in dataset.get("meta", {}).get("derivedGroups", {})]
    if value_name in keep_cols:
        raise ValueError(f'Já existe uma coluna chamada "{value_name}" nos dados mantidos. Escolha outro nome para a variável resposta.')
    if rep_column in keep_cols:
        raise ValueError(f'Já existe uma coluna chamada "{rep_column}" nos dados mantidos. Escolha outro nome para a coluna de repetição.')
    new_cols = keep_cols + [rep_column, value_name]
    n_new_rows = len(dataset["rows"]) * len(reading_columns)
    if len(new_cols) > MAX_COLS or n_new_rows > MAX_ROWS or n_new_rows * len(new_cols) > MAX_CELLS:
        raise ValueError("O desempilhamento ultrapassa o limite de 10.000 linhas, 150 colunas ou 500.000 células.")
    new_rows = []
    for row in dataset["rows"]:
        base = {c: row.get(c, "") for c in keep_cols}
        for col in reading_columns:
            val = numeric_value(row.get(col))
            new_rows.append({**base, rep_column: col, value_name: val if _is_number(val) else ""})
    old_roles = dataset.get("meta", {}).get("columnRoles", {})
    new_roles = {c: old_roles[c] for c in keep_cols if c in old_roles}
    new_roles[rep_column] = "block"
    new_roles[value_name] = "response"
    new_ds = {
        "id": "unstack-" + datetime.now().strftime("%Y%m%d%H%M%S"),
        "name": _clean(extra_name) or f"{dataset.get('name', 'Experimento')} (formato longo)",
        "crop": dataset.get("crop", "Cultura agrícola"),
        "location": dataset.get("location", ""),
        "period": dataset.get("period", ""),
        "objective": dataset.get("objective", ""),
        "observations": dataset.get("observations", ""),
        "experimentalUnit": dataset.get("experimentalUnit", ""),
        "columns": new_cols,
        "rows": new_rows,
        "meta": {
            "requiresUnitConfirmation": True,
            "demonstration": bool(dataset.get("meta", {}).get("demonstration", False)),
            "columnRoles": new_roles,
            "defaultResponse": value_name,
            "defaultBlock": rep_column,
            "notes": [
                f"Tabela convertida para formato longo a partir de {', '.join(reading_columns)}.",
                "Os dados originais permanecem preservados no experimento de origem.",
            ],
        },
    }
    if dataset.get("meta", {}).get("defaultTreatment") in keep_cols:
        new_ds["meta"]["defaultTreatment"] = dataset["meta"]["defaultTreatment"]
    return _validate_dataset(new_ds)


def aggregate_by_unit(rows, config, allow_multiple_dates=False):
    """Agrega linhas de subamostras pelo ID da unidade experimental, sem alterar as linhas originais."""
    unit = config.get("unit")
    response = config.get("response")
    if not unit:
        raise ValueError("Selecione a coluna que identifica a unidade experimental.")
    if not response:
        raise ValueError("Selecione a coluna: variável resposta.")
    if unit == response:
        raise ValueError("A coluna da unidade experimental deve ser diferente da variável resposta.")
    design = config.get("design", "dic")
    factor_keys = ["factorA", "factorB"] if design in ("factorial", "split") else ["treatment"]
    if design in ("dbc", "split") or (design == "factorial" and config.get("factorialBlocks")):
        factor_keys += ["block"]
    if design == "dql":
        factor_keys += ["row", "column"]
    columns = [config.get(k) for k in factor_keys if config.get(k)]
    date_col = config.get("date") or ""
    if unit in columns or (date_col and unit == date_col):
        raise ValueError("A coluna identificadora da unidade experimental deve ser diferente das colunas de fatores, bloco ou data.")

    grouped = defaultdict(list)
    for i, row in enumerate(rows):
        identity = _id_text(row.get(unit))
        if not identity:
            raise ValueError(f"Registro {i + 1}: falta o identificador da unidade experimental.")
        grouped[identity].append(row)

    multiple_dates = False
    exact_duplicates = False
    aggregated_rows = []
    for identity, rs in grouped.items():
        for c in columns:
            if len({_id_text(r.get(c, "")) for r in rs}) > 1:
                raise ValueError(f"A unidade {identity} tem valores diferentes em {c}. Use identificadores únicos para as parcelas.")
        if date_col:
            dates = {_id_text(r.get(date_col, "")) for r in rs if _id_text(r.get(date_col, ""))}
            blank_dates = sum(1 for r in rs if not _id_text(r.get(date_col, "")))
            if len(dates) > 1 or (dates and blank_dates > 0):
                multiple_dates = True
                if not allow_multiple_dates:
                    raise ValueError(
                        f'A unidade "{identity}" possui medições em datas diferentes ({date_col}). '
                        'Avaliações em datas distintas são medidas repetidas no tempo, não subamostras na mesma ocasião. '
                        'Filtre uma única data antes de agregar ou analisar.'
                    )
        if len(rs) > 1 and len({tuple((k, str(r.get(k, ""))) for k in sorted(r)) for r in rs}) == 1:
            exact_duplicates = True
        values = []
        for r in rs:
            nv = numeric_value(r.get(response))
            if not _is_number(nv):
                raise ValueError(f"Unidade {identity}: há respostas vazias ou inválidas em \"{response}\". Nenhuma subamostra foi descartada silenciosamente.")
            values.append(float(nv))
        agg_row = dict(rs[0])
        agg_row[unit] = identity
        agg_row[response] = math.fsum(values) / len(values)
        aggregated_rows.append(agg_row)
    summary = {
        "unitColumn": unit,
        "rawRowCount": len(rows),
        "unitCount": len(aggregated_rows),
        "missingRule": "Exige todas as subamostras com resposta numérica válida (sem descarte silencioso).",
        "formula": f"Média aritmética simples de \"{response}\" agrupada por \"{unit}\".",
        "multipleDatesPerUnit": multiple_dates,
        "exactDuplicatesDetected": exact_duplicates,
    }
    return aggregated_rows, summary


_RAW_COFFEE = [
    ["Guará Amarelo-1", "23/06/2026", 19, 16, 18, 20, 1.75, 67, 82, 81, 74, 3.8, 1.5, 7.45, 8.55, 32.68, 32.5, 32.68, 32.68, 9, 5, 13],
    ["Guará Amarelo-2", "26/06/2026", 16.1, 16.5, 15, 20.5, 1.66, 73, 75, 80, 75, 18.9, 2.4, 9.8, 16.4, 23.56, 23.81, 23.87, 24.18, 6, 2.5, 9],
    ["Guará Amarelo-3", "26/06/2026", 14.1, 12.3, 12.5, 10, 1.79, 91, 95, 84, 71, 1.1, 4.8, 3, 2.3, 23.93, 24.56, 24.81, 24.93, 7, 3.5, 11],
    ["Guará Amarelo-4", "26/06/2026", 18.2, 21, 13.9, 20, 1.91, 81, 78, 77, 74, 2.4, 8.7, 15, 17.2, 23.93, 25.62, 25.63, 25.37, 6, 3, 9],
    ["Arara-1", "26/06/2026", 24.8, 22, 13, 14, 1.87, 97, 92, 95, 93, 9.3, 8.7, 8.5, 20.7, 22.68, 22.68, 22.62, 22.87, 18, 10.8, 12],
    ["Arara-2", "26/06/2026", 16.5, 14.3, 15, 10, 1.64, 82, 83, 93, 91, 17, 6.6, 44, 15.2, 23.5, 24, 24.12, 24.81, 13, 8, 11],
    ["Arara-3", "26/06/2026", 16.1, 18.2, 13.2, 11, 1.78, 100, 98, 101, 82, 2.8, 9.7, 3.8, 8.9, 24.06, 23.93, 23.56, 23.5, 16, 8.5, 12],
    ["Arara-4", "26/06/2026", 21.2, 14.2, 18.8, 17, 1.92, 102, 104, 99, 113, 16.6, 7.7, 1.8, 14.1, 23.62, 23.62, 23.31, 23.43, 14, 7, 13],
    ["Arara-5", "26/06/2026", 15, 9, 18.7, 16.7, 1.83, 82, 92, 88, 87, 7.7, 12, 10.4, 18.8, 23.81, 23.81, 24, 23.93, 12, 6.5, 13],
    ["Obatã-1", "23/06/2026", 22.3, 18.9, 23, 20.8, 1.57, 67, 43, 60, 51, 8.6, 14.3, 13.5, 2.9, 28, 28, 28, 28, 7, 4.6, 13],
    ["Obatã-2", "23/06/2026", 22.5, 19.8, 21, 23.8, 1.51, 74, 68, 62, 71, 2.8, 1.7, 1.7, 1.5, 27.37, 27.8, 27.81, 27.87, 7, 4, 14],
]


def _coffee_metadata_notes():
    return [
        "Confirme se cada linha corresponde a uma planta independente e se R1–R4 são subamostras da mesma planta. As médias por linha são descritivas.",
        "Grupos desbalanceados: Guará Amarelo (4), Arara (5) e Obatã (2).",
        "Coletas em 23 e 26/06/2026: data e cultivar não estão totalmente separadas. Uma diferença não pode ser atribuída apenas à cultivar.",
        "Unidades de galhos, clorofila e temperatura e material de peso/volume não foram informados.",
        "Clorofila R3 de Arara-2 contém 44; confira no registro original.",
    ]


def _is_coffee_signature(columns, rows, cultivar_col):
    if not cultivar_col or "Clorofila R3" not in columns:
        return False
    cultivars = {_clean(r.get(cultivar_col)) for r in rows}
    has_arara2_44 = any(_clean(r.get("Planta")) == "Arara-2" and numeric_value(r.get("Clorofila R3")) == 44 for r in rows)
    return has_arara2_44 and {"Guará Amarelo", "Arara", "Obatã"}.issubset(cultivars)


def coffee_dataset():
    original = [
        "Planta", "Data",
        *[f"Brix R{i}" for i in range(1, 5)],
        "Altura (m)",
        *[f"Galhos R{i}" for i in range(1, 5)],
        *[f"Clorofila R{i}" for i in range(1, 5)],
        *[f"Temperatura R{i}" for i in range(1, 5)],
        "Volume (L)", "Peso (kg)", "Diâmetro (cm)",
    ]
    columns = ["Planta", "Cultivar", *original[1:], "Brix médio", "Galhos médios", "Clorofila média", "Temperatura média"]
    rows = []
    for values in _RAW_COFFEE:
        row = dict(zip(original, values))
        row["Cultivar"] = re.sub(r"-\d+$", "", values[0])
        for out, start in (("Brix médio", 2), ("Galhos médios", 7), ("Clorofila média", 11), ("Temperatura média", 15)):
            row[out] = sum(values[start:start + 4]) / 4
        rows.append(row)
    derived_groups = {
        "Brix médio": [f"Brix R{i}" for i in range(1, 5)],
        "Galhos médios": [f"Galhos R{i}" for i in range(1, 5)],
        "Clorofila média": [f"Clorofila R{i}" for i in range(1, 5)],
        "Temperatura média": [f"Temperatura R{i}" for i in range(1, 5)],
    }
    reading_groups = {
        out: {"columns": cols, "meaning": "subsamples", "missingMode": "complete", "base": out.split()[0]}
        for out, cols in derived_groups.items()
    }
    column_roles = {
        "Planta": "unit",
        "Cultivar": "treatment",
        "Data": "date",
        "Altura (m)": "response",
        "Volume (L)": "response",
        "Peso (kg)": "response",
        "Diâmetro (cm)": "response",
        "Brix médio": "response",
        "Galhos médios": "response",
        "Clorofila média": "response",
        "Temperatura média": "response",
    }
    for cols in derived_groups.values():
        for c in cols:
            column_roles[c] = "reading"
    variables = {
        "Brix médio": {"label": "Brix médio", "unit": "", "description": "Média de 4 leituras R1–R4 por planta (unidade não informada na origem).", "scaleType": "continuous"},
        "Altura (m)": {"label": "Altura (m)", "unit": "m", "description": "Altura da planta.", "scaleType": "continuous"},
        "Galhos médios": {"label": "Galhos médios", "unit": "", "description": "Média de 4 leituras R1–R4 (unidade não informada na origem).", "scaleType": "continuous"},
        "Clorofila média": {"label": "Clorofila média", "unit": "", "description": "Média de 4 leituras R1–R4 (unidade não informada na origem).", "scaleType": "continuous"},
        "Temperatura média": {"label": "Temperatura média", "unit": "", "description": "Média de 4 leituras R1–R4 (unidade não informada na origem).", "scaleType": "continuous"},
        "Volume (L)": {"label": "Volume (L)", "unit": "L", "description": "Volume informado na planilha (material não especificado na fonte).", "scaleType": "continuous"},
        "Peso (kg)": {"label": "Peso (kg)", "unit": "kg", "description": "Massa informada na planilha (material não especificado na fonte).", "scaleType": "continuous"},
        "Diâmetro (cm)": {"label": "Diâmetro (cm)", "unit": "cm", "description": "Diâmetro informado na planilha.", "scaleType": "continuous"},
    }
    return {
        "id": "cafe-original",
        "name": "Ensaio de café · Junho 2026",
        "crop": "Café",
        "location": "",
        "period": "23 e 26/06/2026",
        "objective": "Avaliação exploratória de três cultivares de café.",
        "observations": "Dados reais de campo com 11 registros e quatro leituras R1–R4 por planta.",
        "experimentalUnit": "Planta identificada (confirmar independência)",
        "columns": columns,
        "rows": rows,
        "source": "https://docs.google.com/spreadsheets/d/1syAYysdd1VeVqDl2eB3BCAlYt6HI79SwFSEFhet55GQ/edit",
        "meta": {
            "requiresUnitConfirmation": True,
            "demonstration": False,
            "idColumn": "Planta",
            "defaultTreatment": "Cultivar",
            "defaultResponse": "Brix médio",
            "defaultDate": "Data",
            "derivedGroups": derived_groups,
            "readingGroups": reading_groups,
            "columnRoles": column_roles,
            "variables": variables,
            "flaggedCells": [
                {"rowMatch": {"Planta": "Arara-2"}, "column": "Clorofila R3", "value": 44, "reason": "Clorofila R3 de Arara-2 contém 44; confira no registro original."}
            ],
            "notes": _coffee_metadata_notes(),
        },
    }


def _column_matches_reading_mean(rows, output_col, reading_cols):
    """Verifica se uma coluna existente já contém exatamente as médias por linha de reading_cols."""
    if not rows:
        return True
    has_any = False
    for row in rows:
        out_raw = row.get(output_col, "")
        readings = [numeric_value(row.get(c)) for c in reading_cols]
        all_ok = all(_is_number(v) for v in readings)
        if _clean(out_raw) == "":
            if all_ok:
                return False
            continue
        has_any = True
        out_num = numeric_value(out_raw)
        if not _is_number(out_num) or not all_ok:
            return False
        expected = math.fsum(float(v) for v in readings) / len(readings)
        if not math.isclose(float(out_num), expected, rel_tol=1e-6, abs_tol=1e-8):
            return False
    return has_any


def detect_cultivar_suffix_pattern(columns, rows):
    """Detecta se a coluna Cultivar tem valores terminados em '-dígitos', para separação opcional e explícita."""
    cultivar = next((c for c in columns if _fold(c) == "cultivar"), None)
    if not cultivar or not rows:
        return None
    if any(_fold(c) == "planta" for c in columns):
        return None
    parsed = [re.fullmatch(r"(.+)-(\d+)", _clean(r.get(cultivar))) for r in rows]
    if not all(parsed):
        return None
    counts = Counter(m[1].strip() for m in parsed if m)
    if sum(v >= 2 for v in counts.values()) < 2:
        return None
    identifier, n = "Planta", 2
    while identifier in columns:
        identifier = f"Planta (original {n})"
        n += 1
    samples = []
    seen = set()
    for m in parsed:
        full_val, prefix = m[0], m[1].strip()
        if full_val not in seen:
            seen.add(full_val)
            samples.append((full_val, prefix))
        if len(samples) >= 4:
            break
    return {
        "column": cultivar,
        "targetIdColumn": identifier,
        "groups": dict(counts),
        "samples": samples,
    }


def split_identifier_suffix(dataset, column, id_col="Planta"):
    """Separa explicitamente identificadores '<prefixo>-<número>' em uma coluna de unidade e no prefixo do tratamento."""
    result = deepcopy(dataset)
    columns, rows = result["columns"], result["rows"]
    if column not in columns:
        raise ValueError(f'A coluna "{column}" não existe na tabela.')
    parsed = [re.fullmatch(r"(.+)-(\d+)", _clean(r.get(column))) for r in rows]
    if not rows or not all(parsed):
        raise ValueError(f'Nem todos os registros de "{column}" seguem o padrão "Nome-Número".')
    identifier = _clean(id_col) or "Planta"
    base_id = identifier
    n = 2
    while identifier in columns:
        identifier = f"{base_id} (original {n})"
        n += 1
    if len(columns) + 1 > MAX_COLS or len(rows) * (len(columns) + 1) > MAX_CELLS:
        raise ValueError("A separação excede o limite de colunas ou células.")
    columns.insert(columns.index(column), identifier)
    for row, match in zip(rows, parsed):
        row[identifier], row[column] = _clean(row[column]), match[1].strip()
    meta = result.setdefault("meta", {})
    meta.setdefault("columnRoles", {})[identifier] = "unit"
    meta["columnRoles"][column] = "treatment"
    meta["idColumn"] = identifier
    meta["defaultTreatment"] = column
    meta["requiresUnitConfirmation"] = True
    notes = list(result.get("notes", []))
    notes.append(f"Separação explícita aplicada: identificadores originais preservados em “{identifier}”; “{column}” contém os nomes antes do sufixo numérico.")
    result["notes"] = list(dict.fromkeys(notes))
    meta["notes"] = list(dict.fromkeys(meta.get("notes", []) + result["notes"]))
    return result


def prepare_imported_dataset(data, *, split_cultivar_suffix: bool = False, raw_rows=None):
    """Prepara qualquer tabela importada sem supor cabeçalhos específicos do café e sem separar cultivares por padrão."""
    if not isinstance(data, dict) or not isinstance(data.get("columns"), list) or not isinstance(data.get("rows"), list):
        raise ValueError("A tabela importada não possui colunas e linhas válidas.")
    raw_rows_in = raw_rows if raw_rows is not None else data.get("rawRows")
    result = {k: deepcopy(v) for k, v in data.items() if k != "rawRows"}
    columns, rows = result["columns"], result["rows"]
    _check_table_limits(columns, rows)
    meta = result.setdefault("meta", {})
    notes = list(result.get("notes", []))

    # 1. Detecta grupos de leituras R1..Rn de forma independente da cultura
    detected_groups = _detect_reading_groups(columns, rows)
    derived = meta.setdefault("derivedGroups", {})
    reading_groups = meta.setdefault("readingGroups", {})
    added = []
    for base, reading_cols in detected_groups.items():
        candidates = {_fold(f"{base} {suffix}") for suffix in ("medio", "media", "medios", "medias")}
        existing_match = next((c for c in columns if _fold(c) in candidates), None)
        if existing_match is not None and (existing_match in derived or _column_matches_reading_mean(rows, existing_match, reading_cols)):
            output = existing_match
        else:
            output = f"{base} médio"
            n = 2
            while output in columns and output not in derived:
                output = f"{base} médio (calculado)" if n == 2 else f"{base} médio (calculado {n})"
                n += 1
            if output not in columns:
                columns.append(output)
        derived[output] = reading_cols
        reading_groups.setdefault(output, {
            "columns": reading_cols,
            "meaning": "subsamples",
            "missingMode": "complete",
            "base": base,
        })
        added.append(output)
    _check_table_limits(columns, rows)
    if added:
        meta["requiresUnitConfirmation"] = True
        notes.append("Foram detectadas colunas repetidas (R1–Rn) e criadas médias descritivas por linha (exigindo todas as leituras válidas). Confirme o significado das leituras e a unidade experimental antes de inferir.")

    # 2. Preserva os nomes completos de cultivar/tratamento por padrão; separa o sufixo SOMENTE quando pedido explicitamente
    cultivar = next((c for c in columns if _fold(c) == "cultivar"), None)
    if cultivar:
        meta.setdefault("defaultTreatment", cultivar)
    if split_cultivar_suffix:
        pattern = detect_cultivar_suffix_pattern(columns, rows)
        if pattern:
            split_res = split_identifier_suffix(result, pattern["column"], pattern["targetIdColumn"])
            result = split_res
            columns, rows = result["columns"], result["rows"]
            meta = result["meta"]
            notes = list(result.get("notes", []))
            if raw_rows_in is not None:
                id_col = meta["idColumn"]
                col_c = pattern["column"]
                for r_raw, r_cur in zip(raw_rows_in, rows):
                    r_raw[id_col] = r_cur[id_col]
                    r_raw[col_c] = r_cur[col_c]

    # 3. Inspeciona as colunas de forma genérica para classificar IDs, datas, tratamentos, fatores e respostas
    profiles = _ensure_variable_defs(columns, rows, meta)
    roles = meta.get("columnRoles", {})
    skip_derived = set(meta.get("derivedGroups", {})) | set(meta.get("derivedConversions", {}))
    _normalize_columns_by_role(columns, rows, roles, raw_rows=raw_rows_in, skip_cols=skip_derived)

    for role, target in (
        ("treatment", "defaultTreatment"),
        ("block", "defaultBlock"),
        ("factorA", "defaultFactorA"),
        ("factorB", "defaultFactorB"),
        ("row", "defaultRow"),
        ("column", "defaultColumn"),
        ("date", "defaultDate"),
        ("unit", "idColumn"),
    ):
        found = next((c for c in columns if roles.get(c) == role), None)
        if found:
            meta.setdefault(target, found)

    if not meta.get("defaultResponse"):
        first_added = added[0] if added else None
        first_response = next((c for c in columns if roles.get(c) == "response" and any(_is_number(numeric_value(r.get(c))) for r in rows)), None)
        if first_added or first_response:
            meta["defaultResponse"] = first_added or first_response

    # 4. Diagnósticos genéricos de qualidade dos dados para conferência (nunca alteram os dados)
    for prof in profiles:
        if prof["issues"] and prof["suggestedRole"] in ("response", "reading", "unit", "treatment"):
            notes.append(f'Conferir coluna "{prof["name"]}": ' + "; ".join(prof["issues"]) + ".")

    date_col = meta.get("defaultDate")
    treat_col = meta.get("defaultTreatment")
    if date_col and treat_col and date_col in columns and treat_col in columns:
        date_groups = defaultdict(set)
        all_treats = {_clean(r.get(treat_col)) for r in rows if _clean(r.get(treat_col))}
        for r in rows:
            dt = _clean(r.get(date_col))
            tr = _clean(r.get(treat_col))
            if dt and tr:
                date_groups[dt].add(tr)
        if len(date_groups) >= 2 and all_treats and any(g != all_treats for g in date_groups.values()):
            notes.append(f'Atenção: há {len(date_groups)} datas na coluna "{date_col}" e os grupos de "{treat_col}" não estão distribuídos igualmente entre as datas.')

    # 5. Anotações específicas do café SOMENTE se a tabela importada for de fato o conjunto de dados do café
    if _is_coffee_signature(columns, rows, cultivar):
        meta.setdefault("flaggedCells", []).append(
            {"rowMatch": {"Planta": "Arara-2"}, "column": "Clorofila R3", "value": 44, "reason": "Clorofila R3 de Arara-2 contém 44; confira no registro original."}
        )
        notes.extend(_coffee_metadata_notes())

    result["notes"] = list(dict.fromkeys(notes))
    if notes:
        meta["notes"] = list(dict.fromkeys(meta.get("notes", []) + notes))
    return recompute_derived(result)


def _derived_execution_order(columns, meta):
    """Valida as dependências de derivedGroups e derivedConversions e devolve a ordem topológica de cálculo."""
    columns_present = set(columns)
    groups = meta.get("derivedGroups", {})
    reading_groups = meta.get("readingGroups", {})
    conversions = meta.get("derivedConversions", {})
    if not isinstance(groups, dict):
        raise ValueError("As colunas derivadas do projeto apontam para campos inválidos.")
    if not isinstance(reading_groups, dict):
        raise ValueError("A configuração dos grupos de leitura deve ser um objeto JSON.")
    if not isinstance(conversions, dict):
        raise ValueError("As conversões derivadas do projeto devem ser um objeto JSON.")

    overlap = set(groups) & set(conversions)
    if overlap:
        raise ValueError(f'Coluna derivada em conflito entre grupo de leituras e conversão: {", ".join(sorted(overlap))}.')

    deps: dict[str, list[str]] = {}
    kinds: dict[str, str] = {}
    for output, cols in groups.items():
        if not isinstance(output, str) or output not in columns_present:
            raise ValueError("As colunas derivadas do projeto apontam para campos inválidos.")
        if not isinstance(cols, list) or len(cols) < 2 or any(not isinstance(c, str) or c not in columns_present for c in cols) or len(set(cols)) != len(cols):
            raise ValueError(f'O grupo de leituras "{output}" deve referenciar pelo menos duas colunas válidas e distintas.')
        if output in cols or (set(cols) & set(groups)):
            raise ValueError("As médias derivadas devem usar leituras originais, sem autorreferências ou referências a outras médias.")
        cfg = reading_groups.get(output, {})
        if not isinstance(cfg, dict):
            raise ValueError(f'A configuração do grupo de leituras "{output}" deve ser um objeto JSON.')
        missing_mode = cfg.get("missingMode", "complete")
        if missing_mode not in MISSING_READING_MODES:
            raise ValueError(f'Modo de valores ausentes inválido para "{output}": {missing_mode}.')
        deps[output] = list(cols)
        kinds[output] = "group"

    for output, conv in conversions.items():
        if not isinstance(output, str) or output not in columns_present:
            raise ValueError(f'A conversão derivada "{output}" não corresponde a uma coluna da tabela.')
        if not isinstance(conv, dict):
            raise ValueError(f'A conversão derivada "{output}" deve ser um objeto de configuração válido.')
        source = conv.get("source")
        factor = conv.get("factor")
        if not isinstance(source, str) or source not in columns_present:
            raise ValueError(f'A conversão derivada "{output}" aponta para uma coluna de origem inexistente.')
        if source == output:
            raise ValueError(f'A conversão derivada "{output}" possui autorreferência (origem igual ao destino).')
        if not _is_number(factor) or float(factor) == 0.0:
            raise ValueError(f'A conversão derivada "{output}" precisa de um fator numérico finito e diferente de zero.')
        if "formula" in conv and not isinstance(conv["formula"], str):
            raise ValueError(f'A fórmula da conversão "{output}" deve ser texto.')
        deps[output] = [source]
        kinds[output] = "conversion"

    # Ordenação topológica com detecção de ciclos (0=não visitado, 1=visitando, 2=concluído)
    state: dict[str, int] = {}
    order: list[tuple[str, str]] = []

    def visit(node: str, trail: list[str]) -> None:
        st = state.get(node, 0)
        if st == 2:
            return
        if st == 1:
            cycle_start = trail.index(node)
            cycle = " -> ".join(trail[cycle_start:] + [node])
            raise ValueError(f"Dependência circular detectada nas colunas calculadas ({cycle}).")
        state[node] = 1
        trail.append(node)
        for dep in deps.get(node, ()):
            if dep in deps:
                visit(dep, trail)
        trail.pop()
        state[node] = 2
        order.append((kinds[node], node))

    for node in deps:
        if state.get(node, 0) == 0:
            visit(node, [])
    return order


def recompute_derived(dataset):
    """Recalcula as médias por linha registradas e as conversões de unidade explícitas, de forma atômica e na ordem de dependência."""
    meta = dataset.get("meta", {})
    if not isinstance(meta, dict):
        raise ValueError("Os metadados do dataset devem ser um objeto.")
    groups = meta.get("derivedGroups", {})
    reading_groups = meta.get("readingGroups", {})
    conversions = meta.get("derivedConversions", {})
    columns_list = dataset.get("columns", [])
    rows = dataset.get("rows", [])
    order = _derived_execution_order(columns_list, meta)
    if not order:
        return dataset

    staged: dict[str, list[Any]] = {}
    n_rows = len(rows)

    def read_cell(col: str, row_idx: int):
        if col in staged:
            return staged[col][row_idx]
        return numeric_value(rows[row_idx].get(col))

    for kind, output in order:
        col_values: list[Any] = [""] * n_rows
        if kind == "group":
            in_cols = groups[output]
            cfg = reading_groups.get(output, {})
            missing_mode = cfg.get("missingMode", "complete")
            for idx in range(n_rows):
                values = [read_cell(c, idx) for c in in_cols]
                if missing_mode == "available":
                    valid = [float(v) for v in values if _is_number(v)]
                    if valid:
                        res = math.fsum(valid) / len(valid)
                        if not math.isfinite(res):
                            raise ValueError(f'O cálculo da média "{output}" (registro {idx + 1}) produziu valor fora do limite numérico finito.')
                        col_values[idx] = res
                else:
                    if all(_is_number(v) for v in values):
                        res = math.fsum(float(v) for v in values) / len(values)
                        if not math.isfinite(res):
                            raise ValueError(f'O cálculo da média "{output}" (registro {idx + 1}) produziu valor fora do limite numérico finito.')
                        col_values[idx] = res
        else:
            conv = conversions[output]
            source = conv["source"]
            factor = float(conv["factor"])
            for idx in range(n_rows):
                val = read_cell(source, idx)
                if _is_number(val):
                    prod = float(val) * factor
                    if not math.isfinite(prod):
                        raise ValueError(f'A conversão da coluna "{output}" (registro {idx + 1}) produziu um resultado fora do limite numérico finito.')
                    col_values[idx] = prod
        staged[output] = col_values

    for output, col_values in staged.items():
        for idx, row in enumerate(rows):
            row[output] = col_values[idx]
    return dataset


def _labels(values, label):
    if not isinstance(values, (list, tuple)) or not 2 <= len(values) <= 60:
        raise ValueError(f"{label}: informe entre 2 e 60 níveis.")
    output = [_clean(v) for v in values]
    if any(not v for v in output) or len(set(output)) != len(output):
        raise ValueError(f"{label}: use nomes preenchidos e sem repetições.")
    return output


def _count(value, label):
    try:
        n = int(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{label}: informe um inteiro entre 2 e 100.") from None
    if isinstance(value, bool) or str(n) != str(value).strip() or not 2 <= n <= 100:
        raise ValueError(f"{label}: informe um inteiro entre 2 e 100.")
    return n


def generate_plan(config):
    design = config.get("design", "dic")
    rng = random.Random(str(config.get("seed", "2026")))
    if "treatmentLabel" in config and not _clean(config.get("treatmentLabel")):
        raise ValueError("Informe um rótulo preenchido para a coluna de tratamentos.")
    if "responseLabel" in config and not _clean(config.get("responseLabel")):
        raise ValueError("Informe um rótulo preenchido para a variável resposta.")
    if "factorALabel" in config and not _clean(config.get("factorALabel")):
        raise ValueError("Informe um rótulo preenchido para o Fator A.")
    if "factorBLabel" in config and not _clean(config.get("factorBLabel")):
        raise ValueError("Informe um rótulo preenchido para o Fator B.")
    treatment_col = _clean(config.get("treatmentLabel")) or "Tratamento"
    response_col = _clean(config.get("responseLabel")) or "Resposta"
    factor_a_col = _clean(config.get("factorALabel")) or "Fator A"
    factor_b_col = _clean(config.get("factorBLabel")) or "Fator B"
    plan = []
    if design in {"dic", "dbc", "dql"}:
        reserved = {"Parcela", "Repetição" if design == "dic" else "Bloco"} if design != "dql" else {"Parcela", "Linha", "Coluna"}
        if treatment_col in reserved:
            raise ValueError(f'O nome "{treatment_col}" é reservado para estrutura do delineamento ({", ".join(sorted(reserved))}).')
        if response_col in reserved:
            raise ValueError(f'O nome "{response_col}" é reservado para estrutura do delineamento ({", ".join(sorted(reserved))}).')
        if treatment_col == response_col:
            raise ValueError("O rótulo do tratamento e o nome da variável resposta devem ser diferentes.")
        treatments = _labels(config.get("treatments"), "Tratamentos")
        if design == "dic":
            reps = _count(config.get("repetitions", 4), "Repetições")
            plan = [{treatment_col: treatment, "Repetição": rep + 1} for treatment in treatments for rep in range(reps)]
            rng.shuffle(plan)
        elif design == "dbc":
            blocks = _count(config.get("blocks", 4), "Blocos")
            for block in range(1, blocks + 1):
                shuffled = rng.sample(treatments, len(treatments))
                plan.extend({"Bloco": f"B{block}", treatment_col: treatment} for treatment in shuffled)
        else:
            n = len(treatments)
            if n < 3:
                raise ValueError("Quadrado latino: use pelo menos 3 tratamentos para obter graus de liberdade do resíduo.")
            tr, rr, cc = rng.sample(treatments, n), rng.sample(range(n), n), rng.sample(range(n), n)
            plan = [{"Linha": row + 1, "Coluna": col + 1, treatment_col: tr[(rr[row] + cc[col]) % n]} for row in range(n) for col in range(n)]
    elif design in {"factorial", "split"}:
        reserved = {"Parcela", "Tratamento", "Bloco"} if (design == "split" or config.get("factorialBlocks")) else {"Parcela", "Tratamento", "Repetição"}
        if design == "split":
            reserved |= {"Parcela principal", "Subparcela"}
        for lbl_name in (factor_a_col, factor_b_col, response_col):
            if lbl_name in reserved:
                raise ValueError(f'O nome "{lbl_name}" é reservado para estrutura do delineamento ({", ".join(sorted(reserved))}).')
        if len({factor_a_col, factor_b_col, response_col}) != 3:
            raise ValueError("Fator A, Fator B e variável resposta devem ter nomes distintos.")
        levels_a = _labels(config.get("levelsA"), "Fator A")
        levels_b = _labels(config.get("levelsB"), "Fator B")
        blocks = _count(config.get("blocks", 4), "Blocos") if design == "split" or config.get("factorialBlocks") else _count(config.get("repetitions", 4), "Repetições")
        if len(levels_a) * len(levels_b) * blocks > MAX_ROWS:
            raise ValueError("O plano ultrapassa 10.000 parcelas. Reduza níveis ou repetições.")
        combos = [{factor_a_col: a, factor_b_col: b, "Tratamento": f"{a} × {b}"} for a in levels_a for b in levels_b]
        if design == "factorial":
            if config.get("factorialBlocks"):
                for block in range(1, blocks + 1):
                    shuffled = rng.sample(combos, len(combos))
                    plan.extend({"Bloco": f"B{block}", **combo} for combo in shuffled)
            else:
                plan = [{**combo, "Repetição": rep + 1} for combo in combos for rep in range(blocks)]
                rng.shuffle(plan)
        else:
            for block in range(1, blocks + 1):
                for main, a in enumerate(rng.sample(levels_a, len(levels_a)), 1):
                    for sub, b in enumerate(rng.sample(levels_b, len(levels_b)), 1):
                        plan.append({"Bloco": f"B{block}", "Parcela principal": f"B{block}-P{main}", "Subparcela": sub, factor_a_col: a, factor_b_col: b, "Tratamento": f"{a} × {b}"})
    else:
        raise ValueError("Escolha um delineamento válido.")
    rows_out = [{"Parcela": i + 1, **row, response_col: ""} for i, row in enumerate(plan)]
    if rows_out:
        _check_table_limits(list(rows_out[0]), rows_out)
    return rows_out


def demo_dataset(design="dbc"):
    rng = random.Random(f"demo-{design}")
    plan = generate_plan({
        "design": design,
        "treatments": ["Cultivar A", "Cultivar B", "Cultivar C"],
        "blocks": 4,
        "repetitions": 4,
        "levelsA": ["Dose 0", "Dose 80", "Dose 160"],
        "levelsB": ["Sem irrigação", "Com irrigação"],
        "seed": "agrostat-exemplo",
        "factorialBlocks": True,
    })
    rows = []
    for row in plan:
        t = ["Cultivar A", "Cultivar B", "Cultivar C"].index(row["Tratamento"]) if row["Tratamento"] in ["Cultivar A", "Cultivar B", "Cultivar C"] else 0
        a = ["Dose 0", "Dose 80", "Dose 160"].index(row["Fator A"]) if "Fator A" in row else 0
        b = ["Sem irrigação", "Com irrigação"].index(row["Fator B"]) if "Fator B" in row else 0
        block = int(row.get("Bloco", "B1")[1:])
        y = 5200 + t * 420 + a * 360 + b * 600 + a * b * 140 + block * 45 + row.get("Linha", 1) * 30 - row.get("Coluna", 1) * 18 + (rng.random() - .5) * 600
        rows.append({key: value for key, value in row.items() if key != "Resposta"} | {"Produtividade (kg/ha)": round(y)})
    cols = list(rows[0])
    meta = {
        "demonstration": True,
        "requiresUnitConfirmation": False,
        "idColumn": "Parcela",
        "defaultTreatment": "Tratamento",
        "defaultResponse": "Produtividade (kg/ha)",
        "design": design,
        "notes": [
            "Dados sintéticos demonstrativos para explorar os recursos. Não representam um ensaio real.",
            "Cada linha do exemplo representa uma unidade experimental independente no modelo selecionado.",
        ],
    }
    for col_name, meta_key in (
        ("Bloco", "defaultBlock"),
        ("Fator A", "defaultFactorA"),
        ("Fator B", "defaultFactorB"),
        ("Linha", "defaultRow"),
        ("Coluna", "defaultColumn"),
    ):
        if col_name in cols:
            meta[meta_key] = col_name
    ds = {
        "id": f"milho-demo-{design}",
        "name": f"Milho demonstrativo · {design.upper()}",
        "crop": "Milho",
        "location": "Área experimental demonstrativa",
        "period": "Safra demonstrativa",
        "objective": f"Exemplo simulado de ensaio de milho em {design.upper()}.",
        "experimentalUnit": "Parcela de campo (simulada)",
        "columns": cols,
        "rows": rows,
        "meta": meta,
    }
    _ensure_variable_defs(ds["columns"], ds["rows"], ds["meta"])
    return ds


DEMO_PRESETS = [
    ("soja-dbc", "Soja · DBC (Manejos fitossanitários)"),
    ("feijao-fatorial", "Feijão · Fatorial A × B (Inoculação × Adubação N)"),
    ("alface-dic", "Alface / Hortaliças · DIC (Substratos)"),
    ("braquiaria-split", "Braquiária / Pastagens · Parcelas subdivididas"),
    ("eucalipto-dql", "Eucalipto / Florestal · Quadrado latino"),
]


def crop_demo_dataset(preset="soja-dbc"):
    """Simulated multi-crop demonstration datasets clearly flagged as synthetic."""
    rng = random.Random(f"preset-{preset}")
    if preset == "soja-dbc":
        plan = generate_plan({"design": "dbc", "treatments": ["Manejo Padrão", "Manejo Biológico", "Manejo Integrado", "Testemunha"], "treatmentLabel": "Manejo", "blocks": 4, "seed": "soja-2026"})
        rows = []
        eff = {"Testemunha": 0, "Manejo Padrão": 480, "Manejo Biológico": 410, "Manejo Integrado": 790}
        for r in plan:
            bl = int(r["Bloco"][1:])
            prod = 3450 + eff[r["Manejo"]] + bl * 55 + (rng.random() - .5) * 290
            alt = 78 + eff[r["Manejo"]] * 0.012 + bl * 0.6 + (rng.random() - .5) * 4.5
            rows.append({k: v for k, v in r.items() if k != "Resposta"} | {"Produtividade (kg/ha)": round(prod, 1), "Altura de planta (cm)": round(alt, 1)})
        meta = {"design": "dbc", "defaultTreatment": "Manejo", "defaultBlock": "Bloco", "defaultResponse": "Produtividade (kg/ha)", "idColumn": "Parcela"}
        info = ("Soja demonstrativa · DBC", "Soja", "Talhão demonstrativo", "Safra 2025/2026", "Comparar sistemas de manejo na produtividade e porte da soja.", "Parcela de 5 linhas × 6 m")
    elif preset == "feijao-fatorial":
        plan = generate_plan({"design": "factorial", "levelsA": ["Sem inoculante", "Com Rhizobium"], "levelsB": ["0 kg/ha N", "40 kg/ha N", "80 kg/ha N"], "factorALabel": "Inoculação", "factorBLabel": "Dose de N", "blocks": 4, "factorialBlocks": True, "seed": "feijao-2026"})
        rows = []
        for r in plan:
            a = 1 if r["Inoculação"] == "Com Rhizobium" else 0
            b = ["0 kg/ha N", "40 kg/ha N", "80 kg/ha N"].index(r["Dose de N"])
            bl = int(r["Bloco"][1:])
            prod = 1850 + a * 340 + b * 290 - a * b * 110 + bl * 40 + (rng.random() - .5) * 240
            m100 = 24.5 + a * 1.1 + b * 0.9 + (rng.random() - .5) * 1.4
            rows.append({k: v for k, v in r.items() if k != "Resposta"} | {"Produtividade (kg/ha)": round(prod, 1), "Massa de 100 grãos (g)": round(m100, 2)})
        meta = {"design": "factorial", "factorialBlocks": True, "defaultFactorA": "Inoculação", "defaultFactorB": "Dose de N", "defaultBlock": "Bloco", "defaultTreatment": "Tratamento", "defaultResponse": "Produtividade (kg/ha)", "idColumn": "Parcela"}
        info = ("Feijão demonstrativo · Fatorial A × B", "Feijão", "Campo demonstrativo", "Safra das águas", "Avaliar interação entre inoculação e doses de nitrogênio.", "Parcela útil de 4 m²")
    elif preset == "alface-dic":
        plan = generate_plan({"design": "dic", "treatments": ["Solo convencional", "Fibra de coco", "Composto orgânico", "Substrato misto"], "treatmentLabel": "Substrato", "repetitions": 5, "seed": "alface-2026"})
        rows = []
        eff = {"Solo convencional": 0, "Fibra de coco": 38, "Composto orgânico": 54, "Substrato misto": 72}
        for r in plan:
            mf = 215 + eff[r["Substrato"]] + (rng.random() - .5) * 32
            folhas = round(18 + eff[r["Substrato"]] * 0.08 + (rng.random() - .5) * 3)
            rows.append({k: v for k, v in r.items() if k != "Resposta"} | {"Massa fresca (g/planta)": round(mf, 1), "Número de folhas": int(folhas)})
        meta = {"design": "dic", "defaultTreatment": "Substrato", "defaultResponse": "Massa fresca (g/planta)", "idColumn": "Parcela"}
        info = ("Alface demonstrativa · DIC", "Hortaliças", "Casa de vegetação demonstrativa", "Outono 2026", "Avaliar substratos no acúmulo de massa fresca e número de folhas.", "Vaso individual com 1 planta")
    elif preset == "braquiaria-split":
        plan = generate_plan({"design": "split", "levelsA": ["15 cm", "25 cm", "35 cm"], "levelsB": ["Sem N", "100 kg/ha N"], "factorALabel": "Altura de resíduo", "factorBLabel": "Adubação N", "blocks": 4, "seed": "pastagem-2026"})
        rows = []
        for r in plan:
            a = ["15 cm", "25 cm", "35 cm"].index(r["Altura de resíduo"])
            b = 1 if r["Adubação N"] == "100 kg/ha N" else 0
            bl = int(r["Bloco"][1:])
            ms = 3900 + (1 - abs(a - 1)) * 620 + b * 950 + a * b * 180 + bl * 90 + (rng.random() - .5) * 380
            rows.append({k: v for k, v in r.items() if k != "Resposta"} | {"Massa seca (kg/ha)": round(ms, 1)})
        meta = {"design": "split", "defaultFactorA": "Altura de resíduo", "defaultFactorB": "Adubação N", "defaultBlock": "Bloco", "defaultTreatment": "Tratamento", "defaultResponse": "Massa seca (kg/ha)", "idColumn": "Parcela"}
        info = ("Braquiária demonstrativa · Parcelas subdivididas", "Pastagens", "Piquetes demonstrativos", "Período das águas", "Avaliar altura de manejo e adubação nitrogenada na massa seca.", "Subparcela de 12 m²")
    else:
        plan = generate_plan({"design": "dql", "treatments": ["Clone E1", "Clone E2", "Clone E3", "Clone E4"], "treatmentLabel": "Clone", "seed": "eucalipto-2026"})
        rows = []
        eff = {"Clone E1": 0, "Clone E2": 1.6, "Clone E3": 2.4, "Clone E4": 0.9}
        for r in plan:
            dap = 13.4 + eff[r["Clone"]] + r["Linha"] * 0.25 - r["Coluna"] * 0.18 + (rng.random() - .5) * 0.8
            alt = 16.5 + eff[r["Clone"]] * 1.1 + r["Linha"] * 0.3 + (rng.random() - .5) * 1.0
            rows.append({k: v for k, v in r.items() if k != "Resposta"} | {"DAP (cm)": round(dap, 2), "Altura total (m)": round(alt, 2)})
        meta = {"design": "dql", "defaultTreatment": "Clone", "defaultRow": "Linha", "defaultColumn": "Coluna", "defaultResponse": "DAP (cm)", "idColumn": "Parcela"}
        info = ("Eucalipto demonstrativo · Quadrado latino", "Espécies florestais", "Talhão florestal demonstrativo", "Ano 3", "Comparar clones florestais controlando dois gradientes de solo.", "Parcela de 16 árvores úteis")

    name, crop, location, period, objective, exp_unit = info
    ds = {
        "id": f"demo-{preset}",
        "name": name,
        "crop": crop,
        "location": location,
        "period": period,
        "objective": objective,
        "observations": "Exemplo demonstrativo com dados simulados.",
        "experimentalUnit": exp_unit,
        "columns": list(rows[0]),
        "rows": rows,
        "meta": {
            **meta,
            "demonstration": True,
            "requiresUnitConfirmation": False,
            "notes": [
                "Dados sintéticos demonstrativos para explorar o aplicativo. Não representam um ensaio real.",
                "Cada linha do exemplo representa uma unidade experimental independente no modelo selecionado.",
            ],
        },
    }
    _ensure_variable_defs(ds["columns"], ds["rows"], ds["meta"])
    return ds


def create_blank_experiment(name, crop, treatment_label="Tratamento", treatments=None, response_label="Produtividade (kg/ha)", design="dic", location="", period="", objective="", observations="", experimental_unit=""):
    """Cria um experimento inicial editável para qualquer cultura informada pelo usuário."""
    name_clean = _clean(name)
    crop_clean = _clean(crop)
    if not name_clean:
        raise ValueError("Informe o nome do experimento.")
    if not crop_clean:
        raise ValueError("Informe a cultura ou espécie do experimento.")
    treatment_label = _clean(treatment_label)
    response_label = _clean(response_label)
    if not treatment_label:
        raise ValueError("Informe o nome da coluna de tratamentos.")
    if not response_label:
        raise ValueError("Informe o nome da variável resposta.")
    if treatment_label == response_label:
        raise ValueError("O rótulo dos tratamentos e o nome da variável resposta devem ser diferentes.")
    reserved = {"Parcela", "Bloco"} if design == "dbc" else {"Parcela", "Repetição"}
    if treatment_label in reserved:
        raise ValueError(f'O nome "{treatment_label}" é reservado para a estrutura do experimento ({", ".join(sorted(reserved))}).')
    if response_label in reserved:
        raise ValueError(f'O nome "{response_label}" é reservado para a estrutura do experimento ({", ".join(sorted(reserved))}).')
    treatments = _labels(["Testemunha", "Tratamento 1", "Tratamento 2"] if treatments is None else treatments, "Tratamentos")
    if design == "dbc":
        columns = ["Parcela", "Bloco", treatment_label, response_label]
        rows = [{"Parcela": i * len(treatments) + j + 1, "Bloco": f"B{i + 1}", treatment_label: tr, response_label: ""}
                for i in range(3) for j, tr in enumerate(treatments)]
    else:
        columns = ["Parcela", treatment_label, "Repetição", response_label]
        rows = [{"Parcela": i * 3 + j + 1, treatment_label: tr, "Repetição": j + 1, response_label: ""}
                for i, tr in enumerate(treatments) for j in range(3)]
    _check_table_limits(columns, rows)
    ds = {
        "id": "exp-" + datetime.now().strftime("%Y%m%d%H%M%S"),
        "name": name_clean,
        "crop": crop_clean,
        "location": _clean(location),
        "period": _clean(period),
        "objective": _clean(objective),
        "observations": _clean(observations),
        "experimentalUnit": _clean(experimental_unit),
        "columns": columns,
        "rows": rows,
        "meta": {
            "demonstration": False,
            "requiresUnitConfirmation": True,
            "idColumn": "Parcela",
            "defaultTreatment": treatment_label,
            "defaultBlock": "Bloco" if "Bloco" in columns else "",
            "defaultResponse": response_label,
            "design": design if design in DESIGNS else "dic",
            "notes": [f'Preencha os valores medidos na coluna "{response_label}" na aba Dados antes de executar a ANOVA.'],
        },
    }
    return _validate_dataset(ds)


def to_csv(rows, columns=None):
    if not isinstance(rows, list):
        raise ValueError("Não há linhas válidas para exportar.")
    columns = columns or list(dict.fromkeys(key for row in rows for key in row))
    def cell(value):
        if _is_number(value):
            return str(value).replace(".", ",")
        text = "" if value is None else str(value).lstrip("\ufeff")
        if re.match(r"^[\s\x00-\x1f]*[=+@-]", text) and not re.fullmatch(r"[+-]?(?:\d+(?:[.,]\d+)?|[.,]\d+)(?:[eE][+-]?\d+)?", text.strip()):
            text = "'" + text
        return text
    output = io.StringIO(newline="")
    output.write("\ufeff")
    writer = csv.writer(output, delimiter=";", lineterminator="\r\n")
    writer.writerow([cell(c) for c in columns])
    writer.writerows([[cell(row.get(c, "")) for c in columns] for row in rows])
    return output.getvalue()


def write_csv(path, rows, columns=None):
    Path(path).write_text(to_csv(rows, columns), encoding="utf-8", newline="")


def _safe_json(value, depth=0):
    if depth > 25:
        raise ValueError("O projeto contém estruturas profundas demais.")
    if value is None or isinstance(value, (str, bool)):
        return
    if _is_number(value):
        return
    if isinstance(value, list):
        for item in value:
            _safe_json(item, depth + 1)
        return
    if isinstance(value, dict) and all(isinstance(k, str) for k in value):
        for item in value.values():
            _safe_json(item, depth + 1)
        return
    raise ValueError("O projeto contém valores inválidos, números não finitos ou objetos não JSON.")


def _validate_dataset(dataset):
    if not isinstance(dataset, dict):
        raise ValueError("O projeto precisa conter um dataset válido.")
    columns, rows = dataset.get("columns"), dataset.get("rows")
    if not isinstance(columns, list) or not columns or len(columns) > MAX_COLS or any(not isinstance(c, str) or not c.strip() for c in columns) or len(set(columns)) != len(columns):
        raise ValueError("As colunas do projeto devem ter nomes únicos e preenchidos, até 150 colunas.")
    if not isinstance(rows, list) or not rows or len(rows) > MAX_ROWS or len(rows) * len(columns) > MAX_CELLS:
        raise ValueError("O projeto deve conter de 1 a 10.000 linhas, até 500.000 células.")
    allowed = set(columns)
    isfinite = math.isfinite
    for row in rows:
        if not isinstance(row, dict) or not set(row).issubset(allowed):
            raise ValueError("Uma linha do projeto contém estrutura ou colunas desconhecidas.")
        for value in row.values():
            if value is None or isinstance(value, (str, bool)):
                continue
            if isinstance(value, (int, float)) and isfinite(value):
                continue
            raise ValueError("As células do projeto devem conter texto, números finitos, booleanos ou valores vazios.")
    for key in ("id", "name", "crop", "source", "location", "period", "objective", "observations", "experimentalUnit"):
        if key in dataset and not isinstance(dataset[key], str):
            raise ValueError(f"O campo {key} do dataset precisa ser texto.")
    dataset["name"] = dataset.get("name", "").strip() or "Experimento importado"
    dataset["crop"] = dataset.get("crop", "").strip() or "Cultura agrícola"
    meta = dataset.setdefault("meta", {})
    if not isinstance(meta, dict):
        raise ValueError("Os metadados do projeto devem ser um objeto JSON.")
    for key in ("requiresUnitConfirmation", "demonstration", "factorialBlocks"):
        if key in meta and not isinstance(meta[key], bool):
            raise ValueError(f"O metadado {key} deve ser verdadeiro ou falso.")
    if "design" in meta and meta["design"] != "":
        if not isinstance(meta["design"], str) or meta["design"] not in DESIGNS:
            raise ValueError("O delineamento registrado nos metadados do dataset é inválido.")
    if "notes" in meta and (not isinstance(meta["notes"], list) or any(not isinstance(n, str) for n in meta["notes"])):
        raise ValueError("As notas do projeto devem ser uma lista de textos.")
    if "notes" in dataset and (not isinstance(dataset["notes"], list) or any(not isinstance(n, str) for n in dataset["notes"])):
        raise ValueError("As notas do dataset devem ser uma lista de textos.")
    for ref_key in ("idColumn", "defaultResponse", "defaultTreatment", "defaultBlock", "defaultFactorA", "defaultFactorB", "defaultRow", "defaultColumn", "defaultDate"):
        if ref_key in meta:
            val = meta[ref_key]
            if not isinstance(val, str) or (val and val not in allowed):
                raise ValueError(f'O metadado "{ref_key}" não corresponde a uma coluna válida da tabela.')
    if "variables" in meta:
        if not isinstance(meta["variables"], dict):
            raise ValueError("As definições de variáveis do projeto devem ser um objeto JSON.")
        for k, v in meta["variables"].items():
            if k not in allowed or not isinstance(v, dict):
                raise ValueError("As variáveis definidas devem corresponder às colunas da tabela.")
            for txt_field in ("label", "unit", "description"):
                if txt_field in v and not isinstance(v[txt_field], str):
                    raise ValueError(f'O campo "{txt_field}" da variável "{k}" deve ser texto.')
            if "scaleType" in v and (not isinstance(v["scaleType"], str) or v["scaleType"] not in SCALE_TYPES):
                raise ValueError(f'O tipo de escala da variável "{k}" é inválido.')
    if "columnRoles" in meta:
        if not isinstance(meta["columnRoles"], dict):
            raise ValueError("O mapeamento de funções das colunas deve ser um objeto JSON.")
        for k, v in meta["columnRoles"].items():
            if k not in allowed or not isinstance(v, str) or v not in COLUMN_ROLES:
                raise ValueError("O mapeamento de funções das colunas deve usar apenas colunas e papéis válidos.")
    if "readingGroups" in meta:
        if not isinstance(meta["readingGroups"], dict):
            raise ValueError("A configuração dos grupos de leitura deve ser um objeto JSON.")
        for out_col, rcfg in meta["readingGroups"].items():
            if not isinstance(out_col, str) or not out_col.strip() or not isinstance(rcfg, dict):
                raise ValueError("Cada grupo de leitura deve possuir um nome e um objeto de configuração válidos.")
            cols_in = rcfg.get("columns")
            if not isinstance(cols_in, list) or len(cols_in) < 2 or any(not isinstance(c, str) or c not in allowed for c in cols_in) or len(set(cols_in)) != len(cols_in):
                raise ValueError(f'O grupo de leituras "{out_col}" deve listar ao menos duas colunas válidas e distintas.')
            if "meaning" in rcfg and (not isinstance(rcfg["meaning"], str) or rcfg["meaning"] not in READING_MEANINGS):
                raise ValueError(f'Significado inválido no grupo de leituras "{out_col}".')
            if "missingMode" in rcfg and (not isinstance(rcfg["missingMode"], str) or rcfg["missingMode"] not in MISSING_READING_MODES):
                raise ValueError(f'Modo de valores ausentes inválido no grupo de leituras "{out_col}".')
            if "base" in rcfg and not isinstance(rcfg["base"], str):
                raise ValueError(f'O nome base do grupo de leituras "{out_col}" deve ser texto.')
            if out_col in cols_in:
                raise ValueError(f'O grupo de leituras "{out_col}" não pode referenciar a si mesmo.')
            if rcfg.get("meaning", "subsamples") in {"subsamples", "technical"} and out_col not in allowed:
                raise ValueError(f'A coluna de saída "{out_col}" do grupo de leituras não existe na tabela.')
    if "conversions" in meta:
        if not isinstance(meta["conversions"], list):
            raise ValueError("O histórico de conversões deve ser uma lista.")
        for entry in meta["conversions"]:
            if not isinstance(entry, dict):
                raise ValueError("Cada registro do histórico de conversões deve ser um objeto JSON.")
            if not isinstance(entry.get("source"), str) or not isinstance(entry.get("target"), str):
                raise ValueError("Cada conversão registrada precisa indicar origem e destino em texto.")
            if "factor" in entry and (not _is_number(entry["factor"]) or float(entry["factor"]) == 0.0):
                raise ValueError("O fator de conversão registrado deve ser numérico finito e diferente de zero.")
            for tf in ("unit", "formula"):
                if tf in entry and not isinstance(entry[tf], str):
                    raise ValueError(f'O campo "{tf}" do histórico de conversões deve ser texto.')
    if "flaggedCells" in meta:
        if not isinstance(meta["flaggedCells"], list) or any(not isinstance(item, dict) for item in meta["flaggedCells"]):
            raise ValueError("As sinalizações de células devem ser uma lista de objetos JSON.")
    # Valida derivedGroups, derivedConversions, ausência de ciclos nas dependências e recálculo com valores finitos
    order = _derived_execution_order(columns, meta)
    if order:
        recompute_derived(deepcopy(dataset))
    _ensure_variable_defs(columns, rows, meta)
    return dataset


def _validate_experiment_entry(entry, index=0):
    if not isinstance(entry, dict):
        raise ValueError("Cada experimento do projeto deve ser um objeto JSON.")
    dataset = _validate_dataset(entry.get("dataset"))
    exp_id = entry.get("id") or dataset.get("id") or f"exp-{index + 1}"
    if not isinstance(exp_id, str) or not exp_id.strip():
        raise ValueError("Cada experimento precisa de um identificador em texto.")
    dataset.setdefault("id", exp_id)
    config = entry.setdefault("config", {})
    if not isinstance(config, dict):
        raise ValueError("A configuração do projeto deve ser um objeto JSON.")
    if "design" in config and (not isinstance(config["design"], str) or config["design"] not in set(DESIGNS) | {"descriptive", "observational"}):
        raise ValueError("O projeto possui um delineamento desconhecido.")
    for key in ("response", "treatment", "block", "factorA", "factorB", "row", "column", "date"):
        if key in config and (not isinstance(config[key], str) or (config[key] and config[key] not in dataset["columns"])):
            raise ValueError(f"O campo de análise {key} não corresponde a uma coluna da tabela.")
    if "factorialBlocks" in config and not isinstance(config["factorialBlocks"], bool):
        raise ValueError("A opção de blocos do fatorial deve ser verdadeira ou falsa.")
    if "aggregate" in config and not isinstance(config["aggregate"], bool):
        raise ValueError("A opção de agregar subamostras deve ser verdadeira ou falsa.")
    if "unit" in config and (not isinstance(config["unit"], str) or (config["unit"] and config["unit"] not in dataset["columns"])):
        raise ValueError("A identificação da unidade experimental deve estar vazia ou corresponder a uma coluna da tabela.")
    if "alpha" in config and (not _is_number(config["alpha"]) or not 0 < config["alpha"] < 1):
        raise ValueError("O nível de significância do projeto deve estar entre 0 e 1.")
    confirmed = entry.setdefault("confirmed", False)
    if not isinstance(confirmed, bool):
        raise ValueError("A confirmação da unidade experimental deve ser verdadeira ou falsa.")
    variable = entry.setdefault("variable", dataset.get("meta", {}).get("defaultResponse", dataset["columns"][0]))
    if not isinstance(variable, str) or (variable and variable not in dataset["columns"]):
        raise ValueError("A variável selecionada não existe na tabela do projeto.")
    entry["id"] = exp_id
    return entry


def _validate_project(project):
    if not isinstance(project, dict):
        raise ValueError("O projeto precisa ser um objeto JSON.")
    result = deepcopy(project)
    _safe_json(result)
    version = result.get("version", VERSION)
    if result.get("format", FORMAT) != FORMAT or type(version) is not int or version not in SUPPORTED_VERSIONS:
        raise ValueError("Formato ou versão de projeto não compatível com AgroStat Desktop.")

    if "experiments" in result:
        exps = result["experiments"]
        if not isinstance(exps, list) or not exps:
            raise ValueError("O projeto precisa conter ao menos um experimento válido.")
        validated = [_validate_experiment_entry(exp, i) for i, exp in enumerate(exps)]
        exp_ids = [exp["id"] for exp in validated]
        if len(set(exp_ids)) != len(exp_ids):
            raise ValueError("Os experimentos do projeto precisam ter identificadores únicos.")
        active_id = result.get("activeExperimentId")
        if active_id not in exp_ids:
            active_id = exp_ids[0]
        active = next(exp for exp in validated if exp["id"] == active_id)
        result["experiments"] = validated
        result["activeExperimentId"] = active_id
        # Espelha o experimento ativo no nível superior para manter compatibilidade com a versão 1
        result["dataset"] = active["dataset"]
        result["config"] = active["config"]
        result["confirmed"] = active["confirmed"]
        result["variable"] = active["variable"]
    else:
        # Migra projeto da versão 1 (um experimento) para o esquema da versão 2 (vários experimentos)
        single = _validate_experiment_entry({
            "id": (result.get("dataset") or {}).get("id") or "exp-1" if isinstance(result.get("dataset"), dict) else "exp-1",
            "dataset": result.get("dataset"),
            "config": result.get("config", {}),
            "confirmed": result.get("confirmed", False),
            "variable": result.get("variable") if "variable" in result else (result.get("dataset") or {}).get("meta", {}).get("defaultResponse", ((result.get("dataset") or {}).get("columns") or [""])[0]) if isinstance(result.get("dataset"), dict) else "",
        }, 0)
        result["experiments"] = [single]
        result["activeExperimentId"] = single["id"]
        result["dataset"] = single["dataset"]
        result["config"] = single["config"]
        result["confirmed"] = single["confirmed"]
        result["variable"] = single["variable"]

    result["format"], result["version"] = FORMAT, VERSION
    return result


def save_project(path, project):
    """Valida e substitui de forma atômica um projeto JSON, preservando os dados existentes em caso de erro."""
    result = _validate_project(project)
    text = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2)
    if len(text.encode("utf-8")) > 30 * 1024 * 1024:
        raise ValueError("O projeto excede o limite de 30 MB.")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".agrostat_", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        for attempt in range(4):
            try:
                os.replace(temporary, path)
                break
            except PermissionError:
                if attempt == 3:
                    raise
                time.sleep(0.02 * (attempt + 1))
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    return result


def _unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"O arquivo contém uma chave JSON repetida: {key}.")
        obj[key] = value
    return obj


def _invalid_constant(value):
    raise ValueError(f"O arquivo contém um número inválido: {value}.")


def load_project(path):
    path = Path(path)
    if path.stat().st_size > 30 * 1024 * 1024:
        raise ValueError("O projeto excede o limite de 30 MB.")
    try:
        project = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique_object, parse_constant=_invalid_constant)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("O arquivo não contém um projeto JSON válido.") from exc
    return _validate_project(project)

# =============================================================================
# 5. MOTOR DE ESTATÍSTICA EXPERIMENTAL
# =============================================================================

_NUMBER = re.compile(r"^[+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:[eE][+-]?\d+)?$")
_DESIGNS = {"dic", "dbc", "factorial", "dql", "split"}
_LABELS = {"response": "variável resposta", "treatment": "tratamento", "block": "bloco", "factorA": "fator A", "factorB": "fator B", "row": "linha", "column": "coluna"}
_COUNT_HINTS = ("numero", "contagem", "qtd", "quantidade", "nº", "n.", "folhas", "frutos", "espigas", "vagens", "perfilhos", "brotos", "insetos", "ovos", "esporos", "plantas", "ramos", "galhos")
_ORDINAL_HINTS = ("nota", "notas", "escore", "escores", "score", "scores", "escala")


def _numeric(value: Any) -> float | None:
    if isinstance(value, (bool, np.bool_)) or value is None:
        return None
    if isinstance(value, str):
        value = value.replace("\xa0", " ").strip()
        if not _NUMBER.fullmatch(value):
            return None
        value = value.replace(",", ".")
    elif not isinstance(value, numbers.Real):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if math.isfinite(result) else None


def _mean(values: Iterable[float]) -> float:
    values = list(values)
    return math.fsum(values) / len(values)


def _ss(values: Iterable[float]) -> float:
    return math.fsum(x * x for x in values)


def _cv(sd: float | None, mean: float, scale: float = 0.0) -> float | None:
    if sd is None or mean <= 0 or (scale > 0 and mean <= scale * 1e-9):
        return None
    value = sd / mean * 100
    return value if math.isfinite(value) and value <= 1e6 else None


def descriptive(values: Iterable[Any]) -> dict:
    """Variância amostral (n−1), quartis do tipo 7 e coeficiente de variação.

    Coleções vazias devolvem n=0 e None para as medidas indefinidas. Com um único
    valor, variância/DP/EP são None; o CV só é apresentado para média positiva que
    não seja numericamente próxima de zero em relação à escala dos dados.
    Valores em branco, não numéricos ou não finitos geram ValueError.
    """
    fields = ["mean", "median", "sd", "variance", "cv", "min", "max", "q1", "q3", "se"]
    if isinstance(values, np.ndarray) and np.issubdtype(values.dtype, np.number) and not np.issubdtype(values.dtype, np.bool_):
        arr = np.asarray(values, dtype=float).ravel()
        n = int(arr.size)
        if not n:
            return {"n": 0, **dict.fromkeys(fields)}
        if not np.isfinite(arr).all():
            raise ValueError("Há valores vazios ou não numéricos na variável. Corrija-os antes da análise.")
        try:
            m = math.fsum(arr.tolist()) / n
            scale = float(np.max(np.abs(arr)))
            variance = float(np.sum((arr - m) ** 2)) / (n - 1) if n > 1 else None
            sd = math.sqrt(variance) if variance is not None else None
            q1, median, q3 = [float(x) for x in np.quantile(arr, [.25, .5, .75], method="linear")]
            cv = _cv(sd, m, scale)
            if any(v is not None and not math.isfinite(v) for v in [m, variance, sd, cv, q1, median, q3]):
                raise OverflowError
        except (OverflowError, FloatingPointError):
            raise ValueError("A escala dos dados excede a precisão numérica. Converta a variável para outra unidade.") from None
        return {"n": n, "mean": m, "median": median, "sd": sd, "variance": variance, "cv": cv,
                "min": float(np.min(arr)), "max": float(np.max(arr)), "q1": q1, "q3": q3,
                "se": sd / math.sqrt(n) if sd is not None else None}

    xs = [_numeric(v) for v in values]
    if any(x is None for x in xs):
        raise ValueError("Há valores vazios ou não numéricos na variável. Corrija-os antes da análise.")
    n = len(xs)
    if not n:
        return {"n": 0, **dict.fromkeys(fields)}
    try:
        m = _mean(xs)
        scale = max(abs(x) for x in xs)
        variance = _ss(x - m for x in xs) / (n - 1) if n > 1 else None
        sd = math.sqrt(variance) if variance is not None else None
        q1, median, q3 = [float(x) for x in np.quantile(xs, [.25, .5, .75], method="linear")]
        cv = _cv(sd, m, scale)
        if any(v is not None and not math.isfinite(v) for v in [m, variance, sd, cv, q1, median, q3]):
            raise OverflowError
    except (OverflowError, FloatingPointError):
        raise ValueError("A escala dos dados excede a precisão numérica. Converta a variável para outra unidade.") from None
    return {"n": n, "mean": m, "median": median, "sd": sd, "variance": variance, "cv": cv,
            "min": min(xs), "max": max(xs), "q1": q1, "q3": q3,
            "se": sd / math.sqrt(n) if sd is not None else None}


def _group(data: list[dict], key) -> dict[Any, list[dict]]:
    result = defaultdict(list)
    for d in data:
        result[key(d)].append(d)
    return dict(result)


def _levels(data: list[dict], key: str, label: str, minimum: int = 2) -> list[str]:
    levels = list(dict.fromkeys(d[key] for d in data))
    if len(levels) < minimum:
        raise ValueError(f"{label}: são necessários pelo menos {minimum} níveis distintos.")
    return levels


def _balanced(data: list[dict], keys: list[str], expected: int | None = None) -> tuple[dict, int]:
    grouped = _group(data, lambda d: tuple(d[k] for k in keys))
    theoretical = math.prod(len({d[k] for d in data}) for k in keys)
    sizes = {len(g) for g in grouped.values()}
    if len(grouped) != theoretical:
        raise ValueError("O delineamento está incompleto: faltam combinações dos fatores ou blocos. Use uma linha por unidade experimental e confira as colunas mapeadas.")
    if len(sizes) != 1 or expected is not None and sizes != {expected}:
        if expected == 1 or (1 in sizes and max(sizes) > 1):
            raise ValueError("Há combinações duplicadas. Este delineamento exige exatamente uma observação por combinação de tratamento/fatores e bloco, ou o mesmo número de repetições em todos os blocos.")
        raise ValueError("O delineamento exige o mesmo número de repetições em todas as combinações de fatores.")
    return grouped, next(iter(sizes))


def _means(data: list[dict], key: str) -> dict[str, float]:
    return {k: _mean(d["y"] for d in ds) for k, ds in _group(data, lambda d: d[key]).items()}


def _sig_marker(p: float | None) -> str:
    if p is None or not math.isfinite(p):
        return ""
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "NS"


def _anova_row(source: str, df: int, ss: float, denominator: tuple[int, float] | None = None, error_name: str | None = None) -> dict:
    ss = max(0.0, float(ss))
    ms = ss / df if df > 0 else None
    f, p = None, None
    if denominator and ms is not None and denominator[0] > 0 and denominator[1] > 0:
        f = ms / denominator[1]
        p = float(stats.f.sf(f, df, denominator[0]))
        if not math.isfinite(f):
            f = None
        if p is not None and not math.isfinite(p):
            p = None
    return {"source": source, "df": int(df), "ss": ss, "ms": ms, "f": f, "p": p, "sig": _sig_marker(p), "errorName": error_name}


def _comparisons(groups: list[dict], mse: float, df: int, alpha: float) -> list[dict]:
    pairs = []
    if not (mse > 0 and df > 0):
        return pairs
    for i, a in enumerate(groups):
        for b in groups[i + 1:]:
            diff = a["mean"] - b["mean"]
            se = math.sqrt(mse * (1 / a["n"] + 1 / b["n"]))
            t = diff / se
            p = float(2 * stats.t.sf(abs(t), df))
            pairs.append({"a": a["name"], "b": b["name"], "diff": diff, "se": se, "t": t if math.isfinite(t) else None,
                          "df": df, "pRaw": p, "p": None, "significant": False})
    ordered = sorted(pairs, key=lambda pair: pair["pRaw"])
    previous = 0.0
    for i, pair in enumerate(ordered):
        pair["p"] = min(1.0, max(previous, pair["pRaw"] * (len(ordered) - i)))
        pair["significant"] = bool(pair["p"] < alpha)
        previous = pair["p"]
    return pairs


def _letter_label(index: int) -> str:
    label = ""
    n = index
    while True:
        label = chr(ord("a") + (n % 26)) + label
        n = n // 26 - 1
        if n < 0:
            break
    return label


def _compact_letter_display(k: int, not_sig: list[list[bool]]) -> list[str]:
    """Atribui letras (exibição compacta) de modo que dois grupos compartilham uma letra se e somente se não diferem significativamente."""
    if k == 0:
        return []
    if k == 1:
        return ["a"]
    adj = [{j for j in range(k) if j != i and not_sig[i][j]} for i in range(k)]
    cliques: list[set[int]] = []

    def bron_kerbosch(r: set[int], p: set[int], x: set[int]) -> None:
        if len(cliques) >= 2000:
            return
        if not p and not x:
            cliques.append(r)
            return
        pivot_pool = p | x
        pivot = max(pivot_pool, key=lambda u: len(p & adj[u])) if pivot_pool else next(iter(p))
        for v in sorted(p - adj[pivot]):
            bron_kerbosch(r | {v}, p & adj[v], x & adj[v])
            p = p - {v}
            x = x | {v}

    bron_kerbosch(set(), set(range(k)), set())
    cliques.sort(key=lambda c: (min(c), tuple(sorted(c))))
    uncovered = {(i, j) for i in range(k) for j in range(i, k) if not_sig[i][j]}
    chosen: list[set[int]] = []
    for clique in cliques:
        pairs_in = {(i, j) for i in clique for j in clique if i <= j}
        if pairs_in & uncovered:
            chosen.append(clique)
            uncovered -= pairs_in
        if not uncovered:
            break

    letters_per_idx = ["" for _ in range(k)]
    for c_idx, clique in enumerate(chosen):
        ltr = _letter_label(c_idx)
        for node in clique:
            letters_per_idx[node] += ltr
    return letters_per_idx


def _tukey_comparisons(groups: list[dict], mse: float, df: int, alpha: float) -> dict | None:
    """Teste de Tukey HSD (ou Tukey-Kramer para tamanhos desiguais) com exibição compacta de letras e DMS."""
    if not (mse > 0 and df > 0) or len(groups) < 2:
        return None
    ordered = sorted(groups, key=lambda g: g["mean"], reverse=True)
    k = len(ordered)
    ns = [g["n"] for g in ordered]
    equal_n = len(set(ns)) == 1
    with python_warnings.catch_warnings():
        python_warnings.simplefilter("ignore", RuntimeWarning)
        q_alpha = float(stats.studentized_range.isf(alpha, k, df))
        q_05 = float(stats.studentized_range.isf(0.05, k, df))
        q_01 = float(stats.studentized_range.isf(0.01, k, df))
    if not all(math.isfinite(q) for q in (q_alpha, q_05, q_01)):
        return None

    dms_alpha = q_alpha * math.sqrt(mse / ns[0]) if equal_n else None
    dms_05 = q_05 * math.sqrt(mse / ns[0]) if equal_n else None
    dms_01 = q_01 * math.sqrt(mse / ns[0]) if equal_n else None
    n_harm = k / math.fsum(1.0 / n for n in ns)
    dms_h_05 = q_05 * math.sqrt(mse / n_harm)
    dms_h_01 = q_01 * math.sqrt(mse / n_harm)

    not_sig = [[True] * k for _ in range(k)]
    pairs = []
    for i in range(k):
        a = ordered[i]
        for j in range(i + 1, k):
            b = ordered[j]
            diff = a["mean"] - b["mean"]
            se = math.sqrt(mse * 0.5 * (1.0 / a["n"] + 1.0 / b["n"]))
            q_obs = abs(diff) / se if se > 0 else None
            with python_warnings.catch_warnings():
                python_warnings.simplefilter("ignore", RuntimeWarning)
                p_val = float(stats.studentized_range.sf(q_obs, k, df)) if q_obs is not None else 1.0
            if not math.isfinite(p_val):
                p_val = 1.0
            pair_dms = q_alpha * se
            sig = bool(p_val < alpha)
            not_sig[i][j] = not sig
            not_sig[j][i] = not sig
            pairs.append({
                "a": a["name"], "b": b["name"], "diff": diff, "se": se,
                "q": q_obs if q_obs is not None and math.isfinite(q_obs) else None,
                "df": int(df), "dms": pair_dms, "p": p_val, "significant": sig,
            })

    letters = _compact_letter_display(k, not_sig)
    groups_out = [
        {
            "name": g["name"], "n": g["n"], "mean": g["mean"],
            "sd": g["sd"], "variance": g["variance"], "se": g["se"],
            "modelSE": math.sqrt(mse / g["n"]),
            "letters": letters[i],
        }
        for i, g in enumerate(ordered)
    ]
    method = (
        "Teste de Tukey (HSD) com grupos ordenados da maior para a menor média."
        if equal_n else
        "Teste de Tukey-Kramer (tamanhos de grupo desiguais); DMS aproximada pela média harmônica e significância par a par calculada com os tamanhos reais."
    )
    return {
        "alpha": alpha, "df": int(df), "msError": float(mse),
        "equalN": equal_n, "qCritical": q_alpha,
        "dms": dms_alpha, "dms5": dms_05, "dms1": dms_01,
        "dmsHarmonic5": dms_h_05, "dmsHarmonic1": dms_h_01,
        "method": method, "groups": groups_out, "pairs": pairs,
    }


def _diagnostics(residuals: list[dict], alpha: float, design: str, zero_residual: bool = False) -> dict:
    xs = np.asarray([r["residual"] for r in residuals], dtype=float)
    n = len(xs)
    normality = {"name": "Shapiro–Wilk", "statistic": None, "p": None,
                 "interpretation": "Resíduos insuficientes ou constantes para este diagnóstico.",
                 "warning": "Exige pelo menos 3 observações com variação nos resíduos."}
    jarque_bera = {
        "name": "Jarque–Bera (aproximação assintótica)",
        "statistic": None,
        "p": None,
        "interpretation": "Requer pelo menos 8 observações com variação nos resíduos." if n < 8 and not zero_residual else "Resíduos insuficientes ou constantes para este diagnóstico.",
        "warning": "Baseado em assimetria e curtose; a aproximação qui-quadrado é assintótica (mais confiável em amostras grandes).",
    }
    if not zero_residual and n >= 3 and np.ptp(xs) > 0:
        with python_warnings.catch_warnings():
            python_warnings.simplefilter("ignore", RuntimeWarning)
            if n <= 5000:
                sw = stats.shapiro(xs)
                statistic, p = float(sw.statistic), float(sw.pvalue)
                if math.isfinite(statistic) and math.isfinite(p):
                    normality.update(statistic=statistic, p=p,
                                     interpretation="Há indícios de desvio da normalidade dos resíduos." if p < alpha else "Não foi detectado desvio da normalidade; isso não comprova normalidade.",
                                     warning="Diagnóstico exploratório aplicado aos resíduos ajustados (que possuem restrições de soma zero pelo modelo). Amostras pequenas têm baixo poder; avalie também o gráfico Q–Q.")
            if n >= 8:
                jb = stats.jarque_bera(xs)
                if math.isfinite(float(jb.statistic)) and math.isfinite(float(jb.pvalue)):
                    jb_p = float(jb.pvalue)
                    jarque_bera.update(
                        statistic=float(jb.statistic),
                        p=jb_p,
                        interpretation="Há indícios de assimetria ou curtose incompatíveis com a normalidade dos resíduos." if jb_p < alpha else "Não foi detectado desvio por assimetria ou curtose; isso não comprova normalidade.",
                        warning="Teste assintótico (qui-quadrado com 2 GL); em amostras pequenas ou moderadas, priorize Shapiro–Wilk e o gráfico Q–Q dos resíduos.",
                    )
                    if n > 5000:
                        normality = {**jarque_bera,
                                     "interpretation": "Há indícios de desvio da normalidade dos resíduos." if jb_p < alpha else "Não foi detectado desvio da normalidade; isso não comprova normalidade.",
                                     "warning": "Shapiro–Wilk não é usado acima de 5.000 observações. Jarque–Bera usa aproximação assintótica."}
    grouped = list(_group(residuals, lambda d: d.get("groupKey", d["group"])).values())
    homogeneity = {"name": "Brown–Forsythe sobre resíduos (exploratório)", "statistic": None, "p": None,
                   "interpretation": "São necessários pelo menos dois grupos com duas observações cada.",
                   "warning": "Avalia desvios absolutos em relação à mediana de cada grupo."}
    if not zero_residual and len(grouped) > 1 and all(len(g) > 1 for g in grouped):
        with python_warnings.catch_warnings():
            python_warnings.simplefilter("ignore", RuntimeWarning)
            result = stats.levene(*[[r["residual"] for r in g] for g in grouped], center="median")
        if math.isfinite(float(result.statistic)) and math.isfinite(float(result.pvalue)):
            homogeneity.update(statistic=float(result.statistic), p=float(result.pvalue), df1=len(grouped) - 1, df2=n - len(grouped),
                               interpretation="Há indícios de variâncias diferentes entre grupos." if result.pvalue < alpha else "Não foi detectada diferença de variâncias; isso não comprova homogeneidade.",
                               warning="Pequenos grupos têm baixo poder; resultados não substituem inspeção dos resíduos." if design == "dic" else "Resíduos ajustados são dependentes entre blocos/linhas/colunas; este valor-p é exploratório e não valida a estrutura do delineamento.")
        else:
            homogeneity["interpretation"] = "Desvios absolutos sem variabilidade suficiente para calcular este diagnóstico."
    return {"normality": normality, "jarqueBera": jarque_bera, "homogeneity": homogeneity,
            "note": "Independência depende do planejamento e da coleta; não pode ser comprovada por estes testes."}


def assess_response_suitability(values: Iterable[float], response_name: str = "", variable_meta: dict | None = None) -> list[str]:
    """Identifica limitações de escala em que a ANOVA linear normal exige cautela extra ou outro modelo."""
    xs = [float(v) for v in values]
    if not xs:
        return []
    meta = variable_meta if isinstance(variable_meta, dict) else {}
    scale_type = str(meta.get("scaleType") or "").strip().lower()
    unit_text = str(meta.get("unit") or "").strip()
    name_fold = f"{response_name} {unit_text}".lower()
    warnings_out: list[str] = []
    distinct = set(xs)
    is_binary = scale_type == "binary" or (len(distinct) <= 2 and distinct.issubset({0.0, 1.0}))
    if is_binary:
        warnings_out.append(
            "Limitação do modelo (resposta binária): a variável contém apenas valores binários (ex.: 0 e 1). "
            "A ANOVA linear normal pressupõe erros contínuos; respostas binárias normalmente exigem regressão logística, GLM binomial ou teste exato/qui-quadrado."
        )
        return warnings_out
    is_ordinal = scale_type == "ordinal" or (
        scale_type in ("", "continuous")
        and any(h in name_fold for h in _ORDINAL_HINTS)
        and all(0.0 <= v <= 10.0 and float(v).is_integer() for v in xs)
        and len(distinct) >= 2
    )
    if is_ordinal:
        warnings_out.append(
            "Limitação de escala (escore ou nota ordinal): notas/escores ordinais podem violar normalidade e igualdade de espaçamento; "
            "interprete médias e testes F com cautela ou avalie métodos não paramétricos/ordinais."
        )
        return warnings_out
    is_proportion = scale_type == "proportion" or (
        ("%" in name_fold or "propor" in name_fold or "incid" in name_fold or "sever" in name_fold or "germin" in name_fold)
        and all(0.0 <= v <= 100.0 for v in xs)
        and (any(v <= 5.0 or v >= 95.0 for v in xs) or all(0.0 <= v <= 1.0 for v in xs))
    )
    if is_proportion:
        warnings_out.append(
            "Limitação de escala (proporção ou porcentagem): valores limitados entre 0 e 1 (ou 0% e 100%) podem apresentar variância desigual perto dos extremos. "
            "Inspecione os resíduos; em desvios acentuados, modelos GLM (binomial/beta) são mais indicados que a ANOVA linear comum."
        )
        return warnings_out
    is_count = scale_type == "count" or (
        all(v >= 0.0 and float(v).is_integer() for v in xs)
        and max(xs) <= 30.0
        and len(distinct) >= 3
        and (any(h in name_fold for h in _COUNT_HINTS) or any(v == 0.0 for v in xs))
    )
    if is_count:
        warnings_out.append(
            "Limitação de escala (dados de contagem): contagens inteiras pequenas (especialmente com zeros) frequentemente violam normalidade e homogeneidade de variâncias. "
            "Avalie os gráficos de resíduos; caso necessário, considere modelos GLM (Poisson ou Binomial Negativa)."
        )
    return warnings_out


def _inspect_unit_records(
    rows: list[dict],
    unit_col: str,
    date_col: str = "",
    structural_cols: list[str] | None = None,
) -> dict:
    """Inspeciona os IDs das unidades experimentais em busca de IDs ausentes, datas repetidas, duplicatas exatas e conflitos."""
    unit_rows: dict[str, list[int]] = defaultdict(list)
    unit_dates: dict[str, set[str]] = defaultdict(set)
    unit_blank_dates: dict[str, int] = defaultdict(int)
    unit_structures: dict[str, set[tuple[str, ...]]] = defaultdict(set)
    structural_cols = list(structural_cols or [])
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"Registro {i + 1}: formato inválido; cada registro deve relacionar nomes de colunas e valores.")
        uid = _id_text(row.get(unit_col))
        if not uid:
            raise ValueError(f'Registro {i + 1}: falta o identificador da unidade experimental na coluna "{unit_col}".')
        unit_rows[uid].append(i)
        if date_col:
            dt = _id_text(row.get(date_col))
            if dt:
                unit_dates[uid].add(dt)
            else:
                unit_blank_dates[uid] += 1
        if structural_cols:
            unit_structures[uid].add(tuple(_id_text(row.get(c)) for c in structural_cols))

    repeated = {uid: idxs for uid, idxs in unit_rows.items() if len(idxs) > 1}
    multi_date_units = [
        uid for uid in repeated
        if len(unit_dates.get(uid, ())) > 1 or (unit_dates.get(uid) and unit_blank_dates.get(uid, 0) > 0)
    ]
    structural_conflicts = [uid for uid in repeated if len(unit_structures.get(uid, ())) > 1]

    def _row_signature(r: dict) -> tuple[tuple[str, Any], ...]:
        items = []
        for k in sorted(r):
            if k == date_col:
                items.append((k, _id_text(r.get(k))))
            else:
                v = r.get(k)
                num = _numeric(v)
                items.append((k, num if num is not None else _id_text(v)))
        return tuple(items)

    exact_duplicate_units = []
    for uid, idxs in repeated.items():
        sigs = {_row_signature(rows[idx]) for idx in idxs}
        if len(sigs) == 1:
            exact_duplicate_units.append(uid)

    return {
        "nRows": len(rows),
        "nDistinctUnits": len(unit_rows),
        "unitRows": unit_rows,
        "repeated": repeated,
        "multiDateUnits": multi_date_units,
        "structuralConflicts": structural_conflicts,
        "exactDuplicateUnits": exact_duplicate_units,
        "allRepeatedExactDuplicates": bool(repeated) and len(exact_duplicate_units) == len(repeated),
    }


def _repeated_units_error_message(
    unit_info: dict,
    unit_col: str,
    date_col: str,
    *,
    context: str,
) -> str:
    """Monta uma mensagem de diagnóstico metodológico explícita para IDs de unidades experimentais repetidos."""
    repeated = unit_info["repeated"]
    examples = ", ".join(f"{uid} ({len(idxs)}×)" for uid, idxs in list(repeated.items())[:5])
    if len(repeated) > 5:
        examples += f" … (+{len(repeated) - 5})"
    if unit_info["multiDateUnits"]:
        date_examples = ", ".join(unit_info["multiDateUnits"][:5])
        if context == "anova":
            return (
                f'A coluna de unidade experimental "{unit_col}" apresenta medições em várias datas ({date_col}) para a mesma unidade '
                f'(ex.: {date_examples}). Trata-se de medidas repetidas no tempo; a ANOVA comum não pode tratar avaliações repetidas '
                'na mesma planta/parcela como repetições independentes. Filtre uma única data de avaliação ou utilize análise específica '
                'para medidas repetidas (não implementada nesta versão). Nenhuma linha foi excluída.'
            )
        return (
            f'A coluna de unidade experimental "{unit_col}" apresenta medições em várias datas ({date_col}) para a mesma unidade '
            f'(ex.: {date_examples}). Trata-se de medidas repetidas no tempo; a correlação de Pearson/Spearman e a regressão linear '
            'simples pressupõem observações independentes e não tratam dependência temporal nem modelos mistos. '
            'Filtre uma única data de avaliação antes de comparar. Nenhuma linha foi excluída.'
        )

    header = (
        f'Foram detectados identificadores repetidos na coluna de unidade experimental "{unit_col}" '
        f'({unit_info["nRows"]} registros para {unit_info["nDistinctUnits"]} unidades distintas; ex.: {examples}). '
    )
    if context == "anova":
        consequence = (
            'A ANOVA comum exige uma linha por unidade experimental independente: contar várias linhas da mesma unidade '
            'como repetições independentes infla artificialmente os graus de liberdade do erro e a significância estatística. '
            'Nenhuma linha foi excluída silenciosamente.'
        )
        agg_hint = (
            'Se forem subamostras ou leituras repetidas da mesma unidade na mesma ocasião, ative explicitamente a agregação pela '
            'média da unidade na etapa 4; se forem unidades independentes, atribua identificadores exclusivos a cada unidade.'
        )
    else:
        consequence = (
            'A correlação de Pearson, a correlação de Spearman e a regressão linear simples pressupõem observações independentes: '
            'contar linhas repetidas da mesma unidade infla artificialmente o tamanho amostral (n) e reduz os valores-p. '
            'Nenhuma linha foi excluída silenciosamente.'
        )
        agg_hint = (
            'Se forem subamostras ou leituras repetidas da mesma unidade na mesma ocasião, ative explicitamente a agregação pela '
            'média da unidade experimental antes de comparar; se forem unidades independentes, use identificadores exclusivos.'
        )

    if unit_info["structuralConflicts"]:
        conflict_ex = ", ".join(unit_info["structuralConflicts"][:5])
        detail = f' Além disso, há divergência de tratamento/bloco/fator/grupo para o mesmo identificador ({conflict_ex}). Corrija os identificadores ou o mapeamento na tabela.'
    elif unit_info["allRepeatedExactDuplicates"]:
        detail = (
            ' Os registros repetidos têm valores idênticos (possível duplicação acidental de linhas). '
            'Confira a base e remova duplicatas intencionalmente, ou atribua identificadores únicos caso representem unidades experimentais distintas.'
        )
    else:
        detail = f' {agg_hint}'
    return header + consequence + detail


def analyze(rows: list[dict], config: dict | None = None) -> dict:
    """ANOVA para registros de unidades experimentais, usando os nomes de colunas mapeados.

    Chaves de config: design ('dic', 'dbc', 'factorial', 'dql', 'split'), response,
    treatment, block, factorA, factorB, row, column, alpha (padrão .05),
    factorialBlocks (padrão False), unit (coluna de ID opcional),
    date (coluna opcional de data de avaliação), variableMeta (dicionário opcional da variável).
    Todo fator obrigatório e a resposta precisam estar presentes em todos os registros.
    """
    config = config or {}
    design, alpha = config.get("design", "dic"), _numeric(config.get("alpha", .05))
    if design not in _DESIGNS:
        raise ValueError("Delineamento não reconhecido.")
    if alpha is None or not 0 < alpha < 1:
        raise ValueError("O nível de significância deve estar entre 0 e 1.")
    if not isinstance(rows, (list, tuple)) or len(rows) < 3:
        raise ValueError("São necessárias pelo menos três unidades experimentais.")
    factorial = design in {"factorial", "split"}
    blocked = design in {"dbc", "split"} or design == "factorial" and bool(config.get("factorialBlocks", False))
    required = ["response"] + (["factorA", "factorB"] if factorial else ["treatment"]) + (["block"] if blocked else []) + (["row", "column"] if design == "dql" else [])
    for field in required:
        if not config.get(field):
            raise ValueError(f"Selecione a coluna: {_LABELS[field]}.")
    if len({config[k] for k in required}) != len(required):
        raise ValueError("Cada papel do delineamento precisa de uma coluna diferente.")
    unit_col = str(config.get("unit") or "").strip()
    date_col = str(config.get("date") or "").strip()
    mapped_required = {config[k] for k in required}
    if unit_col and unit_col in mapped_required:
        raise ValueError("A coluna identificadora da unidade experimental deve ser diferente das colunas de resposta e fatores.")
    if date_col and date_col in mapped_required:
        raise ValueError("A coluna de data de avaliação deve ser diferente das colunas de resposta e fatores.")
    if unit_col and date_col and unit_col == date_col:
        raise ValueError("A coluna de unidade experimental e a coluna de data de avaliação devem ser diferentes.")
    if unit_col:
        structural_cols = [config[k] for k in required[1:]]
        unit_info = _inspect_unit_records(list(rows), unit_col, date_col=date_col, structural_cols=structural_cols)
        if unit_info["multiDateUnits"] and not config.get("aggregated"):
            raise ValueError(_repeated_units_error_message(unit_info, unit_col, date_col, context="anova"))
        if unit_info["repeated"]:
            if config.get("aggregated"):
                raise ValueError(f'Os dados ainda apresentam identificadores repetidos na coluna "{unit_col}" após a agregação. Confira as unidades.')
            raise ValueError(_repeated_units_error_message(unit_info, unit_col, date_col, context="anova"))
    data = []
    date_groups: dict[str, set[Any]] = defaultdict(set)
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"Registro {i + 1}: formato inválido; cada registro deve relacionar nomes de colunas e valores.")
        raw_label = row.get(unit_col) if unit_col else None
        if raw_label is None or str(raw_label).strip() == "":
            raw_label = row.get("id", row.get("ID", row.get("Parcela", row.get("Planta", i + 1))))
        d = {"index": i, "label": _id_text(raw_label) if unit_col else str(raw_label), "y": _numeric(row.get(config["response"]))}
        if d["y"] is None:
            raise ValueError(f'Registro {i + 1}: valor ausente ou não numérico na variável "{config["response"]}". Nenhuma observação foi excluída.')
        # Restringe apenas magnitudes cujas somas de quadrados não podem ser representadas.
        if abs(d["y"]) > math.sqrt(np.finfo(float).max / max(64, len(rows) * 64)):
            raise ValueError("A escala dos dados excede a precisão numérica. Converta a variável para outra unidade.")
        for key in required[1:]:
            value = row.get(config[key])
            if value is None or isinstance(value, numbers.Real) and not math.isfinite(float(value)) or str(value).strip() == "":
                raise ValueError(f'Registro {i + 1}: falta o valor da coluna "{config[key]}".')
            d[key] = _id_text(value)
        d["groupKey"] = (d["factorA"], d["factorB"]) if factorial else d["treatment"]
        d["group"] = f'{d["factorA"]} × {d["factorB"]}' if factorial else d["treatment"]
        if date_col:
            date_text = _id_text(row.get(date_col))
            if date_text:
                date_groups[date_text].add(d["groupKey"])
        data.append(d)
    n = len(data)
    grand_mean = _mean(d["y"] for d in data)
    measurement_scale = max(abs(d["y"]) for d in data)
    total_ss = _ss(d["y"] - grand_mean for d in data)
    warnings = ["A inferência pressupõe unidades experimentais independentes, resíduos aproximadamente normais e variâncias compatíveis com o modelo."]
    if len(date_groups) >= 2:
        all_groups = {d["groupKey"] for d in data}
        if any(groups_in_date != all_groups for groups_in_date in date_groups.values()):
            warnings.append(
                f'Atenção temporal: há {len(date_groups)} datas de avaliação na coluna "{date_col}" e os tratamentos/combinações não estão distribuídos de forma idêntica entre as datas. '
                'Data e tratamento estão parcialmente associados; diferenças observadas podem refletir condições da data de coleta.'
            )
    warnings.extend(assess_response_suitability([d["y"] for d in data], config["response"], config.get("variableMeta")))
    table, whole_error, marginal_a, marginal_b = [], None, None, None
    treatment_means = None if factorial else _means(data, "treatment")
    if design in {"dic", "dbc"}:
        ts = _levels(data, "treatment", "Tratamentos")
        treatment_groups = _group(data, lambda d: d["treatment"])
        treatment_ss = math.fsum(len(ds) * (treatment_means[t] - grand_mean) ** 2 for t, ds in treatment_groups.items())
        if design == "dic":
            df_error = n - len(ts)
            def fitted(d):
                return treatment_means[d["treatment"]]
            method = "ANOVA de um fator em DIC; tamanhos de grupo podem ser desiguais."
            if len({len(g) for g in treatment_groups.values()}) > 1:
                warnings.append("DIC desbalanceado: as comparações usam erro residual agrupado e os tamanhos reais dos grupos.")
        else:
            blocks = _levels(data, "block", "Blocos")
            _, cell_reps = _balanced(data, ["treatment", "block"])
            block_means = _means(data, "block")
            df_error = n - len(ts) - len(blocks) + 1
            def fitted(d):
                return treatment_means[d["treatment"]] + block_means[d["block"]] - grand_mean
            block_ss = len(ts) * cell_reps * _ss(block_means[b] - grand_mean for b in blocks)
            table.append(_anova_row("Blocos", len(blocks) - 1, block_ss))
            if cell_reps == 1:
                method = "ANOVA em blocos completos ao acaso; uma observação por tratamento em cada bloco."
            else:
                method = f"ANOVA em blocos completos ao acaso com repetição dentro do bloco ({cell_reps} repetições por tratamento em cada bloco)."
                warnings.append(
                    f"DBC com {cell_reps} repetições dentro de cada bloco: o modelo aditivo reúne no resíduo a variação entre repetições dentro da parcela e eventual interação tratamento × bloco. "
                    "Confirme que essas repetições representam unidades experimentais independentes (não subamostras)."
                )
        if df_error <= 0:
            raise ValueError("Não há graus de liberdade para estimar o erro. Inclua repetições independentes suficientes para este delineamento.")
        error_ss = _ss(d["y"] - fitted(d) for d in data)
        ms_error = error_ss / df_error
        denominator = (df_error, ms_error)
        table = [_anova_row("Tratamentos", len(ts) - 1, treatment_ss, denominator, "Resíduo")] + [_anova_row(r["source"], r["df"], r["ss"], denominator, "Resíduo") for r in table]
    elif factorial:
        al = _levels(data, "factorA", "Fator A")
        bl = _levels(data, "factorB", "Fator B")
        a, b = len(al), len(bl)
        if blocked:
            blocks = _levels(data, "block", "Blocos")
            _balanced(data, ["block", "factorA", "factorB"], 1)
            block_means = _means(data, "block")
        cells, r = _balanced(data, ["factorA", "factorB"])
        if blocked:
            r = len(blocks)
        a_means, b_means = _means(data, "factorA"), _means(data, "factorB")
        cell_means = {k: _mean(d["y"] for d in ds) for k, ds in cells.items()}
        def cell_mean(d):
            return cell_means[(d["factorA"], d["factorB"])]
        ss_a = b * r * _ss(a_means[x] - grand_mean for x in al)
        ss_b = a * r * _ss(b_means[x] - grand_mean for x in bl)
        ss_ab = r * _ss(cell_means[(x, y)] - a_means[x] - b_means[y] + grand_mean for x in al for y in bl)
        marginal_a = [{"name": str(k), **descriptive(d["y"] for d in ds)} for k, ds in _group(data, lambda d: d["factorA"]).items()]
        marginal_b = [{"name": str(k), **descriptive(d["y"] for d in ds)} for k, ds in _group(data, lambda d: d["factorB"]).items()]
        if design == "split":
            block_a_cells = _group(data, lambda d: (d["block"], d["factorA"]))
            block_a_means = {k: _mean(d["y"] for d in ds) for k, ds in block_a_cells.items()}
            whole_ss = b * _ss(block_a_means[(block, x)] - block_means[block] - a_means[x] + grand_mean for block in blocks for x in al)
            whole_df = (r - 1) * (a - 1)
            whole_ms = whole_ss / whole_df
            whole_error = {"ss": whole_ss, "df": whole_df, "ms": whole_ms,
                           "cv": _cv(math.sqrt(whole_ms), grand_mean, measurement_scale),
                           "residuals": [{"block": block, "factorA": x, "residual": block_a_means[(block, x)] - block_means[block] - a_means[x] + grand_mean} for block in blocks for x in al]}
            df_error = a * (r - 1) * (b - 1)
            def fitted(d):
                return block_a_means[(d["block"], d["factorA"])] + cell_mean(d) - a_means[d["factorA"]]
            error_ss = _ss(d["y"] - fitted(d) for d in data)
            ms_error = error_ss / df_error
            sub_error = (df_error, ms_error)
            table = [_anova_row("Blocos", r - 1, a * b * _ss(block_means[block] - grand_mean for block in blocks)),
                     _anova_row("Fator A (parcela)", a - 1, ss_a, (whole_df, whole_ms), "Erro da parcela"),
                     _anova_row("Erro da parcela", whole_df, whole_ss),
                     _anova_row("Fator B (subparcela)", b - 1, ss_b, sub_error, "Erro da subparcela"),
                     _anova_row("Interação A × B", (a - 1) * (b - 1), ss_ab, sub_error, "Erro da subparcela")]
            method = "Parcelas subdivididas em blocos completos: fator A na parcela e fator B na subparcela. Dois estratos de erro."
            warnings.append("O fator A deve ter sido casualizado às parcelas dentro dos blocos e B às subparcelas dentro de cada parcela. O diagnóstico exibido usa resíduos de subparcela; avalie também o erro de parcela.")
        else:
            df_error = (a * b - 1) * (r - 1) if blocked else a * b * (r - 1)
            if df_error <= 0:
                raise ValueError("Não há graus de liberdade para estimar o erro. Inclua repetições independentes suficientes para este delineamento.")
            def fitted(d):
                return cell_mean(d) + block_means[d["block"]] - grand_mean if blocked else cell_mean(d)
            error_ss = _ss(d["y"] - fitted(d) for d in data)
            ms_error = error_ss / df_error
            denominator = (df_error, ms_error)
            table = [_anova_row("Fator A", a - 1, ss_a, denominator, "Resíduo"),
                     _anova_row("Fator B", b - 1, ss_b, denominator, "Resíduo"),
                     _anova_row("Interação A × B", (a - 1) * (b - 1), ss_ab, denominator, "Resíduo")]
            if blocked:
                table.insert(0, _anova_row("Blocos", r - 1, a * b * _ss(block_means[block] - grand_mean for block in blocks), denominator, "Resíduo"))
            method = "Fatorial de dois fatores em blocos completos, balanceado." if blocked else "Fatorial de dois fatores em DIC, balanceado."
        warnings.append("Interprete a interação A × B antes dos efeitos principais. A análise não realiza desdobramento automático de interações.")
    else:
        ts = _levels(data, "treatment", "Tratamentos do quadrado latino", 3)
        rs, cs = _levels(data, "row", "Linhas", 3), _levels(data, "column", "Colunas", 3)
        k = len(ts)
        if len(rs) != k or len(cs) != k:
            raise ValueError("Quadrado latino exige o mesmo número de tratamentos, linhas e colunas.")
        _balanced(data, ["row", "column"], 1)
        for key in ["row", "column"]:
            if any(len({d["treatment"] for d in ds}) != k for ds in _group(data, lambda d: d[key]).values()):
                raise ValueError("No quadrado latino, cada tratamento deve aparecer exatamente uma vez em cada linha e em cada coluna.")
        rm, cm = _means(data, "row"), _means(data, "column")
        def fitted(d):
            return treatment_means[d["treatment"]] + rm[d["row"]] + cm[d["column"]] - 2 * grand_mean
        df_error = (k - 1) * (k - 2)
        error_ss = _ss(d["y"] - fitted(d) for d in data)
        ms_error = error_ss / df_error
        denominator = (df_error, ms_error)
        table = [_anova_row("Tratamentos", k - 1, k * _ss(treatment_means[t] - grand_mean for t in ts), denominator, "Resíduo"),
                 _anova_row("Linhas", k - 1, k * _ss(rm[x] - grand_mean for x in rs), denominator, "Resíduo"),
                 _anova_row("Colunas", k - 1, k * _ss(cm[x] - grand_mean for x in cs), denominator, "Resíduo")]
        method = "ANOVA de quadrado latino completo, sem interação entre tratamentos e as duas direções de controle."
    residual_name = "Erro da subparcela" if design == "split" else "Resíduo"
    table.extend([_anova_row(residual_name, df_error, error_ss), {"source": "Total", "df": n - 1, "ss": total_ss, "ms": None, "f": None, "p": None, "sig": "", "errorName": None}])
    residuals = [{"fitted": fitted(d), "residual": d["y"] - fitted(d), "observed": d["y"], "label": d["label"], "group": d["group"], "groupKey": d["groupKey"]} for d in data]
    groups = [{"name": ds[0]["group"], **descriptive(d["y"] for d in ds), "modelSE": math.sqrt(ms_error / len(ds))} for ds in _group(data, lambda d: d["groupKey"]).values()]
    zero_tolerance = (np.finfo(float).eps * measurement_scale) ** 2 * n * 64
    zero_residual = bool(error_ss <= zero_tolerance)
    zero_whole = bool(whole_error and whole_error["ss"] <= zero_tolerance)
    if zero_residual or zero_whole:
        for row in table:
            if zero_residual and row["errorName"] == residual_name or zero_whole and row["errorName"] == "Erro da parcela":
                row.update(f=None, p=None, sig="")
        warnings.append("Erro residual nulo ou numericamente muito pequeno: valores F e valores-p podem ser indefinidos. Confira arredondamentos, repetições e possíveis médias no lugar de dados brutos.")
    cv_value = _cv(math.sqrt(ms_error), grand_mean, measurement_scale)
    if cv_value is None:
        warnings.append("CV não apresentado porque a média é nula, negativa ou próxima demais de zero para uma razão numericamente estável; avalie se a escala permite interpretar variabilidade relativa.")
    if any(g["n"] < 3 for g in groups):
        warnings.append("Há grupos com menos de três unidades; precisão e diagnósticos são limitados.")
    comparisons = _comparisons(groups, ms_error, df_error, alpha) if not zero_residual and design in {"dic", "dbc", "dql"} else []
    tukey = _tukey_comparisons(groups, ms_error, df_error, alpha) if not zero_residual and design in {"dic", "dbc", "dql"} else None
    tukey_a = None
    tukey_b = None
    if design in {"factorial", "split"}:
        if marginal_a and not (zero_whole if design == "split" else zero_residual):
            err_a_df, err_a_ms = (whole_error["df"], whole_error["ms"]) if design == "split" else (df_error, ms_error)
            tukey_a = _tukey_comparisons(marginal_a, err_a_ms, err_a_df, alpha)
        if marginal_b and not zero_residual:
            tukey_b = _tukey_comparisons(marginal_b, ms_error, df_error, alpha)
    residual_sd = math.sqrt(ms_error) if ms_error >= 0 and math.isfinite(ms_error) else None
    group_sizes = {g["n"] for g in groups}
    residual_se = math.sqrt(ms_error / next(iter(group_sizes))) if len(group_sizes) == 1 and ms_error >= 0 else None
    var_meta = config.get("variableMeta") if isinstance(config.get("variableMeta"), dict) else {}
    return {"design": design, "alpha": alpha, "n": n, "response": config["response"],
            "responseUnit": str(var_meta.get("unit") or ""), "scaleType": str(var_meta.get("scaleType") or "continuous"),
            "table": table, "groups": groups, "residuals": residuals,
            "marginalA": marginal_a, "marginalB": marginal_b,
            "cv": cv_value, "grandMean": grand_mean,
            "residualSD": residual_sd, "residualSE": residual_se,
            "dfError": df_error, "msError": ms_error, "wholePlotError": whole_error, "inferenceAvailable": not zero_residual,
            "comparisons": comparisons,
            "comparisonMethod": "Testes t bilaterais com erro residual agrupado e ajuste de Holm para todos os pares." if comparisons else None,
            "tukey": tukey, "tukeyA": tukey_a, "tukeyB": tukey_b,
            "diagnostics": _diagnostics(residuals, alpha, design, zero_residual), "warnings": warnings, "method": method,
            "notes": ["Não rejeitar H₀ não comprova igualdade.", "Significância estatística não mede importância agronômica.", "As somas de quadrados dos delineamentos balanceados são ortogonais. Não há exclusão automática de dados."]}


def _strength_label(r: float | None) -> str:
    if r is None:
        return "indefinida"
    mag = abs(r)
    if mag >= 0.8:
        return "muito forte"
    if mag >= 0.6:
        return "forte"
    if mag >= 0.4:
        return "moderada"
    if mag >= 0.2:
        return "fraca"
    return "muito fraca"


def _finite_or_none(value: Any) -> float | None:
    if value is None:
        return None
    f = float(value)
    return f if math.isfinite(f) else None


def _unit_label(row: dict, index: int, unit_col: str) -> str:
    raw = row.get(unit_col) if unit_col else None
    text = _id_text(raw)
    if text:
        return text
    fallback = row.get("id", row.get("ID", row.get("Parcela", row.get("Planta", index + 1))))
    return _id_text(fallback) or str(index + 1)


def _pair_correlation_from_arrays(
    xs_all: np.ndarray,
    mask_x: np.ndarray,
    ys_all: np.ndarray,
    mask_y: np.ndarray,
    labels_all: list[str],
    groups_all: list[str],
    x_col: str,
    n_records: int,
    n_work: int,
    has_unit_col: bool,
    variable_meta: dict,
) -> dict:
    valid_mask = mask_x & mask_y
    indices = np.flatnonzero(valid_mask)
    n = int(indices.size)
    missing = n_work - n
    xs = xs_all[indices]
    ys = ys_all[indices]
    points = [
        {"x": float(xs[k]), "y": float(ys[k]), "label": labels_all[idx], "group": groups_all[idx]}
        for k, idx in enumerate(indices.tolist())
    ]
    x_desc = descriptive(xs) if n else descriptive([])
    y_desc = descriptive(ys) if n else descriptive([])

    pearson_r = pearson_p = r_squared = spearman_rho = spearman_p = slope = intercept = se_slope = None
    direction = "indefinida"
    note = ""
    if n < 3:
        note = "Menos de 3 pares numéricos válidos em comum."
    elif np.ptp(xs) == 0 or np.ptp(ys) == 0:
        note = "Variável constante (variância zero); correlação e regressão indefinidas."
    else:
        with python_warnings.catch_warnings():
            python_warnings.simplefilter("ignore", RuntimeWarning)
            pr = stats.pearsonr(xs, ys)
            sr = stats.spearmanr(xs, ys)
            lr = stats.linregress(xs, ys)
        pearson_r = _finite_or_none(pr.statistic)
        pearson_p = _finite_or_none(pr.pvalue)
        r_squared = _finite_or_none(pearson_r * pearson_r) if pearson_r is not None else None
        spearman_rho = _finite_or_none(sr.statistic)
        spearman_p = _finite_or_none(sr.pvalue)
        slope = _finite_or_none(lr.slope)
        intercept = _finite_or_none(lr.intercept)
        se_slope = _finite_or_none(lr.stderr)
        if pearson_r is not None:
            direction = "positiva" if pearson_r > 0 else "negativa" if pearson_r < 0 else "nula"

    x_meta = variable_meta.get(x_col, {}) if isinstance(variable_meta.get(x_col), dict) else {}
    return {
        "variable": x_col,
        "unit": str(x_meta.get("unit") or ""),
        "n": n,
        "nPairs": n,
        "nRecords": n_records,
        "nUnits": n if has_unit_col else None,
        "missing": missing,
        "xStats": x_desc,
        "yStats": y_desc,
        "pearsonR": pearson_r,
        "pearsonP": pearson_p,
        "rSquared": r_squared,
        "spearmanRho": spearman_rho,
        "spearmanP": spearman_p,
        "slope": slope,
        "intercept": intercept,
        "seSlope": se_slope,
        "direction": direction,
        "strength": _strength_label(pearson_r),
        "note": note,
        "points": points,
    }


def _pair_correlation(rows: list[dict], x_col: str, y_col: str, group_col: str, unit_col: str, variable_meta: dict) -> dict:
    n_rows = len(rows)
    xs_all = np.empty(n_rows, dtype=float)
    ys_all = np.empty(n_rows, dtype=float)
    mask_x = np.zeros(n_rows, dtype=bool)
    mask_y = np.zeros(n_rows, dtype=bool)
    labels_all: list[str] = []
    groups_all: list[str] = []
    for i, row in enumerate(rows):
        vx = _numeric(row.get(x_col))
        vy = _numeric(row.get(y_col))
        if vx is not None:
            xs_all[i] = vx
            mask_x[i] = True
        if vy is not None:
            ys_all[i] = vy
            mask_y[i] = True
        group_raw = row.get(group_col) if group_col else None
        group = _id_text(group_raw) if group_col else ""
        groups_all.append(group or "Geral")
        labels_all.append(_unit_label(row, i, unit_col))
    return _pair_correlation_from_arrays(
        xs_all, mask_x, ys_all, mask_y, labels_all, groups_all,
        x_col, n_rows, n_rows, bool(unit_col), variable_meta,
    )


def _aggregate_compare_units(
    rows: list[dict],
    unit_info: dict,
    unit_col: str,
    variables: list[str],
    group_col: str,
    date_col: str,
) -> tuple[list[dict], dict]:
    """Condensa linhas de subamostras em uma linha por unidade experimental, usando médias aritméticas estritas."""
    agg_rows: list[dict] = []
    for uid, idxs in unit_info["unitRows"].items():
        if group_col and len({_id_text(rows[idx].get(group_col)) for idx in idxs}) > 1:
            raise ValueError(f'A unidade "{uid}" possui valores diferentes em "{group_col}". Corrija os identificadores antes de agregar.')
        if date_col and len({_id_text(rows[idx].get(date_col)) for idx in idxs if _id_text(rows[idx].get(date_col))}) > 1:
            raise ValueError(f'A unidade "{uid}" possui medições em datas diferentes ({date_col}). Filtre uma única data antes de agregar.')
        base_row = dict(rows[idxs[0]])
        base_row[unit_col] = uid
        for col in variables:
            vals = [_numeric(rows[idx].get(col)) for idx in idxs]
            base_row[col] = math.fsum(vals) / len(vals) if all(v is not None for v in vals) else ""
        agg_rows.append(base_row)
    summary = {
        "unitColumn": unit_col,
        "rawRowCount": len(rows),
        "unitCount": len(agg_rows),
        "missingRule": "Exige todas as subamostras da unidade válidas na variável para formar a média da unidade (sem descarte silencioso).",
        "formula": f'Média aritmética simples por "{unit_col}".',
    }
    return agg_rows, summary


def compare_variables(
    rows: list[dict],
    target: str,
    predictors: Iterable[str],
    group_col: str = "",
    unit_col: str = "",
    alpha: float = 0.05,
    variable_meta: dict | None = None,
    date_col: str = "",
    aggregate_units: bool = False,
) -> dict:
    """Compara uma variável numérica em foco com uma ou mais variáveis por correlação, regressão e resumos por grupo."""
    alpha_num = _numeric(alpha)
    if alpha_num is None or not 0 < alpha_num < 1:
        raise ValueError("O nível de significância deve estar entre 0 e 1.")
    if not isinstance(rows, (list, tuple)) or len(rows) < 3:
        raise ValueError("São necessárias pelo menos três unidades experimentais para comparar variáveis.")
    rows_list = list(rows)
    target = str(target or "").strip()
    if not target:
        raise ValueError("Selecione a variável principal em foco.")
    clean_preds = list(dict.fromkeys(str(c).strip() for c in (predictors or []) if str(c).strip() and str(c).strip() != target))
    if not clean_preds:
        raise ValueError("Selecione pelo menos uma variável diferente para comparar.")
    group_col = str(group_col or "").strip()
    unit_col = str(unit_col or "").strip()
    date_col = str(date_col or "").strip()
    all_vars = [target, *clean_preds]
    if unit_col and unit_col in all_vars:
        raise ValueError("A coluna identificadora da unidade experimental deve ser diferente das variáveis numéricas comparadas.")
    if group_col and group_col in all_vars:
        raise ValueError("A coluna de agrupamento deve ser diferente das variáveis numéricas comparadas.")

    unit_info = None
    agg_summary = None
    work_rows = rows_list
    if unit_col:
        struct_cols = [c for c in (group_col, date_col) if c]
        unit_info = _inspect_unit_records(rows_list, unit_col, date_col=date_col, structural_cols=struct_cols)
        if unit_info["multiDateUnits"]:
            raise ValueError(_repeated_units_error_message(unit_info, unit_col, date_col, context="compare"))
        if unit_info["repeated"]:
            if not aggregate_units:
                raise ValueError(_repeated_units_error_message(unit_info, unit_col, date_col, context="compare"))
            work_rows, agg_summary = _aggregate_compare_units(rows_list, unit_info, unit_col, all_vars, group_col, date_col)
            if len(work_rows) < 3:
                raise ValueError(
                    f'Após agrupar por "{unit_col}", restaram apenas {len(work_rows)} unidade(s) experimental(is) distinta(s); '
                    'são necessárias pelo menos 3 unidades independentes para correlação e regressão.'
                )
    elif aggregate_units:
        raise ValueError("Selecione a coluna identificadora da unidade experimental para agregar subamostras antes da comparação.")

    n_work = len(work_rows)
    col_arrays: dict[str, np.ndarray] = {}
    col_masks: dict[str, np.ndarray] = {}
    for col in all_vars:
        arr = np.empty(n_work, dtype=float)
        mask = np.zeros(n_work, dtype=bool)
        for i, row in enumerate(work_rows):
            v = _numeric(row.get(col))
            if v is not None:
                arr[i] = v
                mask[i] = True
        col_arrays[col] = arr
        col_masks[col] = mask

    target_mask = col_masks[target]
    target_valid = col_arrays[target][target_mask]
    if target_valid.size == 0:
        raise ValueError(f'A variável "{target}" não possui valores numéricos válidos para comparação.')

    labels_all: list[str] = []
    groups_all: list[str] = []
    for i, row in enumerate(work_rows):
        labels_all.append(_unit_label(row, i, unit_col))
        g = _id_text(row.get(group_col)) if group_col else ""
        groups_all.append(g or "Geral")

    vmeta = variable_meta if isinstance(variable_meta, dict) else {}
    pairs = [
        _pair_correlation_from_arrays(
            col_arrays[pred], col_masks[pred], col_arrays[target], target_mask,
            labels_all, groups_all, pred, len(rows_list), n_work, bool(unit_col), vmeta,
        )
        for pred in clean_preds
    ]

    n_vars = len(all_vars)
    matrix: list[list[float | None]] = [[None] * n_vars for _ in range(n_vars)]
    for i, col_i in enumerate(all_vars):
        arr_i, mask_i = col_arrays[col_i], col_masks[col_i]
        vals_i = arr_i[mask_i]
        matrix[i][i] = 1.0 if vals_i.size >= 3 and np.ptp(vals_i) > 0 else None
        for j in range(i + 1, n_vars):
            col_j = all_vars[j]
            if i == 0:
                r_val = pairs[j - 1]["pearsonR"]
            else:
                both = mask_i & col_masks[col_j]
                if int(np.count_nonzero(both)) >= 3:
                    xs_ij = arr_i[both]
                    ys_ij = col_arrays[col_j][both]
                    if np.ptp(xs_ij) > 0 and np.ptp(ys_ij) > 0:
                        xc = xs_ij - float(np.mean(xs_ij))
                        yc = ys_ij - float(np.mean(ys_ij))
                        denom = math.sqrt(float(np.dot(xc, xc) * np.dot(yc, yc)))
                        r_val = _finite_or_none(max(-1.0, min(1.0, float(np.dot(xc, yc)) / denom))) if denom > 0 else None
                    else:
                        r_val = None
                else:
                    r_val = None
            matrix[i][j] = r_val
            matrix[j][i] = r_val

    group_summaries = []
    if group_col:
        grouped_indices: dict[str, list[int]] = defaultdict(list)
        for i, row in enumerate(work_rows):
            gname = _id_text(row.get(group_col)) or "Sem grupo"
            grouped_indices[gname].append(i)
        for gname, idxs in grouped_indices.items():
            idx_arr = np.asarray(idxs, dtype=int)
            var_stats = {}
            for col in all_vars:
                valid_vals = col_arrays[col][idx_arr][col_masks[col][idx_arr]]
                var_stats[col] = descriptive(valid_vals) if valid_vals.size else descriptive([])
            group_summaries.append({"group": gname, "n": len(idxs), "variables": var_stats})

    warnings = [
        "Correlação e regressão linear medem associação entre variáveis e não comprovam relação de causa e efeito."
    ]
    if agg_summary is not None:
        warnings.append(
            f'Agregação aplicada antes da comparação: {len(rows_list)} registros resumidos pela média em {n_work} unidades experimentais distintas ("{unit_col}").'
        )
    elif unit_col:
        warnings.append(
            f'Unidades conferidas por "{unit_col}": {n_work} unidade(s) experimental(is) distinta(s) em {len(rows_list)} registro(s).'
        )
    else:
        warnings.append(
            f'Nenhuma coluna identificadora da unidade foi selecionada na comparação: cada um dos {len(rows_list)} registros foi tratado como observação independente.'
        )
    if date_col and not unit_col:
        distinct_dates = {_id_text(r.get(date_col)) for r in work_rows if _id_text(r.get(date_col))}
        if len(distinct_dates) >= 2:
            warnings.append(
                f'A coluna de data "{date_col}" possui {len(distinct_dates)} datas distintas e nenhuma coluna de unidade foi informada; confirme se não há medidas repetidas no tempo.'
            )
    if any(0 < p["n"] < 15 for p in pairs):
        warnings.append(
            "Amostra pequena (n < 15): correlações e valores-p têm baixa estabilidade e sofrem influência de valores extremos. "
            "Avalie sempre os gráficos de dispersão e a correlação de Spearman (ρ)."
        )
    if group_col and len(group_summaries) >= 2:
        warnings.append(
            f'Os dados reúnem {len(group_summaries)} grupos em "{group_col}". '
            "Diferenças entre grupos podem gerar ou mascarar correlações no conjunto total; observe as cores por grupo nos gráficos de dispersão."
        )
    for p in pairs:
        if p["missing"] > 0:
            unit_noun = "unidade(s)" if unit_col else "registro(s)"
            warnings.append(
                f'Variável "{p["variable"]}": {p["missing"]} {unit_noun} sem par numérico válido foram omitidos apenas desta comparação par a par.'
            )
    warnings.extend(assess_response_suitability(target_valid, target, vmeta.get(target)))
    warnings.append(
        "Limites do método: apenas correlação de Pearson (r), correlação de Spearman (ρ) e regressão linear simples (y = ax + b) sobre unidades independentes; "
        "não inclui correlação para medidas repetidas, modelos mistos ou regressão múltipla."
    )

    target_meta = vmeta.get(target, {}) if isinstance(vmeta.get(target), dict) else {}
    return {
        "target": target,
        "targetUnit": str(target_meta.get("unit") or ""),
        "predictors": clean_preds,
        "groupColumn": group_col,
        "unitColumn": unit_col,
        "dateColumn": date_col,
        "alpha": alpha_num,
        "nRows": len(rows_list),
        "nUnits": unit_info["nDistinctUnits"] if unit_info is not None else None,
        "aggregatedByUnit": bool(agg_summary is not None),
        "aggregationSummary": agg_summary,
        "pairs": pairs,
        "groupSummaries": group_summaries,
        "matrixVariables": all_vars,
        "matrix": matrix,
        "warnings": warnings,
    }

# =============================================================================
# 6. INTERFACE DESKTOP NATIVA (AGROSTATAPP)
# =============================================================================

storage = sys.modules[__name__]

DESIGNS = {
    'dic': ('DIC', 'Inteiramente casualizado'),
    'dbc': ('DBC', 'Blocos completos ao acaso'),
    'factorial': ('Fatorial', 'Dois fatores em DIC ou DBC'),
    'dql': ('Quadrado latino', 'Controle por linhas e colunas'),
    'split': ('Parcelas subdivididas', 'Fator A na parcela; B na subparcela'),
}

DESIGN_HINTS = {
    'dic': (
        'Quando usar: ambiente homogêneo (casa de vegetação, estufa, viveiro ou talhão uniforme), '
        'onde os tratamentos (cultivares, doses, manejos, substratos etc.) são sorteados livremente entre as unidades. '
        'Aceita grupos com tamanhos iguais ou diferentes (exige pelo menos 2 tratamentos e graus de liberdade para o resíduo).'
    ),
    'dbc': (
        'Quando usar: campo ou área com variação conhecida em uma direção (declividade, fertilidade, textura, sombreamento). '
        'Cada bloco deve conter todos os tratamentos com o mesmo número de repetições (1 por bloco, ou repetição balanceada dentro do bloco).'
    ),
    'factorial': (
        'Quando usar: estudo simultâneo de dois fatores (Fator A e Fator B) para avaliar os efeitos principais '
        'e a interação A × B. Suporta exatamente dois fatores em esquema completo e balanceado (em DIC ou em blocos completos) '
        'e não realiza desdobramento automático da interação (efeitos simples).'
    ),
    'dql': (
        'Quando usar: controle simultâneo de duas fontes de variação perpendiculares (Linha e Coluna). '
        'Exige pelo menos 3 tratamentos e o mesmo número de linhas, colunas e tratamentos, sem repetir tratamento na mesma linha ou coluna.'
    ),
    'split': (
        'Quando usar: experimentos em blocos nos quais o Fator A é sorteado nas parcelas principais e o Fator B nas subparcelas '
        'dentro de cada parcela principal (exige arranjo completo e balanceado para dois fatores, sem desdobramento automático da interação). '
        'Utiliza dois erros distintos: Erro da parcela (para testar A) e Erro da subparcela (para testar B e A × B).'
    ),
}

DESIGN_OPTIONS = {
    'dic': {
        'short': 'DIC',
        'accessible': 'Sorteio livre dos tratamentos — DIC',
        'technical': 'Inteiramente casualizado',
        'description': 'DIC: tratamentos sorteados livremente em local ou ambiente uniforme (vasos, estufa, viveiro ou talhão homogêneo), sem formação de blocos.',
        'example': 'Exemplo: quatro doses de adubo sorteadas aleatoriamente entre 16 vasos uniformes.',
    },
    'dbc': {
        'short': 'DBC',
        'accessible': 'Tratamentos sorteados dentro de blocos — DBC',
        'technical': 'Blocos completos ao acaso',
        'description': 'DBC: cada bloco contém todos os tratamentos, controlando uma variação conhecida do campo (declive, solo, irrigação ou sombreamento).',
        'example': 'Exemplo: quatro cultivares distribuídas em cada um dos quatro blocos.',
    },
    'factorial': {
        'short': 'Fatorial',
        'accessible': 'Combinação de dois fatores — Fatorial',
        'technical': 'Fatorial com dois fatores (em DIC ou DBC)',
        'description': 'Fatorial: avalia dois fatores (Fator A e Fator B) e sua interação A × B em todas as combinações, em sorteio livre (DIC) ou dentro de blocos (DBC).',
        'example': 'Exemplo: três doses de nitrogênio combinadas com duas cultivares, em 4 blocos completos.',
    },
    'dql': {
        'short': 'Quadrado latino',
        'accessible': 'Controle por linhas e colunas — Quadrado latino',
        'technical': 'Quadrado latino (DQL)',
        'description': 'Quadrado latino (DQL): controla duas variações perpendiculares ao mesmo tempo (linhas e colunas), com nº igual de linhas, colunas e tratamentos (mínimo 3).',
        'example': 'Exemplo: cinco espaçamentos dispostos em grade 5 × 5 sem repetir tratamento na mesma linha ou coluna.',
    },
    'split': {
        'short': 'Parcelas subdivididas',
        'accessible': 'Parcelas maiores divididas em parcelas menores — Parcelas subdivididas',
        'technical': 'Parcelas subdivididas (Split-plot em blocos)',
        'description': 'Parcelas subdivididas: dentro de blocos, um fator ocupa as parcelas maiores e o outro ocupa as subdivisões internas dessas parcelas.',
        'example': 'Exemplo: lâminas de irrigação nas áreas maiores e cultivares nas divisões internas.',
    },
}

ROLE_FIELD_NAMES = {
    'response': 'variável resposta',
    'treatment': 'tratamento',
    'block': 'bloco',
    'factorA': 'Fator A (parcela)',
    'factorB': 'Fator B (subparcela)',
    'row': 'linha do quadrado latino',
    'column': 'coluna do quadrado latino',
    'date': 'data de avaliação',
    'unit': 'unidade experimental',
}

ROLE_HINTS = {
    'response': 'Coluna numérica medida nas unidades experimentais (ex.: Produtividade (kg/ha), Altura (cm), Massa fresca (g), Brix).',
    'treatment': 'Tratamentos são as condições comparadas: cultivares, doses, produtos, manejos ou outras condições do ensaio.',
    'block': 'Blocos controlam uma variação conhecida do campo (solo, declive, irrigação); cada bloco contém os tratamentos completos.',
    'factorA': 'Primeiro fator comparado; em parcelas subdivididas, é aplicado nas áreas maiores.',
    'factorB': 'Segundo fator comparado; em parcelas subdivididas, é aplicado nas divisões dessas áreas.',
    'row': 'Coluna que identifica a linha física da grade no quadrado latino.',
    'column': 'Coluna que identifica a coluna física da grade no quadrado latino.',
    'date': 'Coluna opcional com datas de avaliação para detectar medidas repetidas ou associação com tratamentos.',
    'unit': 'Identificador exclusivo de cada parcela, vaso, planta ou amostra independente (ex.: P01, 001, Planta-1).',
}

COLORS = ['#426f53', '#b4c977', '#d3ad75', '#79a39b', '#a09bc3', '#cb9274']


def numeric(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(float(value)) else None
    text = str(value).strip()
    if not text:
        return None
    converted = storage.numeric_value(text)
    if isinstance(converted, (int, float)) and not isinstance(converted, bool):
        return float(converted) if math.isfinite(float(converted)) else None
    try:
        result = float(text.replace(',', '.'))
        return result if math.isfinite(result) else None
    except ValueError:
        return None


def fmt(value, digits=2):
    if value is None:
        return '—'
    if isinstance(value, (int, float, np.number)) and not isinstance(value, bool):
        if not math.isfinite(float(value)):
            return '—'
        return f'{float(value):,.{digits}f}'.replace(',', '_').replace('.', ',').replace('_', '.')
    return str(value)


def pformat(value):
    return '—' if value is None else '< 0,0001' if value < .0001 else fmt(value, 4)


def extract_unit(column_name: str) -> str:
    """Extrai a unidade explícita entre parênteses no cabeçalho da coluna, sem inventar unidades."""
    unit = storage.extract_unit_from_header(column_name)
    return unit if unit else 'Não informada na planilha'


def safe_filename(name: str, fallback: str = 'AgroStat') -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', '_', str(name or '').strip()).strip(' .')
    return cleaned or fallback


def suggest_design_from_answers(factors_choice: str, field_control: str) -> dict:
    """Sugere um delineamento experimental a partir de respostas simples sobre a organização no campo, sem aplicá-lo automaticamente."""
    f_choice = (factors_choice or '').strip()
    ctrl = (field_control or '').strip()
    if f_choice == 'one':
        if ctrl == 'uniform':
            return {
                'ready': True,
                'design': 'dic',
                'factorialBlocks': False,
                'title': 'Sugestão: Sorteio livre dos tratamentos — DIC (Inteiramente casualizado)',
                'message': 'Como o local ou ambiente foi uniforme e os tratamentos foram sorteados livremente sem blocos, o modelo indicado é o DIC.',
            }
        if ctrl == 'one_gradient':
            return {
                'ready': True,
                'design': 'dbc',
                'factorialBlocks': False,
                'title': 'Sugestão: Tratamentos sorteados dentro de blocos — DBC (Blocos completos)',
                'message': 'Cada bloco completo contém todos os tratamentos e ajuda a controlar uma direção de variação da área.',
            }
        if ctrl == 'two_gradients':
            return {
                'ready': True,
                'design': 'dql',
                'factorialBlocks': False,
                'title': 'Sugestão: Controle por linhas e colunas — Quadrado latino (DQL)',
                'message': 'Quando há controle em duas direções cruzadas (linhas e colunas), cada tratamento aparece uma vez em cada linha e coluna.',
            }
        return {
            'ready': False,
            'design': None,
            'factorialBlocks': None,
            'title': 'Falta esclarecer como o ambiente foi controlado',
            'message': 'Para sugerir entre DIC, DBC e Quadrado latino, é preciso esclarecer se a área era uniforme (sorteio livre), se houve blocos em uma direção ou se houve grade em linhas e colunas.',
        }
    if f_choice == 'two':
        if ctrl == 'uniform_all':
            return {
                'ready': True,
                'design': 'factorial',
                'factorialBlocks': False,
                'title': 'Sugestão: Combinação de dois fatores — Fatorial em DIC (sem blocos)',
                'message': 'As combinações entre Fator A e Fator B foram sorteadas livremente em ambiente uniforme.',
            }
        if ctrl == 'blocks_all':
            return {
                'ready': True,
                'design': 'factorial',
                'factorialBlocks': True,
                'title': 'Sugestão: Combinação de dois fatores — Fatorial em blocos (DBC)',
                'message': 'Todas as combinações entre Fator A e Fator B estão completas dentro de cada bloco.',
            }
        if ctrl == 'split_areas':
            return {
                'ready': True,
                'design': 'split',
                'factorialBlocks': True,
                'title': 'Sugestão: Parcelas maiores divididas em parcelas menores — Parcelas subdivididas',
                'message': 'Dentro de blocos, um fator foi instalado nas áreas maiores (parcela principal) e o segundo foi sorteado nas divisões internas dessas áreas (subparcelas).',
            }
        return {
            'ready': False,
            'design': None,
            'factorialBlocks': None,
            'title': 'Falta esclarecer como os dois fatores foram distribuídos no campo',
            'message': 'Esclareça se as combinações A × B foram sorteadas juntas em ambiente uniforme (Fatorial em DIC), dentro de blocos (Fatorial em DBC), ou se um fator ocupou parcelas maiores divididas para o segundo fator (Parcelas subdivididas).',
        }
    return {
        'ready': False,
        'design': None,
        'factorialBlocks': None,
        'title': 'Falta esclarecer o que foi combinado no ensaio',
        'message': 'Informe primeiro se o experimento avaliou 1 grupo de tratamentos (ex.: só cultivares ou só doses) ou a combinação de 2 fatores ao mesmo tempo.',
    }


def parse_pasted_treatment_lines(raw_text: str, existing_items: list[str] | None = None) -> dict:
    """Lê nomes colados (um por linha), preservando hífens e zeros à esquerda e sinalizando vazios e duplicados."""
    base = [str(item).strip() for item in (existing_items or []) if str(item).strip()]
    seen = set(base)
    valid = []
    empty_lines = []
    duplicates = []
    for idx, line in enumerate(str(raw_text or '').splitlines(), start=1):
        cleaned = line.strip()
        if not cleaned:
            empty_lines.append(idx)
            continue
        if cleaned in seen:
            duplicates.append(cleaned)
            continue
        seen.add(cleaned)
        valid.append(cleaned)
    return {
        'valid': valid,
        'emptyLines': empty_lines,
        'duplicates': duplicates,
        'merged': base + valid,
    }


def validate_treatment_items(items: list[str], design: str = 'dbc', label: str = 'tratamento') -> list[str]:
    """Devolve erros de validação claros para listas interativas de tratamentos/níveis antes de gerar o plano."""
    warnings_out = []
    seen = set()
    dups = []
    empties = 0
    cleaned = []
    for item in items:
        txt = str(item or '').strip()
        if not txt:
            empties += 1
            continue
        if txt in seen:
            dups.append(txt)
        seen.add(txt)
        cleaned.append(txt)
    if empties:
        warnings_out.append(f'Há {empties} nome(s) vazio(s) na lista de {label}.')
    if dups:
        warnings_out.append(f'Nomes duplicados em {label}: {", ".join(dict.fromkeys(dups))}. Cada nível precisa de nome único.')
    min_req = 3 if design == 'dql' and label == 'tratamento' else 2
    if len(set(cleaned)) < min_req:
        warnings_out.append(f'Cadastre pelo menos {min_req} níveis distintos para {label}.')
    return warnings_out


def analyze_config_field_issues(dataset: dict, config: dict) -> dict[str, str]:
    """Valida os campos de análise selecionados e devolve erros para exibir junto a cada campo/etapa."""
    issues: dict[str, str] = {}
    columns = list(dataset.get('columns', []))
    rows = list(dataset.get('rows', []))
    meta = dataset.get('meta', {})
    roles = meta.get('columnRoles', {})
    design = config.get('design') if config.get('design') in DESIGNS else 'dic'

    resp = str(config.get('response') or '').strip()
    if not resp or resp not in columns:
        issues['response'] = 'Escolha uma variável resposta numérica para avaliar (ex.: Produtividade, Peso, Altura).'
    else:
        valid_resp = sum(1 for r in rows if numeric(r.get(resp)) is not None)
        if valid_resp < 2:
            issues['response'] = f'A coluna "{resp}" possui menos de 2 valores numéricos válidos. Confira na aba Dados ou selecione outra variável.'
        elif roles.get(resp) in {'unit', 'date'}:
            issues['response'] = f'A coluna "{resp}" está marcada como identificador/data. Confirme em Opções avançadas se ela é realmente uma medida resposta.'

    active_fields = (
        ['treatment'] if design == 'dic' else
        ['treatment', 'block'] if design == 'dbc' else
        ['treatment', 'row', 'column'] if design == 'dql' else
        ['factorA', 'factorB', 'block'] if (design == 'split' or (design == 'factorial' and config.get('factorialBlocks'))) else
        ['factorA', 'factorB']
    )

    used_cols: dict[str, str] = {}
    if resp and resp in columns:
        used_cols[resp] = 'response'

    level_counts: dict[str, int] = {}
    for fk in active_fields:
        col = str(config.get(fk) or '').strip()
        if not col or col not in columns:
            issues[fk] = f'Selecione qual coluna da planilha representa {ROLE_FIELD_NAMES.get(fk, fk)}.'
            continue
        if col in used_cols:
            other = ROLE_FIELD_NAMES.get(used_cols[col], used_cols[col])
            issues[fk] = f'A coluna "{col}" já foi escolhida como {other}. Escolha outra coluna.'
            continue
        used_cols[col] = fk
        lvl_summary = storage.summarize_factor_levels(rows, col)
        level_counts[fk] = lvl_summary['uniqueCount']
        min_req = 3 if (design == 'dql' and fk in {'treatment', 'row', 'column'}) else 2
        if lvl_summary['uniqueCount'] < min_req:
            if design == 'dql':
                issues[fk] = f'O Quadrado latino exige pelo menos 3 valores distintos em "{col}" (encontrados: {lvl_summary["uniqueCount"]}).'
            else:
                issues[fk] = f'"{col}" precisa ter pelo menos 2 valores distintos para comparação (encontrados: {lvl_summary["uniqueCount"]}).'
        elif lvl_summary['missingCount'] > 0:
            issues[fk] = f'Há {lvl_summary["missingCount"]} registro(s) sem preenchimento em "{col}". Preencha na aba Dados para não perder linhas.'

    if design == 'dql' and all(k in level_counts for k in ('treatment', 'row', 'column')):
        nt, nr, nc = level_counts['treatment'], level_counts['row'], level_counts['column']
        if len({nt, nr, nc}) > 1:
            issues['design'] = (
                f'No Quadrado latino (DQL), o nº de tratamentos ({nt}), linhas ({nr}) e colunas ({nc}) precisa ser igual.'
            )

    if design in ('factorial', 'split') and 'factorA' not in issues and 'factorB' not in issues:
        fa, fb = str(config.get('factorA') or ''), str(config.get('factorB') or '')
        combo_info = storage.summarize_factorial_combinations(rows, fa, fb)
        if combo_info['observedComboCount'] < combo_info['expectedComboCount']:
            issues.setdefault(
                'design',
                f'Foram observadas {combo_info["observedComboCount"]} de {combo_info["expectedComboCount"]} combinações esperadas entre {fa} e {fb}. '
                'O esquema fatorial atual exige todas as combinações preenchidas.'
            )

    unit_col = str(config.get('unit') or '').strip()
    date_col = str(config.get('date') or '').strip()
    if unit_col and unit_col in columns:
        if unit_col in used_cols:
            other = ROLE_FIELD_NAMES.get(used_cols[unit_col], used_cols[unit_col])
            issues['unit'] = f'A unidade experimental ("{unit_col}") não pode ser a mesma coluna selecionada como {other}.'
        else:
            seen_units = set()
            repeated_units = []
            dates_by_unit: dict[str, set[str]] = {}
            blank_date_units = set()
            missing_unit = 0
            for r in rows:
                uid = storage._id_text(r.get(unit_col))
                if not uid:
                    missing_unit += 1
                    continue
                if uid in seen_units and uid not in repeated_units:
                    repeated_units.append(uid)
                seen_units.add(uid)
                if date_col and date_col in columns:
                    dt = storage._id_text(r.get(date_col))
                    if dt:
                        dates_by_unit.setdefault(uid, set()).add(dt)
                    else:
                        blank_date_units.add(uid)
            multi_date = [u for u, dts in dates_by_unit.items() if len(dts) > 1 or (dts and u in blank_date_units)]
            if missing_unit:
                issues['unit'] = f'Falta o identificador da unidade "{unit_col}" em {missing_unit} linha(s).'
            elif multi_date:
                issues['unit'] = (
                    f'A coluna "{unit_col}" possui avaliações em várias datas ({date_col}) para {len(multi_date)} unidade(s). '
                    'Filtre uma única data antes de executar a ANOVA comum.'
                )
            elif repeated_units and not config.get('aggregate'):
                issues['unit'] = (
                    f'Identificadores repetidos em "{unit_col}" ({len(rows)} linhas para {len(seen_units)} unidades; ex.: {", ".join(repeated_units[:3])}). '
                    'Marque "Agrupar subamostras pela média" ou confira os identificadores na aba Dados.'
                )
    if config.get('aggregate') and (not unit_col or unit_col not in columns):
        issues['unit'] = 'Selecione qual coluna identifica a unidade experimental para agrupar subamostras pela média.'

    # Quando faltam na planilha colunas estruturais exigidas pelo delineamento escolhido, explica com clareza
    if design != 'dic' and any(k in issues and not str(config.get(k) or '').strip() for k in active_fields):
        ds_name = dataset.get('name', 'atual')
        issues.setdefault(
            'design',
            f'Esta planilha ("{ds_name}") não possui as colunas exigidas pelo modelo {DESIGN_OPTIONS[design]["short"]} '
            '(como blocos, segundo fator ou linhas/colunas). Se o ensaio teve apenas 1 fator sem blocos, use "Sorteio livre dos tratamentos — DIC", '
            f'ou carregue um exemplo pronto de {DESIGN_OPTIONS[design]["short"]}.'
        )

    # Verificação completa do modelo/balanceamento antes da execução, para que DBC, Fatorial, DQL ou Parcelas subdivididas incompletos sejam apontados na própria tela
    if not issues and 0 < len(rows) <= 2500:
        try:
            rows_check = rows
            cfg_check = dict(config)
            if cfg_check.get('aggregate'):
                rows_check, _ = storage.aggregate_by_unit(rows_check, cfg_check)
                cfg_check['aggregated'] = True
            else:
                cfg_check['aggregated'] = False
            analyze(rows_check, cfg_check)
        except ValueError as exc:
            issues['design'] = str(exc)

    return issues


def build_pre_analysis_summary(dataset: dict, config: dict) -> str:
    """Monta uma frase simples de resumo pré-análise com variável, comparação, modelo, blocos e unidades."""
    columns = dataset.get('columns', [])
    rows = dataset.get('rows', [])
    design = config.get('design') if config.get('design') in DESIGNS else 'dic'
    resp = str(config.get('response') or '').strip()
    meta_vars = dataset.get('meta', {}).get('variables', {})
    unit_meta = str((meta_vars.get(resp, {}) or {}).get('unit') or storage.extract_unit_from_header(resp) or '').strip()
    if resp:
        if unit_meta and f'({unit_meta})' not in resp:
            var_part = f'{resp} ({unit_meta})'
        elif unit_meta:
            var_part = resp
        else:
            var_part = f'{resp} (unidade não informada)'
    else:
        var_part = 'variável resposta ainda não escolhida'

    if design in ('factorial', 'split'):
        fa = str(config.get('factorA') or '').strip() or 'Fator A'
        fb = str(config.get('factorB') or '').strip() or 'Fator B'
        if fa in columns and fb in columns and fa != fb:
            combo = storage.summarize_factorial_combinations(rows, fa, fb)
            comp_part = f'{fa} × {fb} ({len(combo["levelsA"])} × {len(combo["levelsB"])} = {combo["observedComboCount"]} combinações)'
        else:
            comp_part = f'{fa} × {fb}'
    else:
        tr = str(config.get('treatment') or '').strip() or 'Tratamento'
        if tr in columns:
            tr_sum = storage.summarize_factor_levels(rows, tr)
            comp_part = f'{tr} ({tr_sum["uniqueCount"]} tratamentos)'
        else:
            comp_part = tr

    if design == 'factorial':
        model_part = 'Fatorial em blocos (DBC)' if config.get('factorialBlocks') else 'Fatorial em DIC (sem blocos)'
    else:
        info = DESIGN_OPTIONS[design]
        model_part = f'{info["short"]} ({info["technical"]})'

    details = []
    if design in ('dbc', 'split') or (design == 'factorial' and config.get('factorialBlocks')):
        blk = str(config.get('block') or '').strip()
        if blk in columns:
            blk_cnt = storage.summarize_factor_levels(rows, blk)['uniqueCount']
            details.append(f'{blk_cnt} bloco(s)')

    unit_col = str(config.get('unit') or '').strip()
    if unit_col and unit_col in columns:
        u_cnt = storage.summarize_factor_levels(rows, unit_col)['uniqueCount']
        if config.get('aggregate'):
            details.append(f'{u_cnt} unidades experimentais (média de {len(rows)} registros)')
        elif u_cnt != len(rows):
            details.append(f'{u_cnt} unidades distintas em {len(rows)} registros')
        else:
            details.append(f'{u_cnt} unidades experimentais')
    else:
        details.append(f'{len(rows)} unidades experimentais (registros)')

    suffix = f", com {' e '.join(details)}." if details else '.'
    return f'Você vai analisar {var_part}, comparando {comp_part}, pelo modelo {model_part}{suffix}'


def default_config(dataset):
    columns = dataset['columns']
    meta = dataset.get('meta', {})
    roles = meta.get('columnRoles', {})
    profiles = storage.inspect_columns(
        columns, dataset.get('rows', []),
        existing_roles=roles,
        derived_groups=meta.get('derivedGroups', {}),
    )
    by_role = {}
    for prof in profiles:
        by_role.setdefault(prof['suggestedRole'], []).append(prof['name'])

    def pick(meta_name, role_name, *fallback_names, forbidden=()):
        choice = meta.get(meta_name)
        if choice in columns and choice not in forbidden:
            return choice
        for cand in by_role.get(role_name, []):
            if cand not in forbidden:
                return cand
        return next((c for c in fallback_names if c in columns and c not in forbidden), '')

    resp = pick('defaultResponse', 'response', 'Resposta', 'Produtividade (kg/ha)', 'Peso (kg)')
    treat = pick('defaultTreatment', 'treatment', 'Tratamento', 'Cultivar', forbidden={resp})
    block = pick('defaultBlock', 'block', 'Bloco', forbidden={resp, treat})
    fa = pick('defaultFactorA', 'factorA', 'Fator A', forbidden={resp, block})
    fb = pick('defaultFactorB', 'factorB', 'Fator B', forbidden={resp, block, fa})
    row_c = pick('defaultRow', 'row', 'Linha', forbidden={resp, treat})
    col_c = pick('defaultColumn', 'column', 'Coluna', forbidden={resp, treat, row_c})
    date_c = pick('defaultDate', 'date', 'Data', 'Data de avaliação', forbidden={resp})
    unit_c = pick('idColumn', 'unit', 'Parcela', 'Planta', 'ID', forbidden={resp})

    return {
        'design': meta.get('design') if meta.get('design') in DESIGNS else 'dic',
        'response': resp,
        'treatment': treat,
        'block': block,
        'factorA': fa,
        'factorB': fb,
        'row': row_c,
        'column': col_c,
        'date': date_c,
        'unit': unit_c,
        'alpha': .05,
        'factorialBlocks': bool(meta.get('factorialBlocks', meta.get('design') == 'factorial')),
        'aggregate': False,
    }


def _sanitize_experiment_config(dataset: dict, cfg: dict) -> dict:
    """Corrige os mapeamentos de papéis estruturais caso colunas de resposta/leitura/unidade/data tenham sido salvas neles por engano."""
    defaults = default_config(dataset)
    meta = dataset.get('meta', {})
    roles = meta.get('columnRoles', {})
    derived = set(meta.get('derivedGroups', {})) | set(meta.get('derivedConversions', {}))
    non_structural_roles = {'response', 'reading', 'unit', 'date'}
    for k in ('treatment', 'block', 'factorA', 'factorB', 'row', 'column'):
        col = str(cfg.get(k) or '').strip()
        if col and (col not in dataset['columns'] or col in derived or roles.get(col) in non_structural_roles):
            cfg[k] = defaults.get(k, '')
    for k in ('block', 'row', 'column'):
        if cfg.get(k) and cfg.get(k) == cfg.get('treatment'):
            cfg[k] = defaults.get(k, '')
    if cfg.get('factorB') and cfg.get('factorB') == cfg.get('factorA'):
        cfg['factorB'] = defaults.get('factorB', '')
    if cfg.get('aggregate'):
        unit_col = str(cfg.get('unit') or '').strip()
        if not unit_col or unit_col not in dataset['columns']:
            cfg['aggregate'] = False
        else:
            u_sum = storage.summarize_factor_levels(dataset.get('rows', []), unit_col)
            if u_sum['validCount'] <= u_sum['uniqueCount']:
                cfg['aggregate'] = False
    design = cfg.get('design', 'dic')
    req_by_design = {
        'dic': ('treatment',),
        'dbc': ('treatment', 'block'),
        'factorial': ('factorA', 'factorB', 'block') if cfg.get('factorialBlocks') else ('factorA', 'factorB'),
        'dql': ('treatment', 'row', 'column'),
        'split': ('factorA', 'factorB', 'block'),
    }
    if design in req_by_design and any(not str(cfg.get(k) or '').strip() for k in req_by_design[design]):
        cfg['design'] = defaults.get('design', 'dic')
    return cfg


def _make_experiment(dataset, config=None, confirmed=False, variable=''):
    ds = deepcopy(dataset)
    ds.setdefault('id', 'exp-' + datetime.now().strftime('%Y%m%d%H%M%S%f'))
    meta = ds.setdefault('meta', {})
    storage._ensure_variable_defs(ds['columns'], ds['rows'], meta)
    cfg = _sanitize_experiment_config(ds, {**default_config(ds), **(config or {})})
    if cfg.get('design') not in DESIGNS:
        cfg['design'] = 'dic'
    var = variable if variable in ds['columns'] else (cfg.get('response') or ds['columns'][0])
    return {
        'id': ds['id'],
        'dataset': ds,
        'config': cfg,
        'confirmed': bool(confirmed),
        'variable': var,
        'result': None,
        'aggregation_summary': None,
        'compare_predictors': None,
        'compare_focus': '',
        'compare_group': None,
        'compare_unit': None,
        'compare_aggregate': False,
        'compare_date_filter': '',
        'compare_cache_key': None,
        'compare_result': None,
        'revision': 0,
    }


class ScrollArea(ttk.Frame):
    def __init__(self, parent, padding=(26, 22, 26, 24)):
        super().__init__(parent, style='Main.TFrame')
        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0, borderwidth=0)
        scrollbar = ttk.Scrollbar(self, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.canvas.pack(side='left', fill='both', expand=True)
        scrollbar.pack(side='right', fill='y')
        self.body = ttk.Frame(self.canvas, style='Main.TFrame', padding=padding)
        self.window = self.canvas.create_window((0, 0), window=self.body, anchor='nw')
        self.body.bind('<Configure>', lambda _: self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.canvas.bind('<Configure>', lambda e: self.canvas.itemconfigure(self.window, width=e.width))


class AgroStatApp(tk.Tk):
    def __init__(self, data_directory: Path | str | None = None):
        super().__init__()
        self.title('AgroStat Desktop · Estatística experimental agrícola')
        sw = max(1024, self.winfo_screenwidth())
        sh = max(700, self.winfo_screenheight())
        w = min(1340, max(920, sw - 60))
        h = min(860, max(600, sh - 80))
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 3)
        self.geometry(f'{w}x{h}+{x}+{y}')
        self.minsize(min(940, sw - 40), min(600, sh - 60))
        self.configure(background=BG)
        self.fonts = apply_theme(self)
        self.fontfamily = self.fonts['body'][0]
        self.data_directory = Path(data_directory or Path.home() / 'AgroStat')
        self.data_directory.mkdir(parents=True, exist_ok=True)
        self.autosave_path = self.data_directory / 'ultimo_projeto.agrostat.json'
        self.project_path = None
        self.last_saved_info = f'Recuperação automática ativa em: {self.autosave_path}'

        initial_exp = _make_experiment(storage.coffee_dataset())
        self.experiments = [initial_exp]
        self.active_exp_id = initial_exp['id']

        self.view = 'overview'
        self.data_page = 0
        self.page_size = 100
        self.all_columns = False
        self.figures = []
        self.plot_canvases = []
        self.result_queue = queue.Queue()
        self.busy = False
        self.advanced_open = False
        self.wizard_open = False
        self.wizard_factors = 'unsure'
        self.wizard_control = 'unsure'
        self.show_diagnostics_details = True
        self.show_holm_table = True
        self.analysis_inline_alert = ''
        self.plan_rows = []
        self.plan_output_panel = None
        self.plan_paste_open = False
        self._updating_plan_ui = False
        self.plan_config = {
            'design': 'dbc',
            'crop': 'Soja',
            'experimentName': 'Novo ensaio planejado',
            'experimentalUnit': 'Parcela de campo',
            'treatmentLabel': 'Tratamento',
            'factorALabel': 'Fator A',
            'factorBLabel': 'Fator B',
            'responseLabel': 'Produtividade (kg/ha)',
            'treatments': ['Testemunha', 'Tratamento 1', 'Tratamento 2', 'Tratamento 3'],
            'blocks': 4,
            'repetitions': 4,
            'levelsA': ['Nível A1', 'Nível A2'],
            'levelsB': ['Nível B1', 'Nível B2', 'Nível B3'],
            'seed': '2026',
            'factorialBlocks': True,
        }
        self.restore_warning = ''
        if self.autosave_path.exists():
            try:
                self.apply_project(storage.load_project(self.autosave_path))
            except (ValueError, OSError, TypeError, KeyError) as exc:
                self.restore_warning = f'Não foi possível restaurar o último projeto: {exc}'
        self._shell()
        self._menu()
        self.show_view('overview')
        self._poll_after_id = self.after(120, self.poll_results)
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.bind_all('<MouseWheel>', self.wheel)
        self.bind_all('<Button-4>', lambda e: self.wheel(e, -1))
        self.bind_all('<Button-5>', lambda e: self.wheel(e, 1))
        self.bind('<Control-o>', lambda _: self.open_file())
        self.bind('<Control-s>', lambda _: self.save_project())
        self.bind('<Control-Shift-S>', lambda _: self.save_project(True))
        if self.restore_warning:
            self.after(200, lambda: messagebox.showwarning('Restauração', self.restore_warning, parent=self))

    @property
    def active_experiment(self) -> dict:
        for exp in self.experiments:
            if exp['id'] == self.active_exp_id:
                return exp
        self.active_exp_id = self.experiments[0]['id']
        return self.experiments[0]

    @property
    def dataset(self) -> dict:
        return self.active_experiment['dataset']

    @dataset.setter
    def dataset(self, value: dict):
        self.active_experiment['dataset'] = value

    @property
    def config(self) -> dict:
        return self.active_experiment['config']

    @config.setter
    def config(self, value: dict):
        self.active_experiment['config'] = value

    @property
    def confirmed(self) -> bool:
        return self.active_experiment['confirmed']

    @confirmed.setter
    def confirmed(self, value: bool):
        self.active_experiment['confirmed'] = bool(value)

    @property
    def variable(self) -> str:
        return self.active_experiment['variable']

    @variable.setter
    def variable(self, value: str):
        self.active_experiment['variable'] = value

    @property
    def result(self):
        return self.active_experiment['result']

    @result.setter
    def result(self, value):
        self.active_experiment['result'] = value

    @property
    def revision(self) -> int:
        return self.active_experiment['revision']

    @revision.setter
    def revision(self, value: int):
        self.active_experiment['revision'] = int(value)

    @property
    def aggregation_summary(self):
        return self.active_experiment.get('aggregation_summary')

    @aggregation_summary.setter
    def aggregation_summary(self, value):
        self.active_experiment['aggregation_summary'] = value

    @property
    def compare_predictors(self):
        return self.active_experiment.get('compare_predictors')

    @compare_predictors.setter
    def compare_predictors(self, value):
        self.active_experiment['compare_predictors'] = value

    @property
    def compare_focus(self) -> str:
        return self.active_experiment.get('compare_focus', '')

    @compare_focus.setter
    def compare_focus(self, value: str):
        self.active_experiment['compare_focus'] = value

    @property
    def compare_group(self):
        return self.active_experiment.get('compare_group')

    @compare_group.setter
    def compare_group(self, value):
        self.active_experiment['compare_group'] = value

    @property
    def compare_unit(self):
        return self.active_experiment.get('compare_unit')

    @compare_unit.setter
    def compare_unit(self, value):
        self.active_experiment['compare_unit'] = value

    @property
    def compare_aggregate(self) -> bool:
        return bool(self.active_experiment.get('compare_aggregate', False))

    @compare_aggregate.setter
    def compare_aggregate(self, value: bool):
        self.active_experiment['compare_aggregate'] = bool(value)

    @property
    def compare_date_filter(self) -> str:
        return str(self.active_experiment.get('compare_date_filter', '') or '')

    @compare_date_filter.setter
    def compare_date_filter(self, value: str):
        self.active_experiment['compare_date_filter'] = str(value or '')

    @property
    def compare_result(self):
        return self.active_experiment.get('compare_result')

    @compare_result.setter
    def compare_result(self, value):
        self.active_experiment['compare_result'] = value

    def _variable_meta(self, col_name: str) -> dict:
        meta = self.dataset.get('meta', {}).get('variables', {})
        info = dict(meta.get(col_name, {}))
        unit = info.get('unit') or storage.extract_unit_from_header(col_name)
        return {
            'label': info.get('label') or col_name,
            'unit': unit,
            'description': info.get('description') or '',
            'scaleType': info.get('scaleType') or 'continuous',
        }

    def display_unit(self, col_name: str) -> str:
        unit = self._variable_meta(col_name).get('unit', '').strip()
        return unit if unit else 'Não informada na planilha'

    def _axis_label(self, col_name: str) -> str:
        unit = self._variable_meta(col_name).get('unit', '').strip()
        if not unit:
            return col_name
        if f'({unit})' in col_name:
            return col_name
        return f'{col_name} ({unit})'

    def _shell(self):
        sidebar = tk.Frame(self, bg=FOREST, width=242)
        sidebar.pack(side='left', fill='y')
        sidebar.pack_propagate(False)
        tk.Label(sidebar, text='AgroStat.', bg=FOREST, fg=WHITE,
                 font=(self.fontfamily, 25, 'bold'), anchor='w').pack(fill='x', padx=20, pady=(22, 0))
        tk.Label(sidebar, text='ESTATÍSTICA EXPERIMENTAL', bg=FOREST, fg='#c3d69b',
                 font=(self.fontfamily, 9), anchor='w').pack(fill='x', padx=21, pady=(2, 18))

        exp_box = tk.Frame(sidebar, bg='#133228', padx=12, pady=10)
        exp_box.pack(fill='x', padx=12, pady=(0, 14))
        tk.Label(exp_box, text='EXPERIMENTO ATIVO', bg='#133228', fg='#91ac95',
                 font=(self.fontfamily, 8, 'bold'), anchor='w').pack(fill='x')
        self.workspace_crop_label = tk.Label(exp_box, text=self.dataset.get('crop', 'Cultura agrícola').upper(),
                                             bg='#133228', fg=ACCENT, font=(self.fontfamily, 8, 'bold'), anchor='w')
        self.workspace_crop_label.pack(fill='x', pady=(4, 0))
        self.workspace_label = tk.Label(exp_box, text=self.dataset['name'], wraplength=192,
                                        bg='#133228', fg=WHITE, font=(self.fontfamily, 10, 'bold'), anchor='w', justify='left')
        self.workspace_label.pack(fill='x', pady=(2, 8))

        self.exp_switch_var = tk.StringVar()
        self.exp_switch_box = ttk.Combobox(exp_box, textvariable=self.exp_switch_var, state='readonly', width=24)
        self.exp_switch_box.pack(fill='x', pady=(0, 8))
        self.exp_switch_box.bind('<<ComboboxSelected>>', lambda _: self._on_switch_combo())

        exp_btns = tk.Frame(exp_box, bg='#133228')
        exp_btns.pack(fill='x')
        tk.Button(exp_btns, text='+ Novo', command=self.new_experiment_dialog, relief='flat', borderwidth=0,
                  bg=ACCENT, fg=FOREST, font=(self.fontfamily, 9, 'bold'), padx=8, pady=4, cursor='hand2').pack(side='left', padx=(0, 5))
        tk.Button(exp_btns, text='Ficha', command=self.edit_details, relief='flat', borderwidth=0,
                  bg='#2b5740', fg=WHITE, font=(self.fontfamily, 9), padx=8, pady=4, cursor='hand2').pack(side='left', padx=(0, 5))
        self.remove_exp_btn = tk.Button(exp_btns, text='Fechar', command=self.remove_active_experiment, relief='flat', borderwidth=0,
                                        bg='#2b5740', fg='#f0c9bf', font=(self.fontfamily, 9), padx=8, pady=4, cursor='hand2')
        self.remove_exp_btn.pack(side='left')

        self.nav_buttons = {}
        nav_items = [
            ('overview', '1. Visão geral e variáveis'),
            ('data', '2. Dados, colunas e leitura'),
            ('analysis', '3. Análise estatística (ANOVA)'),
            ('compare', '4. Comparar variáveis'),
            ('planner', '5. Planejar ensaio'),
            ('guide', '6. Guia de campo'),
        ]
        for key, name in nav_items:
            button = tk.Button(
                sidebar, text=name, command=lambda k=key: self.show_view(k), anchor='w',
                relief='flat', borderwidth=0, bg=FOREST, fg='#d6e1d4', activebackground='#31583f',
                activeforeground=WHITE, font=(self.fontfamily, 10), padx=16, pady=11, cursor='hand2'
            )
            button.pack(fill='x', padx=12, pady=2)
            self.nav_buttons[key] = button

        bottom = tk.Frame(sidebar, bg=FOREST)
        bottom.pack(side='bottom', fill='x', padx=20, pady=18)
        tk.Label(bottom, text='QUALQUER CULTURA · LOCAL', bg=FOREST, fg='#c3d69b', font=(self.fontfamily, 8, 'bold')).pack(anchor='w')
        tk.Label(bottom, text='Funciona sem internet\nMúltiplos experimentos por projeto', justify='left',
                 bg=FOREST, fg='#9ab29e', font=(self.fontfamily, 9)).pack(anchor='w', pady=(4, 0))

        shell = ttk.Frame(self, style='Main.TFrame')
        shell.pack(side='right', fill='both', expand=True)
        toolbar = ttk.Frame(shell, style='Card.TFrame', padding=(20, 11))
        toolbar.pack(fill='x')
        self.breadcrumb = ttk.Label(toolbar, text='Área de trabalho / Visão geral', style='CardTitle.TLabel')
        self.breadcrumb.pack(side='left')
        ttk.Button(toolbar, text='Exportar CSV…', command=self.export_data, style='Secondary.TButton').pack(side='right', padx=(8, 0))
        ttk.Button(toolbar, text='Importar / Abrir…', command=self.open_file, style='Secondary.TButton').pack(side='right', padx=(8, 0))
        ttk.Button(toolbar, text='Salvar projeto JSON', command=self.save_project, style='Primary.TButton').pack(side='right')
        self.scroll = ScrollArea(shell)
        self.scroll.pack(fill='both', expand=True)
        status_frame = ttk.Frame(shell, style='Card.TFrame')
        status_frame.pack(fill='x', side='bottom')
        self.status = tk.StringVar(value=f'Pronto · {len(self.experiments)} experimento(s) no projeto · Cópia automática em {self.autosave_path}')
        ttk.Label(status_frame, textvariable=self.status, style='Status.TLabel', padding=(18, 6)).pack(fill='x')

    def _refresh_experiment_switcher(self):
        if not hasattr(self, 'exp_switch_box'):
            return
        labels = [f"{i + 1}. [{exp['dataset'].get('crop', 'Cultura')}] {exp['dataset']['name']}" for i, exp in enumerate(self.experiments)]
        self.exp_switch_box.configure(values=labels)
        idx = next((i for i, e in enumerate(self.experiments) if e['id'] == self.active_exp_id), 0)
        self.exp_switch_var.set(labels[idx])
        self.workspace_crop_label.configure(text=self.dataset.get('crop', 'Cultura agrícola').upper())
        self.workspace_label.configure(text=self.dataset['name'])
        self.remove_exp_btn.configure(state='normal' if len(self.experiments) > 1 else 'disabled')

    def _on_switch_combo(self):
        selected = self.exp_switch_var.get()
        idx_str = selected.split('.', 1)[0].strip()
        try:
            idx = int(idx_str) - 1
        except ValueError:
            return
        if 0 <= idx < len(self.experiments):
            self.switch_experiment(self.experiments[idx]['id'])

    def switch_experiment(self, exp_id: str):
        if not any(e['id'] == exp_id for e in self.experiments):
            return
        self.active_exp_id = exp_id
        self.data_page = 0
        self.autosave()
        self.show_view(self.view)
        self.status.set(f"Experimento ativo: {self.dataset['name']} ({self.dataset.get('crop', '')})")

    def add_experiment(self, dataset, confirmed=False, variable='', show_target_view=None):
        ds = deepcopy(dataset)
        storage._validate_dataset(ds)
        existing_ids = {e['id'] for e in self.experiments}
        base_id = ds.get('id') or 'exp-' + datetime.now().strftime('%Y%m%d%H%M%S')
        unique_id = base_id
        n = 2
        while unique_id in existing_ids:
            unique_id = f'{base_id}-{n}'
            n += 1
        ds['id'] = unique_id
        exp = _make_experiment(ds, confirmed=confirmed, variable=variable)
        self.experiments.append(exp)
        self.active_exp_id = exp['id']
        self.data_page = 0
        self.autosave()
        self.show_view(show_target_view or self.view)
        self.status.set(f"Experimento adicionado: {ds['name']} ({ds.get('crop', '')}). Total no projeto: {len(self.experiments)}.")
        return exp

    def remove_active_experiment(self):
        if self.busy:
            self.info('Aguarde o término da análise antes de fechar este experimento.')
            return
        if len(self.experiments) <= 1:
            self.info('Mantenha pelo menos um experimento aberto no projeto.')
            return
        name = self.dataset['name']
        if not messagebox.askyesno(
            'Fechar experimento',
            f'Remover "{name}" deste projeto em memória?\n\nArquivos originais ou projetos já salvos no disco não são apagados.',
            parent=self
        ):
            return
        self.experiments = [e for e in self.experiments if e['id'] != self.active_exp_id]
        self.active_exp_id = self.experiments[0]['id']
        self.data_page = 0
        self.autosave()
        self.show_view('overview')
        self.status.set(f'Experimento "{name}" fechado. Ativo agora: {self.dataset["name"]}.')

    def _menu(self):
        menu = tk.Menu(self)
        filemenu = tk.Menu(menu, tearoff=False)
        filemenu.add_command(label='Novo experimento em branco…', command=self.new_experiment_dialog)
        filemenu.add_command(label='Importar planilha / abrir projeto…', accelerator='Ctrl+O', command=self.open_file)
        filemenu.add_command(label='Salvar projeto JSON', accelerator='Ctrl+S', command=self.save_project)
        filemenu.add_command(label='Salvar projeto como…', accelerator='Ctrl+Shift+S', command=lambda: self.save_project(True))
        filemenu.add_separator()
        filemenu.add_command(label='Exportar dados da tabela (CSV)…', command=self.export_data)
        filemenu.add_command(label='Exportar resumo descritivo (CSV)…', command=self.export_summary)
        filemenu.add_command(label='Exportar relatório completo (HTML)…', command=self.export_report)
        filemenu.add_separator()
        filemenu.add_command(label='Sair', command=self.close)
        menu.add_cascade(label='Arquivo', menu=filemenu)

        experiments = tk.Menu(menu, tearoff=False)
        experiments.add_command(label='Dados reais · Café (Junho 2026 · 11 plantas)', command=lambda: self.add_experiment(storage.coffee_dataset(), False, show_target_view='overview'))
        experiments.add_separator()
        for preset_id, preset_label in storage.DEMO_PRESETS:
            experiments.add_command(
                label=f'Exemplo simulado · {preset_label}',
                command=lambda p=preset_id: self.add_experiment(storage.crop_demo_dataset(p), True, show_target_view='analysis')
            )
        experiments.add_separator()
        for design, (title, subtitle) in DESIGNS.items():
            experiments.add_command(label=f'Exemplo simulado · Milho ({title} · {subtitle})', command=lambda d=design: self.load_demo(d))
        menu.add_cascade(label='Exemplos', menu=experiments)

        helpmenu = tk.Menu(menu, tearoff=False)
        helpmenu.add_command(label='Guia de estatística experimental', command=lambda: self.show_view('guide'))
        helpmenu.add_command(label='Sobre o AgroStat Desktop', command=lambda: messagebox.showinfo(
            'AgroStat Desktop',
            f'AgroStat Desktop 2.0\nEstatística experimental agrícola para qualquer cultura\nInterface nativa Python/Tkinter · processamento 100% local\n\nPasta local de dados:\n{self.data_directory}',
            parent=self))
        menu.add_cascade(label='Ajuda', menu=helpmenu)
        self.configure(menu=menu)

    def wheel(self, event, direction=None):
        widget = getattr(event, 'widget', None)
        if widget is None:
            return
        try:
            if widget.winfo_class() in ('Treeview', 'Text', 'Listbox'):
                return
        except tk.TclError:
            return
        target_canvas = self.scroll.canvas
        curr = widget
        while curr is not None:
            if isinstance(curr, ScrollArea):
                target_canvas = curr.canvas
                break
            curr = getattr(curr, 'master', None)
        units = direction if direction is not None else (-1 if getattr(event, 'delta', 0) > 0 else 1)
        try:
            target_canvas.yview_scroll(units * 3, 'units')
        except tk.TclError:
            pass

    def _clear_plots(self):
        for canvas in getattr(self, 'plot_canvases', ()):
            try:
                canvas._tkphoto = None
            except Exception:
                pass
        if hasattr(self, 'plot_canvases'):
            self.plot_canvases.clear()
        for fig in self.figures:
            try:
                fig.clear()
            except Exception:
                pass
        self.figures.clear()

    def show_view(self, view):
        same_view = (getattr(self, 'view', None) == view)
        try:
            prev_y = self.scroll.canvas.yview()[0] if same_view else 0.0
        except Exception:
            prev_y = 0.0
        self.view = view
        self._clear_plots()
        self.plan_output_panel = None
        for widget in self.scroll.body.winfo_children():
            widget.destroy()
        for key, button in self.nav_buttons.items():
            button.configure(bg='#31583f' if key == view else FOREST, fg=ACCENT if key == view else '#d6e1d4')
        label = {
            'overview': 'Visão geral e variáveis',
            'data': 'Dados, mapeamento e leituras',
            'analysis': 'Análise estatística (ANOVA)',
            'compare': 'Comparação entre variáveis (Correlação e Regressão)',
            'planner': 'Planejamento e sorteio de ensaio',
            'guide': 'Guia metodológico',
        }[view]
        crop_name = self.dataset.get('crop', 'Cultura agrícola')
        self.breadcrumb.configure(text=f'{crop_name} · {self.dataset["name"]}  /  {label}')
        self._refresh_experiment_switcher()
        getattr(self, 'view_' + view)()
        if same_view and prev_y > 0:
            self.update_idletasks()
            self.scroll.canvas.yview_moveto(prev_y)
        else:
            self.scroll.canvas.yview_moveto(0)

    def wrapped_label(self, parent, text, style='CardMuted.TLabel', pady=(0, 6)):
        lbl = ttk.Label(parent, text=text, style=style, wraplength=820, justify='left')
        lbl.pack(anchor='w', fill='x', pady=pady)
        lbl.bind('<Configure>', lambda e: lbl.configure(wraplength=max(260, e.width - 20)))
        return lbl

    def workflow_bar(self, active_step: int):
        card = ttk.Frame(self.scroll.body, style='Card.TFrame', padding=(14, 10))
        card.pack(fill='x', pady=(0, 14))
        ttk.Label(card, text='PASSO A PASSO DO EXPERIMENTO ATIVO:', style='Eyebrow.TLabel').pack(anchor='w', pady=(0, 6))
        steps_frame = ttk.Frame(card, style='Card.TFrame')
        steps_frame.pack(fill='x')
        steps = [
            (1, '1. Abrir / criar dados', lambda: self.show_view('data')),
            (2, '2. Mapear colunas', self.column_mapping_dialog),
            (3, '3. Escolher modelo', lambda: self.show_view('analysis')),
            (4, '4. Conferir condições', lambda: self.show_view('analysis')),
            (5, '5. Executar e interpretar', lambda: self.show_view('analysis')),
            (6, '6. Salvar / exportar', lambda: self.save_project()),
        ]
        for idx, (num, title, action) in enumerate(steps):
            steps_frame.columnconfigure(idx, weight=1)
            bg = FOREST if num == active_step else '#eef3e6'
            fg = WHITE if num == active_step else FOREST
            btn = tk.Button(
                steps_frame, text=title, command=action, relief='flat', borderwidth=0,
                bg=bg, fg=fg, activebackground='#2b5740' if num == active_step else '#dce7cc',
                activeforeground=WHITE if num == active_step else FOREST,
                font=(self.fontfamily, 9, 'bold' if num == active_step else 'normal'),
                padx=8, pady=6, cursor='hand2'
            )
            btn.grid(row=0, column=idx, sticky='ew', padx=(0, 6 if idx < len(steps) - 1 else 0))

    def heading(self, eyebrow, title, subtitle):
        page = self.scroll.body
        ttk.Label(page, text=eyebrow.upper(), style='Eyebrow.TLabel').pack(anchor='w', pady=(0, 4))
        ttk.Label(page, text=title, style='Title.TLabel').pack(anchor='w')
        sub = ttk.Label(page, text=subtitle, style='Subtitle.TLabel', wraplength=860, justify='left')
        sub.pack(anchor='w', fill='x', pady=(5, 16))
        sub.bind('<Configure>', lambda e: sub.configure(wraplength=max(280, e.width - 20)))

    def panel(self, title=None, subtitle=None, parent=None):
        panel = ttk.Frame(parent or self.scroll.body, style='Card.TFrame', padding=18)
        panel.pack(fill='x', pady=(0, 15))
        if title:
            ttk.Label(panel, text=title, style='CardTitle.TLabel').pack(anchor='w', pady=(0, 4))
        if subtitle:
            self.wrapped_label(panel, subtitle, style='CardMuted.TLabel', pady=(0, 10))
        return panel

    def notice(self, text, parent=None, warning=False):
        color = '#fbf3df' if warning else '#eaf0e3'
        label = tk.Label(parent or self.scroll.body, text=text, bg=color, fg='#826735' if warning else '#4e6745',
                         justify='left', anchor='w', font=(self.fontfamily, 10), wraplength=850, padx=14, pady=11)
        label.pack(fill='x', pady=(0, 14))
        label.bind('<Configure>', lambda e: label.configure(wraplength=max(260, e.width - 30)))
        return label

    def combo(self, parent, label, value, choices, width=30, command=None, hint=None):
        frame = ttk.Frame(parent, style='Card.TFrame')
        ttk.Label(frame, text=label, style='CardTitle.TLabel' if hint else 'CardMuted.TLabel',
                  font=(self.fontfamily, 10, 'bold') if hint else self.fonts['small']).pack(anchor='w', pady=(0, 2))
        if hint:
            h = ttk.Label(frame, text=hint, style='CardMuted.TLabel', wraplength=380, justify='left')
            h.pack(anchor='w', fill='x', pady=(0, 4))
            h.bind('<Configure>', lambda e: h.configure(wraplength=max(180, e.width - 10)))
        variable = tk.StringVar(value=str(value))
        box = ttk.Combobox(frame, textvariable=variable, values=list(choices), state='readonly', width=width)
        box.pack(fill='x')
        box.bind('<MouseWheel>', lambda e: self.wheel(e) or 'break')
        box.bind('<Button-4>', lambda e: self.wheel(e, -1) or 'break')
        box.bind('<Button-5>', lambda e: self.wheel(e, 1) or 'break')
        if command:
            box.bind('<<ComboboxSelected>>', lambda _: command(variable.get()))
        return frame, variable, box

    def numeric_columns(self):
        return [c for c in self.dataset['columns'] if any(numeric(r.get(c)) is not None for r in self.dataset['rows'])]

    def _summarized_reading_columns(self) -> set[str]:
        """Devolve as colunas de leituras individuais (R1-Rn) que já foram resumidas ou marcadas como leituras."""
        meta = self.dataset.get('meta', {})
        derived = meta.get('derivedGroups', {})
        roles = meta.get('columnRoles', {})
        reading_cols = {c for cols in derived.values() for c in cols}
        reading_cols.update(c for c, role in roles.items() if role == 'reading')
        return reading_cols

    def _has_mismatched_reading_roles(self) -> bool:
        """Detecta quando as leituras R1-Rn resumidas ou suas médias receberam manualmente papéis fora do padrão."""
        meta = self.dataset.get('meta', {})
        derived = meta.get('derivedGroups', {})
        roles = meta.get('columnRoles', {})
        for out_col, cols in derived.items():
            if out_col in roles and roles[out_col] not in ('response', ''):
                return True
            for c in cols:
                if c in roles and roles[c] not in ('reading', 'info', ''):
                    return True
        return False

    def _render_mismatched_roles_banner(self):
        if not self._has_mismatched_reading_roles():
            return
        card = ttk.Frame(self.scroll.body, style='Card.TFrame', padding=12)
        card.pack(fill='x', pady=(0, 12))
        self.wrapped_label(
            card,
            'Aviso de mapeamento: colunas de leitura repetida (como Brix R1–R4) ou suas médias foram marcadas manualmente como fator/bloco. '
            'Restaure o mapeamento padrão para analisar e comparar usando apenas as médias consolidadas.',
            style='Warning.TLabel', pady=(0, 8)
        )
        ttk.Button(card, text='Restaurar mapeamento padrão das colunas', style='Primary.TButton',
                   command=self.restore_auto_column_roles).pack(anchor='w')

    def restore_auto_column_roles(self):
        restored = storage.reset_column_roles(self.dataset)
        self.dataset = restored
        self.config = {**self.config, **default_config(restored)}
        choices = self.response_variable_choices()
        if choices:
            default_resp = restored.get('meta', {}).get('defaultResponse')
            self.variable = default_resp if default_resp in choices else choices[0]
            self.config['response'] = self.variable
        self.compare_predictors = None
        self.compare_focus = ''
        self.compare_group = None
        self.compare_unit = None
        self.compare_aggregate = False
        self.compare_date_filter = ''
        self.compare_result = None
        self.confirmed = False
        self.touch()
        self.show_view(self.view)
        self.status.set('Mapeamento automático das colunas restaurado (médias consolidadas ativas).')

    def analysis_role_columns(self, key: str = '', include_blank: bool = False) -> list[str]:
        """Devolve as colunas do conjunto de dados, exceto as leituras R1-Rn resumidas, filtradas por compatibilidade de papel."""
        reading_cols = self._summarized_reading_columns()
        meta = self.dataset.get('meta', {})
        roles = meta.get('columnRoles', {})
        derived = set(meta.get('derivedGroups', {})) | set(meta.get('derivedConversions', {}))
        base_cols = [c for c in self.dataset['columns'] if c not in reading_cols]
        if not base_cols:
            base_cols = list(self.dataset['columns'])

        structural_keys = {'treatment', 'block', 'factorA', 'factorB', 'row', 'column'}
        if key in structural_keys:
            non_structural = {'response', 'reading', 'unit', 'date'}
            candidates = [
                c for c in base_cols
                if c not in derived and roles.get(c) not in non_structural
            ]
            preferred = [c for c in candidates if roles.get(c) == key]
            others = [c for c in candidates if c not in preferred]
            cols = preferred + others
        elif key in ('unit', 'date'):
            candidates = [c for c in base_cols if c not in derived and roles.get(c) not in {'response', 'reading'}]
            preferred = [c for c in candidates if roles.get(c) == key]
            others = [c for c in candidates if c not in preferred]
            cols = preferred + others
        elif key:
            preferred = [c for c in base_cols if roles.get(c) == key]
            secondary = [c for c in base_cols if c not in preferred and roles.get(c) != 'response']
            rest = [c for c in base_cols if c not in preferred and c not in secondary]
            cols = preferred + secondary + rest
        else:
            cols = base_cols
        return ([''] + cols) if include_blank else cols

    def response_variable_choices(self):
        """Devolve as variáveis resposta consolidadas, exceto as leituras R1-Rn resumidas e as colunas de ID/código."""
        meta = self.dataset.get('meta', {})
        roles = meta.get('columnRoles', {})
        derived_outputs = set(meta.get('derivedGroups', {}))
        reading_cols = self._summarized_reading_columns()
        all_num = self.numeric_columns()
        num_set = set(all_num)
        excluded_roles = {'unit', 'date', 'block', 'row', 'column', 'reading', 'treatment', 'factorA', 'factorB', 'info'}
        marked = [
            c for c in self.dataset['columns']
            if c in num_set and c not in reading_cols
            and (roles.get(c) == 'response' or (c in derived_outputs and roles.get(c) not in {'unit', 'date'}))
        ]
        if marked:
            choices = list(marked)
        else:
            choices = [
                c for c in all_num
                if c not in reading_cols and roles.get(c) not in excluded_roles
            ]
        default_resp = meta.get('defaultResponse')
        if default_resp in choices:
            choices = [default_resp] + [c for c in choices if c != default_resp]
        if (
            self.variable and self.variable in num_set and self.variable not in reading_cols
            and self.variable not in choices and roles.get(self.variable) not in {'unit', 'date'}
        ):
            choices.insert(0, self.variable)
        return choices

    def treatment_column(self):
        return self.config.get('treatment') or self.dataset.get('meta', {}).get('defaultTreatment') or self.dataset['columns'][0]

    def groups(self):
        col = self.treatment_column()
        groups = defaultdict(list)
        for row in self.dataset['rows']:
            raw_group = row.get(col)
            label = str(raw_group).strip() if raw_group is not None and str(raw_group).strip() != '' else 'Sem grupo'
            groups[label].append(numeric(row.get(self.variable)))
        return [{'name': name, **descriptive([v for v in values if v is not None])} for name, values in groups.items()]

    def table(self, parent, columns, rows, height=8, widths=None, row_tags=None):
        frame = ttk.Frame(parent, style='Card.TFrame')
        frame.pack(fill='both', expand=True)
        tree = ttk.Treeview(frame, columns=[str(i) for i in range(len(columns))], show='headings', height=height, selectmode='browse')
        for i, c in enumerate(columns):
            tree.heading(str(i), text=c)
            tree.column(str(i), width=widths[i] if widths else (150 if i == 0 else 110), minwidth=65, stretch=True, anchor='w' if i == 0 else 'center')
        ys = ttk.Scrollbar(frame, orient='vertical', command=tree.yview)
        xs = ttk.Scrollbar(frame, orient='horizontal', command=tree.xview)
        tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        tree.grid(row=0, column=0, sticky='nsew')
        ys.grid(row=0, column=1, sticky='ns')
        xs.grid(row=1, column=0, sticky='ew')
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        for i, row in enumerate(rows):
            tag = row_tags[i] if row_tags and i < len(row_tags) and row_tags[i] else ('even' if i % 2 == 0 else 'odd')
            tree.insert('', 'end', iid=str(i), values=row, tags=(tag,))
        tree.tag_configure('even', background='#f5f8f0')
        tree.tag_configure('odd', background=WHITE)
        tree.tag_configure('flagged', background='#fff4d6', foreground='#6e4b16')
        return tree

    def add_plot(self, parent, figure, toolbar=True):
        canvas = FigureCanvasTkAgg(figure, master=parent)
        canvas.draw()
        canvas.get_tk_widget().pack(fill='both', expand=True)
        if toolbar:
            navigation = NavigationToolbar2Tk(canvas, parent, pack_toolbar=False)
            navigation.update()
            navigation.pack(fill='x')
        self.figures.append(figure)
        self.plot_canvases.append(canvas)
        return canvas

    def style_axes(self, ax):
        ax.set_facecolor(WHITE)
        ax.grid(axis='y', color='#e5e9df', linewidth=.7)
        ax.set_axisbelow(True)
        ax.tick_params(colors='#61725e', labelsize=9)
        for side in ['top', 'right']:
            ax.spines[side].set_visible(False)
        for side in ['left', 'bottom']:
            ax.spines[side].set_color('#ccd5c5')

    def view_overview(self):
        self.workflow_bar(1)
        self.heading('1. Visão geral e variáveis do experimento', 'Seu experimento, em números claros.',
                     'Explore descritivamente qualquer variável medida, confira o resumo das variáveis cadastradas e avance para a Análise estatística ou Comparação entre variáveis.')
        self._render_mismatched_roles_banner()

        ds = self.dataset
        choices = self.response_variable_choices()
        if self.variable not in choices and choices:
            self.variable = choices[0]

        hero = tk.Frame(self.scroll.body, bg=FOREST, padx=22, pady=18)
        hero.pack(fill='x', pady=(0, 16))
        crop_line = f"CULTURA: {ds.get('crop', 'Cultura agrícola').upper()}"
        if ds.get('location'):
            crop_line += f"  ·  LOCAL: {ds['location']}"
        if ds.get('period'):
            crop_line += f"  ·  PERÍODO: {ds['period']}"
        tk.Label(hero, text=crop_line, bg=FOREST, fg=ACCENT, font=(self.fontfamily, 9, 'bold')).pack(anchor='w')
        tk.Label(hero, text=ds['name'], bg=FOREST, fg=WHITE, font=(self.fontfamily, 20, 'bold')).pack(anchor='w', pady=(6, 4))
        unit_text = self.display_unit(self.variable)
        info_parts = [f"{len(ds['rows'])} registros", f"{len(ds['columns'])} colunas", f"Variável atual: {self.variable} (Unidade: {unit_text})"]
        if ds.get('experimentalUnit'):
            info_parts.append(f"Unidade exp.: {ds['experimentalUnit']}")
        tk.Label(hero, text="  ·  ".join(info_parts), bg=FOREST, fg='#c5d5c2', font=(self.fontfamily, 10)).pack(anchor='w')
        if ds.get('objective'):
            tk.Label(hero, text=f"Objetivo: {ds['objective']}", bg=FOREST, fg='#e0ebd9', font=(self.fontfamily, 9), wraplength=820, justify='left').pack(anchor='w', pady=(4, 0))

        hero_btns = tk.Frame(hero, bg=FOREST)
        hero_btns.pack(anchor='w', pady=(12, 0))
        tk.Button(hero_btns, text='Ir para Análise estatística (ANOVA)  >', bg=ACCENT, fg=FOREST,
                  font=(self.fontfamily, 10, 'bold'), relief='flat', padx=14, pady=8, cursor='hand2',
                  command=lambda: self.show_view('analysis')).pack(side='left', padx=(0, 8))
        tk.Button(hero_btns, text='Comparar variáveis (correlação)  >', bg='#2b5740', fg=ACCENT,
                  font=(self.fontfamily, 10, 'bold'), relief='flat', padx=12, pady=8, cursor='hand2',
                  command=lambda: self.show_view('compare')).pack(side='left', padx=(0, 8))
        tk.Button(hero_btns, text='Mapear colunas e variáveis', bg='#2b5740', fg=WHITE,
                  font=(self.fontfamily, 10), relief='flat', padx=12, pady=8, cursor='hand2',
                  command=self.column_mapping_dialog).pack(side='left', padx=(0, 8))
        tk.Button(hero_btns, text='Editar ficha do experimento', bg='#2b5740', fg=WHITE,
                  font=(self.fontfamily, 10), relief='flat', padx=12, pady=8, cursor='hand2',
                  command=self.edit_details).pack(side='left', padx=(0, 8))
        tk.Button(hero_btns, text='+ Novo / importar', bg='#2b5740', fg=WHITE,
                  font=(self.fontfamily, 10), relief='flat', padx=12, pady=8, cursor='hand2',
                  command=self.new_experiment_dialog).pack(side='left')

        vmeta = self._variable_meta(self.variable)
        controls = self.panel('Escolha a variável resposta para explorar',
                              'Um experimento pode ter várias variáveis medidas. Selecione qualquer uma abaixo para visualizar médias, quartis, dispersão e gráficos.')
        row_ctrl = ttk.Frame(controls, style='Card.TFrame')
        row_ctrl.pack(fill='x')
        hint_txt = f"Unidade: {self.display_unit(self.variable)}  ·  Escala: {storage.SCALE_TYPES.get(vmeta['scaleType'], vmeta['scaleType'])}"
        if vmeta['description']:
            hint_txt += f"  ·  {vmeta['description']}"
        frame, var, box = self.combo(
            row_ctrl, 'Variável resposta em foco', self.variable, choices,
            command=self.change_variable, hint=hint_txt
        )
        frame.pack(side='left', fill='x', expand=True)
        ttk.Button(row_ctrl, text='Converter unidade…', command=self.convert_unit_dialog, style='Secondary.TButton').pack(side='right', padx=(8, 0), pady=(18, 0))
        ttk.Button(row_ctrl, text='Exportar resumo CSV…', command=self.export_summary, style='Secondary.TButton').pack(side='right', padx=(10, 0), pady=(18, 0))

        values = []
        target_col = self.variable
        for row in ds['rows']:
            raw_v = row.get(target_col)
            if isinstance(raw_v, (int, float)) and not isinstance(raw_v, bool):
                if math.isfinite(raw_v):
                    values.append(float(raw_v))
            else:
                nv = numeric(raw_v)
                if nv is not None:
                    values.append(nv)
        stats = descriptive(np.asarray(values, dtype=float)) if values else descriptive([])
        groups = self.groups()
        grid = ttk.Frame(self.scroll.body, style='Main.TFrame')
        grid.pack(fill='x', pady=(0, 16))
        cards = [
            ('Observações válidas', str(stats['n']), f"Em {len(groups)} grupos ({self.treatment_column()})"),
            ('Média geral', fmt(stats['mean']), f"Mediana: {fmt(stats['median'])} · Q1: {fmt(stats['q1'])} · Q3: {fmt(stats['q3'])}"),
            ('Desvio padrão amostral', fmt(stats['sd']), f"Erro padrão: {fmt(stats['se'])} · Variância: {fmt(stats['variance'])}"),
            ('CV descritivo geral', fmt(stats['cv']) + '%' if stats['cv'] is not None else '—', '100 × DP / média (dispersão bruta total)'),
        ]
        for i, (label, value, foot) in enumerate(cards):
            grid.columnconfigure(i, weight=1, uniform='metric')
            card = ttk.Frame(grid, style='Card.TFrame', padding=14)
            card.grid(row=0, column=i, sticky='nsew', padx=(0, 12 if i < 3 else 0))
            ttk.Label(card, text=label, style='CardMuted.TLabel').pack(anchor='w')
            ttk.Label(card, text=value, style='Metric.TLabel').pack(anchor='w', pady=4)
            ttk.Label(card, text=foot, style='CardMuted.TLabel', wraplength=190, justify='left').pack(anchor='w', fill='x')

        plot = self.panel(
            f"Comparação visual descritiva · {ds.get('crop', '')} · {self._axis_label(self.variable)}",
            'Barras representam a média de cada grupo e as hastes indicam ±1 erro padrão da média. '
            'Este gráfico é descritivo e não substitui um teste estatístico nem comprova causalidade.'
        )
        fig = Figure(figsize=(8.6, 3.6), dpi=100, facecolor=WHITE)
        ax, hist = fig.subplots(1, 2, gridspec_kw={'width_ratios': [1.4, 1]})
        valid = [g for g in groups if g['n']][:16]
        if valid:
            ax.bar(range(len(valid)), [g['mean'] for g in valid], color=[COLORS[i % len(COLORS)] for i in range(len(valid))],
                   width=.55, yerr=[g['se'] or 0 for g in valid], capsize=5, error_kw={'ecolor': FOREST, 'elinewidth': 1})
            ax.set_xticks(range(len(valid)), [g['name'] for g in valid], rotation=15 if len(valid) > 5 else 0, ha='right' if len(valid) > 5 else 'center')
            ax.set_ylabel(self._axis_label(self.variable), fontsize=9)
            ax.set_title(f'Média ± erro padrão por {self.treatment_column()}', fontsize=10, color=FOREST)
        if values:
            hist.hist(values, bins=min(12, max(3, math.ceil(math.sqrt(len(values))))), color='#a9bf82', edgecolor=WHITE)
        hist.set_title('Distribuição das observações', fontsize=10, color=FOREST)
        hist.set_xlabel(self._axis_label(self.variable), fontsize=9)
        hist.set_ylabel('Frequência', fontsize=9)
        self.style_axes(ax)
        self.style_axes(hist)
        fig.tight_layout(pad=2)
        self.add_plot(plot, fig)

        summary = self.panel(
            f'Tabela descritiva por {self.treatment_column().lower()}',
            f'Variável: {self.variable} (Unidade: {unit_text}) · O CV descritivo mede a dispersão bruta dentro de cada grupo.'
        )
        self.table(
            summary,
            ['Grupo', 'n', 'Média', 'Variância', 'Desvio padrão', 'Erro padrão', 'CV descritivo (%)', 'Mediana', 'Q1', 'Q3', 'Mínimo', 'Máximo'],
            [[g['name'], g['n'], fmt(g['mean']), fmt(g['variance']), fmt(g['sd']), fmt(g['se']), fmt(g['cv']), fmt(g['median']), fmt(g['q1']), fmt(g['q3']), fmt(g['min']), fmt(g['max'])] for g in groups],
            min(8, max(3, len(groups))),
            widths=[140, 45, 85, 90, 95, 85, 115, 80, 70, 70, 75, 75]
        )

        # Tabela-resumo de várias variáveis quando o experimento tem mais de uma variável resposta
        resp_cols = self.response_variable_choices()
        if len(resp_cols) > 1:
            mv_rows = []
            for rc in resp_cols:
                vals_list = []
                for r in ds['rows']:
                    raw_v = r.get(rc)
                    if isinstance(raw_v, (int, float)) and not isinstance(raw_v, bool):
                        if math.isfinite(raw_v):
                            vals_list.append(float(raw_v))
                    else:
                        nv = numeric(raw_v)
                        if nv is not None:
                            vals_list.append(nv)
                st = descriptive(np.asarray(vals_list, dtype=float)) if vals_list else descriptive([])
                mv_rows.append([rc, self.display_unit(rc), st['n'], fmt(st['mean']), fmt(st['sd']), fmt(st['cv']), fmt(st['min']), fmt(st['max'])])
            mv_panel = self.panel('Resumo geral das variáveis resposta do experimento',
                                  'Todas as variáveis resposta consolidadas para este experimento (leituras R1–Rn já agrupadas nas médias):')
            self.table(mv_panel, ['Variável', 'Unidade', 'n válido', 'Média', 'Desvio padrão', 'CV descritivo (%)', 'Mínimo', 'Máximo'],
                       mv_rows, height=min(8, len(mv_rows)), widths=[165, 110, 65, 85, 95, 115, 75, 75])
            ttk.Button(mv_panel, text=f'Comparar {self.variable} com todas essas variáveis (correlação e gráficos)  >',
                       style='Primary.TButton', command=lambda: self.show_view('compare')).pack(anchor='w', pady=(10, 0))

        if len(valid) < len(groups):
            self.notice('O gráfico de barras exibe os primeiros 16 grupos para legibilidade; a tabela acima lista todos os grupos.')
        if ds.get('meta', {}).get('notes'):
            self.notice('Observações registradas para este experimento:\n• ' + '\n• '.join(ds['meta']['notes']), warning=True)

    def change_variable(self, value):
        self.variable = value
        if value in self.dataset['columns']:
            self.config['response'] = value
            self.result = None
            self.revision += 1
        self.autosave()
        self.show_view('overview')

    def _is_row_flagged(self, row: dict) -> bool:
        """Verifica apenas os metadados flaggedCells do próprio conjunto de dados, sem fixar regras do café para todos."""
        flagged = self.dataset.get('meta', {}).get('flaggedCells', [])
        for entry in flagged:
            row_match = entry.get('rowMatch', {})
            if row_match and all(str(row.get(k, '')).strip() == str(v).strip() for k, v in row_match.items()):
                col = entry.get('column')
                val = entry.get('value')
                if not col or numeric(row.get(col)) == numeric(val) or str(row.get(col, '')).strip() == str(val).strip():
                    return True
        return False

    def view_data(self):
        self.workflow_bar(1)
        self.heading('2. Dados, mapeamento de colunas e leituras', 'Cada observação preservada no experimento ativo.',
                     'Importe planilhas (CSV, TSV, Excel), confira ou corrija o papel de cada coluna, configure leituras repetidas (R1–Rn) e dê duplo clique em uma linha para editar.')
        ds = self.dataset
        actions = self.panel(
            f"{ds['name']}  ·  Cultura: {ds.get('crop', 'Cultura agrícola')}",
            f"{len(ds['rows'])} registros  ·  {len(ds['columns'])} colunas  ·  {self.last_saved_info}"
        )
        bar1 = ttk.Frame(actions, style='Card.TFrame')
        bar1.pack(fill='x', pady=(0, 8))
        for text, fn, st in [
            ('Importar planilha / abrir projeto…', self.open_file, 'Primary.TButton'),
            ('Mapear colunas e variáveis', self.column_mapping_dialog, 'Secondary.TButton'),
            ('Configurar leituras (R1–Rn)', self.reading_groups_dialog, 'Secondary.TButton'),
            ('Converter unidade (nova coluna)', self.convert_unit_dialog, 'Secondary.TButton'),
        ]:
            ttk.Button(bar1, text=text, command=fn, style=st).pack(side='left', padx=(0, 8))
        bar2 = ttk.Frame(actions, style='Card.TFrame')
        bar2.pack(fill='x')
        for text, fn in [
            ('Adicionar novo registro', lambda: self.edit_row(None)),
            ('Exportar tabela (CSV)…', self.export_data),
            ('Editar ficha do experimento', self.edit_details),
        ]:
            ttk.Button(bar2, text=text, command=fn, style='Secondary.TButton').pack(side='left', padx=(0, 8))

        if ds.get('meta', {}).get('notes'):
            self.notice('Cuidados e avisos deste experimento:\n• ' + '\n• '.join(ds['meta']['notes']), warning=True)

        derived_groups = ds.get('meta', {}).get('derivedGroups', {})
        derived_convs = ds.get('meta', {}).get('derivedConversions', {})
        calc_cols = list(derived_groups) + list(derived_convs)
        derived_info = (
            f"Campos calculados automaticamente (protegidos contra edição direta): {', '.join(calc_cols)}. "
            "As medições originais são sempre preservadas."
            if calc_cols else
            "Dê duplo clique em qualquer linha para editar seus valores ou utilize os botões abaixo."
        )
        panel = self.panel('Tabela de registros do experimento ativo', derived_info)
        toolbar = ttk.Frame(panel, style='Card.TFrame')
        toolbar.pack(fill='x', pady=(0, 10))
        all_columns = tk.BooleanVar(value=self.all_columns)
        reading_cols = {c for cols in derived_groups.values() for c in cols}
        if reading_cols:
            ttk.Checkbutton(
                toolbar,
                text='Mostrar todas as leituras individuais (R1–Rn) junto com as médias',
                variable=all_columns,
                command=lambda: self.toggle_columns(all_columns.get())
            ).pack(side='left')
        if any(self._is_row_flagged(r) for r in ds['rows']):
            ttk.Label(toolbar, text='Linhas destacadas em amarelo claro contêm valores sinalizados para conferência.',
                      style='CardMuted.TLabel').pack(side='right')

        columns = ds['columns']
        if not self.all_columns and reading_cols:
            columns = [c for c in columns if c not in reading_cols]
        rows = ds['rows']
        pages = max(1, math.ceil(len(rows) / self.page_size))
        self.data_page = min(self.data_page, pages - 1)
        start = self.data_page * self.page_size
        page_rows = rows[start:start + self.page_size]
        row_tags = ['flagged' if self._is_row_flagged(r) else ('even' if i % 2 == 0 else 'odd') for i, r in enumerate(page_rows)]
        grid = self.table(
            panel,
            ['#'] + columns,
            [[start + i + 1] + [fmt(r.get(c), 0 if isinstance(r.get(c), int) and not isinstance(r.get(c), bool) else 2) for c in columns] for i, r in enumerate(page_rows)],
            height=min(16, max(4, len(page_rows))),
            row_tags=row_tags
        )
        grid.bind('<Double-1>', lambda _: self.edit_row(start + int(grid.selection()[0])) if grid.selection() else None)
        rowbar = ttk.Frame(panel, style='Card.TFrame')
        rowbar.pack(fill='x', pady=(12, 0))
        ttk.Button(rowbar, text='Editar registro selecionado',
                   command=lambda: self.edit_row(start + int(grid.selection()[0])) if grid.selection() else self.info('Clique primeiro em uma linha da tabela para selecioná-la.')).pack(side='left', padx=(0, 8))
        ttk.Button(rowbar, text='Excluir registro selecionado', style='Danger.TButton',
                   command=lambda: self.delete_selected_row(start + int(grid.selection()[0])) if grid.selection() else self.info('Clique primeiro em uma linha da tabela para selecioná-la.')).pack(side='left')
        ttk.Label(rowbar, text=f'Página {self.data_page + 1} de {pages} · {len(page_rows)} de {len(rows)} registros', style='CardMuted.TLabel').pack(side='left', padx=15)
        ttk.Button(rowbar, text='Ir para Análise estatística >', style='Primary.TButton', command=lambda: self.show_view('analysis')).pack(side='right', padx=(8, 0))
        ttk.Button(rowbar, text='Próxima', state='normal' if self.data_page < pages - 1 else 'disabled', command=lambda: self.page_data(1)).pack(side='right')
        ttk.Button(rowbar, text='Anterior', state='normal' if self.data_page else 'disabled', command=lambda: self.page_data(-1)).pack(side='right', padx=5)

        examples = self.panel('Exemplos de múltiplas culturas para estudo e teste',
                              'Adicione o conjunto real do café ou exemplos simulados (dados demonstrativos) de outras culturas como um novo experimento no seu projeto.')
        ex_bar1 = ttk.Frame(examples, style='Card.TFrame')
        ex_bar1.pack(fill='x', pady=(0, 6))
        ttk.Button(ex_bar1, text='Café real (11 plantas)', command=lambda: self.add_experiment(storage.coffee_dataset(), False, show_target_view='overview')).pack(side='left', padx=(0, 6))
        for p_id, p_label in storage.DEMO_PRESETS[:3]:
            ttk.Button(ex_bar1, text=p_label.split(' (')[0], command=lambda p=p_id: self.add_experiment(storage.crop_demo_dataset(p), True, show_target_view='analysis')).pack(side='left', padx=(0, 6))
        ex_bar2 = ttk.Frame(examples, style='Card.TFrame')
        ex_bar2.pack(fill='x')
        for p_id, p_label in storage.DEMO_PRESETS[3:]:
            ttk.Button(ex_bar2, text=p_label.split(' (')[0], command=lambda p=p_id: self.add_experiment(storage.crop_demo_dataset(p), True, show_target_view='analysis')).pack(side='left', padx=(0, 6))
        ttk.Button(ex_bar2, text='Milho demonstrativo (DBC)', command=lambda: self.add_experiment(storage.demo_dataset('dbc'), True, show_target_view='analysis')).pack(side='left', padx=(0, 6))

    def delete_selected_row(self, index: int):
        if self.busy:
            self.info('Aguarde o término da análise antes de alterar os registros.')
            return
        if len(self.dataset['rows']) <= 1:
            self.error('Mantenha pelo menos um registro no experimento. Você pode editar seus valores ou importar outro experimento.')
            return
        unit_col = self.config.get('unit') or self.dataset.get('meta', {}).get('idColumn') or 'Parcela'
        row_label = self.dataset['rows'][index].get(unit_col) or self.dataset['rows'][index].get('Planta') or self.dataset['rows'][index].get('Parcela') or f'#{index + 1}'
        if messagebox.askyesno(
            'Excluir registro',
            f'Deseja excluir o registro "{row_label}" (linha {index + 1}) do experimento atual?\n\n'
            'Os arquivos originais na sua pasta não serão apagados.',
            parent=self
        ):
            self.dataset['rows'].pop(index)
            self.confirmed = False
            self.touch()
            self.show_view('data')
            self.status.set(f'Registro {row_label} removido do experimento em memória.')

    def toggle_columns(self, value):
        self.all_columns = value
        self.show_view('data')

    def page_data(self, delta):
        self.data_page += delta
        self.show_view('data')

    def _dataset_design_suggestion(self) -> str:
        cols = {c.lower() for c in self.dataset['columns']}
        roles = set(self.dataset.get('meta', {}).get('columnRoles', {}).values())
        if 'subparcela' in cols or 'parcela principal' in cols:
            return 'Foram identificadas colunas compatíveis com Parcelas subdivididas. A cultura não define o delineamento: confirme o sorteio realizado no campo.'
        if {'factorA', 'factorB'}.issubset(roles) or ('fator a' in cols and 'fator b' in cols):
            return 'Foram identificadas colunas de dois fatores (Fator A e Fator B). Escolha Fatorial ou Parcelas subdivididas conforme a casualização.'
        if {'row', 'column'}.issubset(roles) or ('linha' in cols and 'coluna' in cols):
            return 'Foram identificadas colunas de Linha e Coluna (compatível com Quadrado latino).'
        if 'block' in roles or 'bloco' in cols:
            return 'Foi identificada coluna de Bloco (compatível com DBC ou Fatorial em blocos).'
        return 'Escolha o modelo conforme o delineamento e o sorteio realizados no experimento (independentemente da cultura).'

    def _toggle_wizard(self):
        self.wizard_open = not self.wizard_open
        self.show_view('analysis')

    def _on_wizard_change(self):
        self.wizard_factors = self.wizard_factors_var.get()
        if hasattr(self, 'wizard_control_var'):
            self.wizard_control = self.wizard_control_var.get()
        if getattr(self, 'view', '') == 'analysis':
            self.show_view('analysis')

    def _apply_wizard_suggestion(self, design: str, factorial_blocks: bool | None):
        if design not in DESIGNS:
            return
        self.config['design'] = design
        if design == 'factorial' and factorial_blocks is not None:
            self.config['factorialBlocks'] = bool(factorial_blocks)
        elif design in ('dbc', 'split'):
            self.config['factorialBlocks'] = True
        self.result = None
        self.aggregation_summary = None
        self.confirmed = False
        self.wizard_open = False
        self.revision += 1
        self.autosave()
        self.show_view('analysis')

    def _toggle_advanced_options(self):
        self.advanced_open = not self.advanced_open
        self.show_view('analysis')

    def _inline_field_error(self, parent, message: str):
        if message:
            ttk.Label(
                parent,
                text=f'Atenção neste campo: {message}',
                foreground='#a3301c',
                background=WHITE,
                font=(self.fontfamily, 9, 'bold'),
                wraplength=390,
                justify='left',
            ).pack(anchor='w', pady=(4, 0))

    def _render_analysis_stage_one(self, ds: dict, config: dict, issues: dict[str, str], reading_cols: set[str]):
        panel = self.panel(
            '1. O que você quer avaliar?',
            'Escolha a variável medida nas parcelas ou plantas que você deseja comparar.'
        )
        resp_choices = self.response_variable_choices()
        if config.get('response') in reading_cols and resp_choices:
            config['response'] = resp_choices[0]
        elif not config.get('response') and resp_choices:
            config['response'] = resp_choices[0]

        row = ttk.Frame(panel, style='Card.TFrame')
        row.pack(fill='x')
        row.columnconfigure(0, weight=2)
        row.columnconfigure(1, weight=1)

        left = ttk.Frame(row, style='Card.TFrame')
        left.grid(row=0, column=0, sticky='ew', padx=(0, 14))
        cur_resp = config.get('response', '')
        rf, rv, rb = self.combo(
            left,
            'Variável resposta (medida analisada)',
            cur_resp,
            resp_choices,
            hint=ROLE_HINTS['response'],
        )
        rf.pack(fill='x')
        self.config_vars['response'] = rv
        rb.bind('<<ComboboxSelected>>', lambda _: self.set_config_value('response', rv.get()))
        self._inline_field_error(left, issues.get('response', ''))

        right = tk.Frame(row, bg='#f4f7f1', highlightbackground='#dbe3d4', highlightthickness=1, padx=14, pady=10)
        right.grid(row=0, column=1, sticky='nsew')
        unit_text = self.display_unit(cur_resp) if cur_resp else 'Não informada na planilha'
        vmeta = self._variable_meta(cur_resp) if cur_resp else {'scaleType': 'continuous', 'description': ''}
        scale_lbl = storage.SCALE_TYPES.get(vmeta.get('scaleType', 'continuous'), 'Medida contínua')
        tk.Label(right, text='Unidade de medida reconhecida', bg='#f4f7f1', fg=MUTED, font=(self.fontfamily, 9, 'bold')).pack(anchor='w')
        tk.Label(right, text=unit_text, bg='#f4f7f1', fg=FOREST, font=(self.fontfamily, 13, 'bold')).pack(anchor='w', pady=(2, 4))
        tk.Label(right, text=f'Escala: {scale_lbl}', bg='#f4f7f1', fg=MUTED, font=(self.fontfamily, 9), wraplength=260, justify='left').pack(anchor='w')

        actions_row = ttk.Frame(panel, style='Card.TFrame')
        actions_row.pack(fill='x', pady=(10, 0))
        ttk.Label(
            actions_row,
            text='Quer relacionar duas ou mais variáveis medidas entre si (correlação / regressão)?',
            style='CardMuted.TLabel',
        ).pack(side='left')
        ttk.Button(
            actions_row,
            text='Ir para Comparar variáveis >',
            command=lambda: self.show_view('compare'),
        ).pack(side='left', padx=(10, 0))

    def _render_wizard_panel(self, parent):
        box = tk.Frame(parent, bg='#f4f7f1', highlightbackground='#b8c9b4', highlightthickness=1, padx=14, pady=12)
        box.pack(fill='x', pady=(10, 4))
        tk.Label(
            box,
            text='Assistente rápido: responda sobre como o ensaio foi feito no campo',
            bg='#f4f7f1', fg=FOREST, font=(self.fontfamily, 10, 'bold'),
        ).pack(anchor='w')
        tk.Label(
            box,
            text='O delineamento escolhido deve representar o experimento realizado. A aparência da planilha, sozinha, não comprova qual delineamento foi utilizado.',
            bg='#f4f7f1', fg=MUTED, font=(self.fontfamily, 9), wraplength=820, justify='left',
        ).pack(anchor='w', pady=(2, 8))

        self.wizard_factors_var = tk.StringVar(value=self.wizard_factors)
        tk.Label(box, text='Pergunta 1 · O que você combinou ou comparou ao mesmo tempo?', bg='#f4f7f1', fg=INK, font=(self.fontfamily, 9, 'bold')).pack(anchor='w')
        for val, lbl in [
            ('one', 'Apenas 1 conjunto de tratamentos (ex.: só cultivares, ou só doses, ou só manejos)'),
            ('two', 'Combinação de 2 fatores ao mesmo tempo (ex.: Dose × Cultivar, Irrigação × Espaçamento)'),
            ('unsure', 'Ainda não tenho certeza'),
        ]:
            ttk.Radiobutton(box, text=lbl, value=val, variable=self.wizard_factors_var, command=self._on_wizard_change).pack(anchor='w', pady=1)

        if self.wizard_factors == 'one':
            valid_controls = {'uniform', 'one_gradient', 'two_gradients', 'unsure'}
            if self.wizard_control not in valid_controls:
                self.wizard_control = 'unsure'
            self.wizard_control_var = tk.StringVar(value=self.wizard_control)
            tk.Label(box, text='Pergunta 2 · Como a casualização e a variação da área foram controladas no campo?', bg='#f4f7f1', fg=INK, font=(self.fontfamily, 9, 'bold')).pack(anchor='w', pady=(8, 2))
            for val, lbl in [
                ('uniform', 'Área ou ambiente uniforme — sorteio livre entre todas as parcelas/vasos (DIC)'),
                ('one_gradient', 'Havia variação em uma direção e todos os tratamentos foram sorteados dentro de cada bloco (DBC)'),
                ('two_gradients', 'Havia duas variações cruzadas (linhas e colunas), em grade quadrada sem repetir na linha/coluna (Quadrado latino)'),
                ('unsure', 'Ainda não tenho certeza'),
            ]:
                ttk.Radiobutton(box, text=lbl, value=val, variable=self.wizard_control_var, command=self._on_wizard_change).pack(anchor='w', pady=1)
        elif self.wizard_factors == 'two':
            valid_controls = {'uniform_all', 'blocks_all', 'split_areas', 'unsure'}
            if self.wizard_control not in valid_controls:
                self.wizard_control = 'unsure'
            self.wizard_control_var = tk.StringVar(value=self.wizard_control)
            tk.Label(box, text='Pergunta 2 · Como os dois fatores foram distribuídos no campo?', bg='#f4f7f1', fg=INK, font=(self.fontfamily, 9, 'bold')).pack(anchor='w', pady=(8, 2))
            for val, lbl in [
                ('uniform_all', 'As combinações A × B foram sorteadas livremente em ambiente uniforme (Fatorial em DIC)'),
                ('blocks_all', 'As combinações A × B foram sorteadas dentro de blocos completos (Fatorial em DBC)'),
                ('split_areas', 'Um fator ocupou áreas maiores (parcela principal) e o outro foi sorteado nas divisões internas (Parcelas subdivididas)'),
                ('unsure', 'Ainda não tenho certeza'),
            ]:
                ttk.Radiobutton(box, text=lbl, value=val, variable=self.wizard_control_var, command=self._on_wizard_change).pack(anchor='w', pady=1)
        else:
            self.wizard_control_var = tk.StringVar(value='unsure')

        rec = suggest_design_from_answers(self.wizard_factors, self.wizard_control)
        rec_box = tk.Frame(box, bg=WHITE, highlightbackground='#d7dfd2', highlightthickness=1, padx=12, pady=10)
        rec_box.pack(fill='x', pady=(10, 0))
        tk.Label(rec_box, text=rec['title'], bg=WHITE, fg=FOREST if rec['ready'] else '#8a5200', font=(self.fontfamily, 10, 'bold')).pack(anchor='w')
        tk.Label(rec_box, text=rec['message'], bg=WHITE, fg=INK, font=(self.fontfamily, 9), wraplength=780, justify='left').pack(anchor='w', pady=(2, 6 if rec['ready'] else 0))
        if rec['ready'] and rec['design']:
            ttk.Button(
                rec_box,
                text=f"Confirmar sugestão: {DESIGN_OPTIONS[rec['design']]['short']}",
                style='Primary.TButton',
                command=lambda d=rec['design'], fb=rec['factorialBlocks']: self._apply_wizard_suggestion(d, fb),
            ).pack(anchor='w')

    def _render_analysis_stage_two(self, ds: dict, config: dict, issues: dict[str, str]):
        panel = self.panel(
            '2. Como o experimento foi organizado?',
            self._dataset_design_suggestion()
        )
        design = config['design']
        self.design_choice_var = tk.StringVar(value=design)

        opts_frame = ttk.Frame(panel, style='Card.TFrame')
        opts_frame.pack(fill='x', pady=(0, 10))
        for key in ('dic', 'dbc', 'factorial', 'dql', 'split'):
            info = DESIGN_OPTIONS[key]
            is_sel = key == design
            row = tk.Frame(
                opts_frame,
                bg='#f2f6ee' if is_sel else WHITE,
                highlightbackground=FOREST if is_sel else '#dde4d7',
                highlightthickness=2 if is_sel else 1,
                padx=12, pady=7,
            )
            row.pack(fill='x', pady=3)
            ttk.Radiobutton(
                row,
                text=info['accessible'],
                value=key,
                variable=self.design_choice_var,
                command=lambda k=key: self.change_design(k),
            ).pack(side='left')
            tk.Label(
                row,
                text=info['technical'],
                bg='#f2f6ee' if is_sel else WHITE,
                fg=MUTED,
                font=(self.fontfamily, 9),
            ).pack(side='right')

        sel_info = DESIGN_OPTIONS[design]
        exp_box = tk.Frame(panel, bg='#f7f9f4', highlightbackground='#dbe3d4', highlightthickness=1, padx=14, pady=10)
        exp_box.pack(fill='x', pady=(4, 8))
        tk.Label(
            exp_box,
            text=f"{sel_info['short']} · {sel_info['technical']}",
            bg='#f7f9f4', fg=FOREST, font=(self.fontfamily, 10, 'bold'),
        ).pack(anchor='w')
        tk.Label(
            exp_box,
            text=f"{sel_info['description']} {sel_info['example']}",
            bg='#f7f9f4', fg=INK, font=(self.fontfamily, 10), wraplength=840, justify='left',
        ).pack(anchor='w', pady=(3, 2))
        tk.Label(
            exp_box,
            text='O delineamento escolhido deve representar o experimento realizado. A aparência da planilha, sozinha, não comprova qual delineamento foi utilizado.',
            bg='#f7f9f4', fg=MUTED, font=(self.fontfamily, 9), wraplength=840, justify='left',
        ).pack(anchor='w')

        wiz_bar = ttk.Frame(panel, style='Card.TFrame')
        wiz_bar.pack(fill='x', pady=(2, 0))
        ttk.Button(
            wiz_bar,
            text='Fechar assistente de escolha' if self.wizard_open else 'Preciso de ajuda para escolher',
            command=self._toggle_wizard,
        ).pack(side='left')
        if self.wizard_open:
            self._render_wizard_panel(panel)
        if issues.get('design'):
            self._inline_field_error(panel, issues['design'])
            if design != 'dic':
                res_bar = ttk.Frame(panel, style='Card.TFrame')
                res_bar.pack(fill='x', pady=(6, 0))
                ttk.Button(
                    res_bar,
                    text='Usar DIC nesta planilha',
                    style='Primary.TButton',
                    command=lambda: self.change_design('dic'),
                ).pack(side='left', padx=(0, 8))
                ttk.Button(
                    res_bar,
                    text=f'Carregar exemplo pronto de {DESIGN_OPTIONS[design]["short"]}',
                    command=lambda d=design: self.load_demo(d),
                ).pack(side='left')

    def _render_analysis_stage_three(self, ds: dict, config: dict, issues: dict[str, str], reading_cols: set[str]):
        design = config['design']
        rows = ds['rows']
        panel = self.panel(
            '3. Quais são os tratamentos?',
            'Tratamentos são as condições comparadas: cultivares, doses, produtos, manejos ou outras condições do ensaio.'
        )

        # Mostra estritamente os campos exigidos pelo delineamento ativo
        fields = []
        if design == 'dic':
            fields = [('treatment', 'Coluna dos tratamentos', ROLE_HINTS['treatment'])]
        elif design == 'dbc':
            fields = [
                ('treatment', 'Coluna dos tratamentos', ROLE_HINTS['treatment']),
                ('block', 'Coluna dos blocos', ROLE_HINTS['block']),
            ]
        elif design == 'factorial':
            fields = [
                ('factorA', 'Fator A', ROLE_HINTS['factorA']),
                ('factorB', 'Fator B', ROLE_HINTS['factorB']),
            ]
            if config.get('factorialBlocks'):
                fields.append(('block', 'Coluna dos blocos', ROLE_HINTS['block']))
        elif design == 'dql':
            fields = [
                ('treatment', 'Coluna dos tratamentos', ROLE_HINTS['treatment']),
                ('row', 'Linha do quadrado latino', ROLE_HINTS['row']),
                ('column', 'Coluna do quadrado latino', ROLE_HINTS['column']),
            ]
        else:  # split
            fields = [
                ('factorA', 'Fator da parcela', 'Fator da parcela: aplicado nas áreas maiores.'),
                ('factorB', 'Fator da subparcela', 'Fator da subparcela: aplicado nas divisões dessas áreas.'),
                ('block', 'Coluna dos blocos', ROLE_HINTS['block']),
            ]

        grid = ttk.Frame(panel, style='Card.TFrame')
        grid.pack(fill='x')
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

        for i, (key, label, hint_text) in enumerate(fields):
            choices = self.analysis_role_columns(key)
            cur_val = config.get(key, '')
            if cur_val in reading_cols:
                cur_val = ''
            cell = ttk.Frame(grid, style='Card.TFrame')
            cell.grid(row=i // 2, column=i % 2, sticky='new', padx=(0 if i % 2 == 0 else 12, 12 if i % 2 == 0 else 0), pady=(0, 10))
            f, v, b = self.combo(cell, label, cur_val, choices, hint=hint_text)
            f.pack(fill='x')
            self.config_vars[key] = v
            b.bind('<<ComboboxSelected>>', lambda _, k=key, var=v: self.set_config_value(k, var.get()))
            self._inline_field_error(cell, issues.get(key, ''))

        if design == 'factorial':
            blocked = tk.BooleanVar(value=bool(config.get('factorialBlocks')))
            ttk.Checkbutton(
                panel,
                text='Experimento fatorial conduzido em blocos completos casualizados (DBC)',
                variable=blocked,
                command=lambda: self.set_config_value('factorialBlocks', blocked.get(), True),
            ).pack(anchor='w', pady=(0, 10))

        # Detecção e contagem automáticas de tratamentos/combinações (sem pedir para digitar de novo!)
        preview = tk.Frame(panel, bg='#f7f9f4', highlightbackground='#dbe3d4', highlightthickness=1, padx=14, pady=10)
        preview.pack(fill='x', pady=(2, 10))
        if design in ('factorial', 'split'):
            fa_col = config.get('factorA', '')
            fb_col = config.get('factorB', '')
            if fa_col in ds['columns'] and fb_col in ds['columns'] and fa_col != fb_col:
                combo_info = storage.summarize_factorial_combinations(rows, fa_col, fb_col)
                a_txt = '  ·  '.join(f'{x["label"]} ({x["count"]})' for x in combo_info['levelsA'][:12])
                if len(combo_info['levelsA']) > 12:
                    a_txt += f'  (+{len(combo_info["levelsA"]) - 12} níveis)'
                b_txt = '  ·  '.join(f'{x["label"]} ({x["count"]})' for x in combo_info['levelsB'][:12])
                if len(combo_info['levelsB']) > 12:
                    b_txt += f'  (+{len(combo_info["levelsB"]) - 12} níveis)'
                c_txt = '  ·  '.join(f'{x["label"]} ({x["count"]})' for x in combo_info['combinations'][:12])
                if len(combo_info['combinations']) > 12:
                    c_txt += f'  (+{len(combo_info["combinations"]) - 12} combinações)'
                tk.Label(
                    preview,
                    text=f'Combinações A × B reconhecidas automaticamente ({combo_info["observedComboCount"]} combinações)',
                    bg='#f7f9f4', fg=FOREST, font=(self.fontfamily, 10, 'bold'),
                ).pack(anchor='w')
                self.wrapped_label(preview, f'Níveis de {fa_col}: {a_txt or "nenhum"}', style='CardText.TLabel', pady=(4, 2))
                self.wrapped_label(preview, f'Níveis de {fb_col}: {b_txt or "nenhum"}', style='CardText.TLabel', pady=(0, 2))
                self.wrapped_label(preview, f'Registros por combinação A × B: {c_txt or "nenhum"}', style='CardMuted.TLabel', pady=(0, 2))
            else:
                self.wrapped_label(preview, 'Selecione colunas distintas para os dois fatores para reconhecer automaticamente as combinações A × B.', style='CardMuted.TLabel')
        else:
            tr_col = config.get('treatment', '')
            if tr_col in ds['columns']:
                tr_sum = storage.summarize_factor_levels(rows, tr_col)
                names_line = ', '.join(x['label'] for x in tr_sum['levels'][:18])
                if tr_sum['uniqueCount'] > 18:
                    names_line += f' (+{tr_sum["uniqueCount"] - 18} outros)'
                counts_line = '  ·  '.join(f'{x["label"]}: {x["count"]} reg.' for x in tr_sum['levels'][:18])
                if tr_sum['uniqueCount'] > 18:
                    counts_line += f'  (+{tr_sum["uniqueCount"] - 18} outros)'
                tk.Label(
                    preview,
                    text=f'Tratamentos encontrados ({tr_sum["uniqueCount"]} níveis em "{tr_col}")',
                    bg='#f7f9f4', fg=FOREST, font=(self.fontfamily, 10, 'bold'),
                ).pack(anchor='w')
                self.wrapped_label(preview, names_line or 'Nenhum valor preenchido.', style='CardText.TLabel', pady=(3, 2))
                self.wrapped_label(preview, f'Registros por tratamento: {counts_line or "—"}', style='CardMuted.TLabel', pady=(0, 2))
            else:
                self.wrapped_label(preview, 'Selecione a coluna dos tratamentos para listar automaticamente os níveis e contagens.', style='CardMuted.TLabel')

        if design in ('dbc', 'split') or (design == 'factorial' and config.get('factorialBlocks')) or design == 'dql':
            self.wrapped_label(
                preview,
                'Distinção metodológica: blocos controlam variação conhecida da área; repetições independentes são parcelas/vasos sorteados separadamente; subamostras são várias leituras dentro da mesma unidade.',
                style='CardMuted.TLabel', pady=(4, 0),
            )

        # Controles de decisão sobre unidade / R1-Rn / várias datas aparecem em destaque SOMENTE quando necessário
        unit_diag_msg = self._analysis_unit_diagnostic_message(rows, config)
        has_repeated_unit_rows = bool(unit_diag_msg or config.get('aggregate') or issues.get('unit'))
        requires_unit_decision = bool(
            has_repeated_unit_rows
            or ds.get('meta', {}).get('requiresUnitConfirmation')
            or ds.get('meta', {}).get('derivedGroups')
        )
        if requires_unit_decision:
            dec_box = tk.Frame(panel, bg='#fff8e8' if (issues.get('unit') or unit_diag_msg) else '#f7f9f4',
                               highlightbackground='#e2c985' if (issues.get('unit') or unit_diag_msg) else '#dbe3d4',
                               highlightthickness=1, padx=14, pady=10)
            dec_box.pack(fill='x', pady=(2, 8))
            tk.Label(
                dec_box,
                text='Conferência de unidade experimental, leituras repetidas (R1–Rn) e datas',
                bg=dec_box['bg'], fg='#734b08' if (issues.get('unit') or unit_diag_msg) else FOREST,
                font=(self.fontfamily, 10, 'bold'),
            ).pack(anchor='w')
            if unit_diag_msg:
                tk.Label(
                    dec_box, text=unit_diag_msg, bg=dec_box['bg'], fg=INK,
                    font=(self.fontfamily, 9), wraplength=820, justify='left',
                ).pack(anchor='w', pady=(4, 6))
            elif ds.get('meta', {}).get('derivedGroups'):
                grp_names = ', '.join(ds['meta']['derivedGroups'])
                tk.Label(
                    dec_box,
                    text=f'Leituras repetidas R1–Rn detectadas ({grp_names}): a análise usa automaticamente as médias por linha para não contar subamostras como unidades independentes.',
                    bg=dec_box['bg'], fg=INK, font=(self.fontfamily, 9), wraplength=820, justify='left',
                ).pack(anchor='w', pady=(4, 6))

            if has_repeated_unit_rows:
                agg_var = tk.BooleanVar(value=bool(config.get('aggregate', False)))
                ttk.Checkbutton(
                    dec_box,
                    text='Há várias subamostras da mesma unidade em linhas diferentes: agrupar pela média antes da ANOVA (preserva dados originais)',
                    variable=agg_var,
                    command=lambda: self.set_config_value('aggregate', agg_var.get(), True),
                ).pack(anchor='w', pady=(2, 4))
                if agg_var.get() or issues.get('unit'):
                    unit_agg = '' if config.get('unit', '') in reading_cols else config.get('unit', '')
                    uf, uv, _ = self.combo(
                        dec_box,
                        'Coluna que identifica a unidade experimental',
                        unit_agg,
                        self.analysis_role_columns('unit', include_blank=not agg_var.get()),
                        command=lambda v: self.set_config_value('unit', v),
                        hint=ROLE_HINTS['unit'],
                    )
                    uf.pack(fill='x', pady=(4, 2))
                    self._inline_field_error(dec_box, issues.get('unit', ''))
            if ds.get('meta', {}).get('derivedGroups'):
                ttk.Button(
                    dec_box,
                    text='Configurar leituras R1–Rn…',
                    command=self.reading_groups_dialog,
                ).pack(anchor='w', pady=(4, 0))

    def _toggle_result_option(self, attr_name: str, value: bool):
        setattr(self, attr_name, bool(value))
        if self.view == 'analysis':
            self.show_view('analysis')

    def _render_analysis_advanced_section(self, ds: dict, config: dict, issues: dict[str, str], reading_cols: set[str]):
        adv_wrap = ttk.Frame(self.scroll.body, style='Main.TFrame')
        adv_wrap.pack(fill='x', pady=(0, 12))
        ttk.Button(
            adv_wrap,
            text='▾ Opções avançadas' if self.advanced_open else '▸ Opções avançadas',
            command=self._toggle_advanced_options,
        ).pack(anchor='w')
        if not self.advanced_open:
            return

        adv_panel = self.panel(
            'Opções avançadas',
            'Nível de significância, detalhes dos diagnósticos estatísticos e ajustes adicionais das colunas.'
        )
        top = ttk.Frame(adv_panel, style='Card.TFrame')
        top.pack(fill='x', pady=(0, 8))
        top.columnconfigure(0, weight=1)
        top.columnconfigure(1, weight=1)
        top.columnconfigure(2, weight=1)

        f_alpha, _, _ = self.combo(
            top,
            'Nível de significância (α)',
            f"{config['alpha'] * 100:g}%",
            ['1%', '5%', '10%'],
            width=12,
            command=lambda v: self.set_config_value('alpha', float(v.rstrip('%')) / 100),
            hint='Padrão usual: 5% (α = 0,05).',
        )
        f_alpha.grid(row=0, column=0, sticky='ew', padx=(0, 10))

        all_cols_with_none = self.analysis_role_columns('unit', include_blank=True)
        unit_cur = '' if config.get('unit', '') in reading_cols else config.get('unit', '')
        uf, uv, ub = self.combo(
            top, 'Coluna da unidade experimental (opcional)',
            unit_cur, all_cols_with_none, hint=ROLE_HINTS['unit'],
        )
        uf.grid(row=0, column=1, sticky='ew', padx=(0, 10))
        ub.bind('<<ComboboxSelected>>', lambda _: self.set_config_value('unit', uv.get()))

        date_cur = '' if config.get('date', '') in reading_cols else config.get('date', '')
        df_w, dv, db = self.combo(
            top, 'Coluna de data de avaliação (opcional)',
            date_cur, all_cols_with_none, hint=ROLE_HINTS['date'],
        )
        df_w.grid(row=0, column=2, sticky='ew')
        db.bind('<<ComboboxSelected>>', lambda _: self.set_config_value('date', dv.get()))

        diag_var = tk.BooleanVar(value=self.show_diagnostics_details)
        ttk.Checkbutton(
            adv_panel,
            text='Exibir detalhes dos diagnósticos sobre os resíduos (Shapiro–Wilk, Jarque–Bera e Brown–Forsythe)',
            variable=diag_var,
            command=lambda: self._toggle_result_option('show_diagnostics_details', diag_var.get()),
        ).pack(anchor='w', pady=(4, 2))

        holm_var = tk.BooleanVar(value=self.show_holm_table)
        ttk.Checkbutton(
            adv_panel,
            text='Exibir tabela complementar de comparações múltiplas (teste t com ajuste de Holm)',
            variable=holm_var,
            command=lambda: self._toggle_result_option('show_holm_table', holm_var.get()),
        ).pack(anchor='w', pady=(2, 6))

        ttk.Checkbutton(
            adv_panel,
            text='Confirmo que as unidades experimentais são independentes e que o modelo selecionado corresponde ao ensaio realizado.',
            variable=self.confirm_var,
            command=self.confirm_units,
        ).pack(anchor='w', pady=(2, 8))

        adj_bar = ttk.Frame(adv_panel, style='Card.TFrame')
        adj_bar.pack(fill='x')
        ttk.Button(adj_bar, text='Editar papéis e metadados das colunas…', command=self.column_mapping_dialog).pack(side='left', padx=(0, 10))
        ttk.Button(adj_bar, text='Configurar grupos de leituras R1–Rn…', command=self.reading_groups_dialog).pack(side='left')

    def view_analysis(self):
        self.workflow_bar(3 if not self.confirmed else 5)
        ds = self.dataset
        self.heading(
            f"3. Análise estatística · {ds.get('crop', 'Cultura agrícola')}",
            f"Experimento ativo: {ds['name']}",
            'Configure a análise em três etapas curtas na mesma tela, confira o resumo e clique em "Conferir e analisar".'
        )
        self._render_mismatched_roles_banner()

        config = self.config
        self.config_vars = {}
        self.confirm_var = tk.BooleanVar(value=self.confirmed)
        reading_cols = self._summarized_reading_columns()
        issues = analyze_config_field_issues(ds, config)

        self._render_analysis_stage_one(ds, config, issues, reading_cols)
        self._render_analysis_stage_two(ds, config, issues)
        self._render_analysis_stage_three(ds, config, issues, reading_cols)
        self._render_analysis_advanced_section(ds, config, issues, reading_cols)

        summary_card = self.panel(
            'Resumo da análise antes de executar',
            'Confira em linguagem direta o que será analisado antes de rodar os cálculos.'
        )
        summary_text = build_pre_analysis_summary(ds, config)
        self.wrapped_label(summary_card, summary_text, style='CardTitle.TLabel', pady=(0, 6))
        if issues or self.analysis_inline_alert:
            first_err = self.analysis_inline_alert or next(iter(issues.values()))
            self.wrapped_label(
                summary_card,
                f'Como resolver antes de analisar: {first_err}',
                style='Warning.TLabel', pady=(0, 8),
            )
            if config['design'] != 'dic':
                fix_bar = ttk.Frame(summary_card, style='Card.TFrame')
                fix_bar.pack(fill='x', pady=(0, 8))
                ttk.Button(
                    fix_bar,
                    text='Usar DIC nesta planilha',
                    command=lambda: self.change_design('dic'),
                ).pack(side='left', padx=(0, 8))
                ttk.Button(
                    fix_bar,
                    text=f'Carregar exemplo pronto de {DESIGN_OPTIONS[config["design"]]["short"]}',
                    command=lambda d=config['design']: self.load_demo(d),
                ).pack(side='left')
        if ds.get('meta', {}).get('notes'):
            self.wrapped_label(summary_card, 'Notas do experimento: ' + ' | '.join(ds['meta']['notes'][:2]), style='CardMuted.TLabel', pady=(0, 8))

        actions = ttk.Frame(summary_card, style='Card.TFrame')
        actions.pack(fill='x')
        self.run_button = ttk.Button(
            actions,
            text='Conferir e analisar' if not self.busy else 'Calculando…',
            command=self.run_analysis,
            style='Primary.TButton',
            state='normal' if not self.busy else 'disabled',
        )
        self.run_button.pack(side='left')
        ttk.Button(actions, text='Abrir exemplo de Milho neste modelo', command=lambda: self.load_demo(config['design'])).pack(side='left', padx=10)
        if self.busy:
            pbar = ttk.Progressbar(actions, mode='indeterminate', length=160)
            pbar.pack(side='left', padx=10)
            pbar.start(12)

        if self.result:
            self.render_result()
        else:
            self.notice(
                'Verificações automáticas na execução: completude numérica da resposta, graus de liberdade do resíduo, '
                'balanceamento exigido por DBC/Fatorial/DQL/Subdivididas, identificadores repetidos e dependência temporal por múltiplas datas, '
                'além de alertas para contagens, proporções, respostas binárias e escores ordinais. '
                'Não implementa medidas repetidas no tempo, modelos mistos, GLM ou desdobramento automático de interações.'
            )

    def _analysis_unit_diagnostic_message(self, rows: list[dict], config: dict) -> str:
        """Inspeciona as colunas de unidade e data mapeadas antes de rodar a ANOVA, para apontar unidades repetidas com clareza."""
        unit_col = str(config.get('unit') or '').strip()
        if not unit_col:
            return ''
        date_col = str(config.get('date') or '').strip()
        counts = defaultdict(int)
        dates_by_unit = defaultdict(set)
        missing_count = 0
        for row in rows:
            uid = storage._id_text(row.get(unit_col))
            if not uid:
                missing_count += 1
                continue
            counts[uid] += 1
            if date_col:
                dt = storage._id_text(row.get(date_col))
                if dt:
                    dates_by_unit[uid].add(dt)
        if missing_count:
            return (
                f'Atenção: há {missing_count} registro(s) sem identificador preenchido na coluna "{unit_col}". '
                'Preencha todos os identificadores ou desmarque a coluna de unidade antes de executar.'
            )
        repeated = {u: c for u, c in counts.items() if c > 1}
        if not repeated:
            return ''
        multi_date = [u for u in repeated if len(dates_by_unit.get(u, ())) > 1]
        if multi_date:
            return (
                f'Medidas repetidas detectadas: a coluna "{unit_col}" possui avaliações em múltiplas datas ({date_col}) '
                f'para {len(multi_date)} unidade(s) (ex.: {", ".join(multi_date[:4])}). '
                'A ANOVA comum e a agregação de subamostras não devem misturar datas diferentes da mesma unidade; filtre uma única data.'
            )
        examples = ', '.join(f'{u} ({c}×)' for u, c in list(repeated.items())[:4])
        if config.get('aggregate'):
            return (
                f'Identificadores repetidos em "{unit_col}" ({len(rows)} linhas para {len(counts)} unidades; ex.: {examples}). '
                'A agregação pela média da unidade está marcada e será aplicada apenas se fatores e datas forem consistentes e não houver linhas sem resposta.'
            )
        return (
            f'Identificadores repetidos detectados em "{unit_col}": {len(rows)} registros para {len(counts)} unidades distintas (ex.: {examples}). '
            'Contar várias linhas da mesma unidade como independentes infla os graus de liberdade e a significância. '
            'Atribua identificadores exclusivos, remova duplicatas acidentais ou marque explicitamente a agregação de subamostras abaixo.'
        )

    def set_config_value(self, key, value, redraw=False):
        self.config[key] = value
        if key == 'response' and value in self.dataset['columns']:
            self.variable = value
        self.result = None
        self.aggregation_summary = None
        self.analysis_inline_alert = ''
        self.revision += 1
        self.autosave()
        if redraw:
            self.show_view('analysis')
        elif hasattr(self, 'run_button') and self.run_button.winfo_exists():
            self.show_view('analysis')

    def change_design(self, design):
        self.set_config_value('design', design, True)

    def confirm_units(self):
        self.confirmed = self.confirm_var.get()
        self.result = None
        self.aggregation_summary = None
        self.analysis_inline_alert = ''
        self.revision += 1
        self.autosave()
        self.show_view('analysis')

    def prepared_analysis_rows(self):
        rows = deepcopy(self.dataset['rows'])
        config = deepcopy(self.config)
        agg_summary = None
        if config.get('aggregate'):
            rows, agg_summary = storage.aggregate_by_unit(rows, config)
            config['aggregated'] = True
        else:
            config['aggregated'] = False
        if config.get('response'):
            config['variableMeta'] = self._variable_meta(config['response'])
        if config['design'] in ('dic', 'dbc', 'dql') and len({str(r.get(config.get('treatment'))) for r in rows}) > 60:
            raise ValueError('São aceitos até 60 tratamentos por análise com comparações. Confira a coluna de tratamento.')
        self.aggregation_summary = agg_summary
        return rows, config

    def run_analysis(self):
        if self.busy:
            return
        issues = analyze_config_field_issues(self.dataset, self.config)
        if issues:
            first_msg = next(iter(issues.values()))
            self.analysis_inline_alert = first_msg
            self.status.set('Confira os campos destacados na tela antes de executar a análise.')
            if self.view == 'analysis':
                self.show_view('analysis')
            return
        try:
            rows, config = self.prepared_analysis_rows()
        except ValueError as exc:
            self.analysis_inline_alert = str(exc)
            self.status.set('Confira os campos destacados na tela antes de executar a análise.')
            if self.view == 'analysis':
                self.show_view('analysis')
            return
        self.analysis_inline_alert = ''
        self.confirmed = True
        if hasattr(self, 'confirm_var'):
            self.confirm_var.set(True)
        self.busy = True
        self.status.set(f'Calculando ANOVA para "{self.dataset["name"]}"… aguarde.')
        self.run_button.configure(state='disabled', text='Calculando…')
        exp_id = self.active_exp_id
        revision = self.revision
        notes = deepcopy(self.dataset.get('meta', {}).get('notes', []))
        agg_summary = deepcopy(self.aggregation_summary)
        def work():
            try:
                result = analyze(rows, config)
                if agg_summary:
                    result['aggregationSummary'] = agg_summary
                    if agg_summary.get('multipleDatesPerUnit'):
                        result['warnings'].append(
                            'Atenção temporal: unidades agregadas possuíam medições em várias datas; a média por unidade resumiu todas as datas juntas.'
                        )
                for note in notes:
                    if note not in result['warnings']:
                        result['warnings'].append(note)
                self.result_queue.put((exp_id, revision, result, None))
            except Exception as exc:
                logging.exception('Falha na análise')
                self.result_queue.put((exp_id, revision, None, str(exc)))
        # Coleta referências órfãs de Variable/Image do Tk na thread principal antes de iniciar uma thread de trabalho.
        gc.collect()
        threading.Thread(target=work, daemon=True).start()

    def poll_results(self):
        try:
            try:
                item = self.result_queue.get_nowait()
            except queue.Empty:
                pass
            else:
                self.busy = False
                if len(item) == 3:
                    exp_id = self.active_exp_id
                    revision, result, error = item
                else:
                    exp_id, revision, result, error = item
                target_exp = next((e for e in self.experiments if e['id'] == exp_id), None)
                if target_exp is not None and revision == target_exp['revision']:
                    target_exp['result'] = result
                    if exp_id == self.active_exp_id:
                        self.analysis_inline_alert = str(error) if error else ''
                        self.status.set('Análise concluída com sucesso.' if not error else 'Não foi possível concluir a análise. Confira a orientação destacada na tela.')
                        if self.view == 'analysis':
                            self.show_view('analysis')
                else:
                    if exp_id == self.active_exp_id:
                        self.status.set('Os dados ou configurações mudaram durante o cálculo. Execute a análise novamente.')
                        if self.view == 'analysis':
                            self.show_view('analysis')
        finally:
            try:
                if self.winfo_exists():
                    prev_after = getattr(self, '_poll_after_id', None)
                    if prev_after:
                        try:
                            self.after_cancel(prev_after)
                        except tk.TclError:
                            pass
                    self._poll_after_id = self.after(120, self.poll_results)
            except tk.TclError:
                pass

    def _plain_language_conclusion(self, result: dict, config: dict) -> tuple[str, str]:
        alpha = config['alpha']
        alpha_str = f"{fmt(alpha * 100, 0)}%"
        if not result.get('inferenceAvailable', True):
            return (
                'Ajuste matematicamente exato (erro residual nulo ou quase zero): os testes F e p-valores não se aplicam.',
                'Verifique se os dados inseridos são médias repetidas ou valores sem variação entre repetições.'
            )
        design = config['design']
        table_map = {r['source']: r for r in result['table']}
        if design in ('dic', 'dbc', 'dql'):
            tr = table_map.get('Tratamentos')
            if tr and tr.get('p') is not None:
                if tr['p'] < alpha:
                    return (
                        f"Há evidência estatística de diferença entre os níveis de {config.get('treatment', 'tratamento')} (F = {fmt(tr['f'], 4)}; p = {pformat(tr['p'])} < {alpha_str}).",
                        'Pelo menos dois tratamentos diferem em média. Consulte o Teste de Tukey (letras e DMS) e as comparações múltiplas abaixo.'
                    )
                return (
                    f"O teste F global não detectou diferença estatisticamente significativa para {config.get('treatment', 'tratamento')} no nível de {alpha_str} (F = {fmt(tr['f'], 4)}; p = {pformat(tr['p'])}).",
                    'Importante: não detectar diferença NÃO comprova igualdade entre os tratamentos.'
                )
        elif design in ('factorial', 'split'):
            inter = table_map.get('Interação A × B')
            fa = table_map.get('Fator A') or table_map.get('Fator A (parcela)')
            fb = table_map.get('Fator B') or table_map.get('Fator B (subparcela)')
            if inter and inter.get('p') is not None:
                if inter['p'] < alpha:
                    return (
                        f"A interação {config.get('factorA')} × {config.get('factorB')} é estatisticamente significativa (F = {fmt(inter['f'], 4)}; p = {pformat(inter['p'])} < {alpha_str}).",
                        'Como há interação significativa, o efeito de um fator depende do nível do outro. Interprete as médias das combinações A × B em conjunto antes dos fatores isolados.'
                    )
                parts = []
                if fa and fa.get('p') is not None:
                    parts.append(f"{config.get('factorA')}: p = {pformat(fa['p'])} ({'diferença detectada' if fa['p'] < alpha else 'não detectada'})")
                if fb and fb.get('p') is not None:
                    parts.append(f"{config.get('factorB')}: p = {pformat(fb['p'])} ({'diferença detectada' if fb['p'] < alpha else 'não detectada'})")
                return (
                    f"Não foi detectada interação {config.get('factorA')} × {config.get('factorB')} significativa no nível de {alpha_str} (p = {pformat(inter['p'])}).",
                    f"{' · '.join(parts)}. Não detectar efeito ou interação não comprova igualdade; consulte também as médias das combinações."
                )
        return ('Confira a tabela da ANOVA e os diagnósticos abaixo.', 'Avalie os valores F, p-valores e pressupostos do modelo.')

    def render_result(self):
        result = self.result
        config = self.config
        ds = self.dataset
        unit_text = self.display_unit(config['response'])
        vmeta = self._variable_meta(config['response'])
        headline, explanation = self._plain_language_conclusion(result, config)
        sub_info = (
            f"Experimento: {ds['name']}  ·  Cultura: {ds.get('crop', 'Cultura agrícola')}  ·  "
            f"Variável: {config['response']} (Unidade: {unit_text})  ·  Unidades analisadas: {result['n']}"
        )
        if ds.get('experimentalUnit'):
            sub_info += f"  ·  Unidade exp.: {ds['experimentalUnit']}"
        summary = self.panel(f"Passo 5 · Resultado · {DESIGNS[config['design']][0]}", sub_info)
        self.wrapped_label(summary, headline, style='CardTitle.TLabel', pady=(0, 4))
        self.wrapped_label(summary, explanation, style='CardText.TLabel', pady=(0, 8))
        if vmeta['description']:
            self.wrapped_label(summary, f"Descrição da variável: {vmeta['description']}", style='CardMuted.TLabel', pady=(0, 4))
        cv_label = 'CV residual da subparcela' if config['design'] == 'split' else 'CV residual da ANOVA'
        se_txt = fmt(result.get('residualSE'), 4) if result.get('residualSE') is not None else 'ver EPM por grupo'
        metrics_line = (
            f"Média geral: {fmt(result['grandMean'], 4)}   |   "
            f"Desvio padrão residual: {fmt(result.get('residualSD'), 4)}   |   "
            f"Erro padrão da média: {se_txt}   |   "
            f"{cv_label}: {fmt(result['cv']) + '%' if result['cv'] is not None else '—'}   |   "
            f"GL do erro: {result['dfError']}   |   "
            f"QM do erro: {fmt(result['msError'], 4)}   |   "
            f"α: {fmt(config['alpha'] * 100, 0)}%"
        )
        self.wrapped_label(summary, metrics_line, style='CardMuted.TLabel', pady=(0, 4))
        if result.get('wholePlotError'):
            wp = result['wholePlotError']
            wp_cv = fmt(wp['cv']) + '%' if wp.get('cv') is not None else '—'
            self.wrapped_label(
                summary,
                f"CV da parcela principal: {wp_cv} (GL = {wp['df']}; QM = {fmt(wp['ms'], 4)}) · "
                "Fator A testado contra Erro da parcela; Fator B e A × B testados contra Erro da subparcela.",
                style='CardMuted.TLabel', pady=(4, 4)
            )
        if result.get('aggregationSummary'):
            agg = result['aggregationSummary']
            self.wrapped_label(
                summary,
                f"Agregação de subamostras aplicada: {agg['rawRowCount']} registros originais → {agg['unitCount']} unidades analisadas "
                f"(agrupadas por \"{agg['unitColumn']}\"; {agg['formula']} {agg['missingRule']})",
                style='CardMuted.TLabel', pady=(4, 4)
            )
        self.wrapped_label(
            summary,
            'Diferença entre CVs: o CV residual da ANOVA mede a precisão experimental após descontar os efeitos do modelo; '
            'o CV descritivo (na tabela de grupos) mede a dispersão bruta dentro de cada grupo.',
            style='CardMuted.TLabel', pady=(2, 8)
        )
        export_bar = ttk.Frame(summary, style='Card.TFrame')
        export_bar.pack(fill='x', pady=(6, 0))
        ttk.Button(export_bar, text='Exportar estilo AgroEstat (.rtf)…', style='Primary.TButton', command=self.export_rtf_report).pack(side='left', padx=(0, 8))
        ttk.Button(export_bar, text='Salvar relatório (HTML)…', command=self.export_report).pack(side='left', padx=(0, 8))
        ttk.Button(export_bar, text='Exportar ANOVA (CSV)…', command=self.export_anova).pack(side='left', padx=(0, 8))
        ttk.Button(export_bar, text='Exportar médias (CSV)…', command=self.export_analysis_groups).pack(side='left', padx=(0, 8))
        ttk.Button(export_bar, text='Salvar projeto JSON', command=self.save_project).pack(side='left')

        if result['warnings']:
            self.notice('Limitações, pressupostos e avisos:\n• ' + '\n• '.join(result['warnings']), warning=True)

        panel = self.panel('Tabela de Análise de Variância (ANOVA)',
                           f"{result['method']} · ** p < 0,01; * p < 0,05; NS não significativo (p ≥ 0,05).")
        self.table(
            panel,
            ['Fonte de variação', 'GL', 'SQ', 'QM', 'Estatística F', 'Sig.', 'p-valor', 'Erro usado no teste'],
            [[r['source'], r['df'], fmt(r['ss'], 4), fmt(r['ms'], 4), fmt(r['f'], 4), r.get('sig') or '—', pformat(r['p']), r.get('errorName') or '—'] for r in result['table']],
            height=min(10, len(result['table'])),
            widths=[185, 55, 105, 105, 95, 50, 95, 155]
        )

        groups_panel = self.panel(
            'Estatística descritiva e médias observadas por grupo / combinação',
            f"Cultura: {ds.get('crop', '')} · Variável: {config['response']} (Unidade: {unit_text})"
        )
        self.table(
            groups_panel,
            ['Grupo / Combinação', 'n', 'Média', 'Variância', 'Desvio padrão', 'Erro padrão (EPM)', 'CV descritivo (%)', 'Mediana', 'Mínimo', 'Máximo'],
            [[g['name'], g['n'], fmt(g['mean'], 4), fmt(g['variance'], 4), fmt(g['sd'], 4), fmt(g['se'], 4), fmt(g['cv'], 2), fmt(g['median'], 4), fmt(g['min'], 4), fmt(g['max'], 4)] for g in result['groups']],
            height=min(10, max(3, len(result['groups']))),
            widths=[160, 45, 90, 95, 95, 105, 115, 85, 80, 80]
        )

        if result.get('marginalA') and result.get('marginalB'):
            marg_panel = self.panel(
                'Médias marginais dos Fatores A e B',
                'Avalie o p-valor da Interação A × B antes de interpretar os efeitos principais isoladamente.'
            )
            m_rows = (
                [[f"{config.get('factorA')}: {g['name']}", g['n'], fmt(g['mean'], 4), fmt(g['variance'], 4), fmt(g['sd'], 4), fmt(g['cv'], 2)] for g in result['marginalA']] +
                [[f"{config.get('factorB')}: {g['name']}", g['n'], fmt(g['mean'], 4), fmt(g['variance'], 4), fmt(g['sd'], 4), fmt(g['cv'], 2)] for g in result['marginalB']]
            )
            self.table(marg_panel, ['Fator e nível', 'n', 'Média marginal', 'Variância', 'Desvio padrão', 'CV descritivo (%)'], m_rows, height=min(8, len(m_rows)))

        if result.get('tukey'):
            self._render_tukey_panel(f"Comparação de médias — Teste de Tukey ({config['response']})", result['tukey'], allow_export=True)
        if result.get('tukeyA'):
            self._render_tukey_panel(
                f"Teste de Tukey · {config.get('factorA', 'Fator A')} (médias marginais)",
                result['tukeyA'],
                extra_note='Interprete primeiro a Interação A × B; em parcelas subdivididas, Fator A utiliza o Erro da parcela.'
            )
        if result.get('tukeyB'):
            self._render_tukey_panel(
                f"Teste de Tukey · {config.get('factorB', 'Fator B')} (médias marginais)",
                result['tukeyB'],
                extra_note='Interprete primeiro a Interação A × B antes de comparar médias marginais isoladamente.'
            )

        if result.get('comparisons') and self.show_holm_table:
            pairs = self.panel(
                'Comparações múltiplas complementares (Teste t com ajuste de Holm)',
                'Testes t bilaterais com erro residual agrupado da ANOVA e ajuste sequencial de Holm para todos os pares.'
            )
            self.table(
                pairs,
                ['Grupo A', 'Grupo B', 'Diferença (A − B)', 'Erro padrão', 'Estatística t', 'GL', 'p sem ajuste', 'p ajustado (Holm)', 'Conclusão (α = ' + fmt(config['alpha'] * 100, 0) + '%)'],
                [[
                    r['a'], r['b'], fmt(r['diff'], 4), fmt(r['se'], 4), fmt(r['t'], 4), r['df'],
                    pformat(r['pRaw']), pformat(r['p']),
                    'Diferença detectada' if r['significant'] else 'Não detectada (não prova igualdade)'
                ] for r in result['comparisons']],
                height=min(10, len(result['comparisons'])),
                widths=[120, 120, 115, 95, 95, 55, 95, 115, 240]
            )
            ttk.Button(pairs, text='Exportar comparações t-Holm (CSV)…', command=self.export_comparisons).pack(anchor='w', pady=(10, 0))

        plot = self.panel(
            f"Gráficos de diagnóstico dos resíduos · {ds.get('crop', '')} · {self._axis_label(config['response'])}",
            'Esquerda: resíduos vs. valores ajustados. Direita: gráfico Q–Q normal dos resíduos.'
        )
        figure = Figure(figsize=(8.6, 3.6), dpi=100, facecolor=WHITE)
        a, b = figure.subplots(1, 2)
        residuals = np.array([r['residual'] for r in result['residuals']])
        fitted = np.array([r['fitted'] for r in result['residuals']])
        a.scatter(fitted, residuals, s=26, color=FOREST, alpha=.75)
        a.axhline(0, color='#92a17e', linestyle='--', linewidth=1)
        a.set_title('Resíduos vs. Valores ajustados', fontsize=10, color=FOREST)
        a.set_xlabel(f"Ajustado ({self._axis_label(config['response'])})", fontsize=9)
        a.set_ylabel('Resíduos', fontsize=9)
        if len(residuals) > 1 and np.ptp(residuals) > 0:
            from scipy.stats import probplot
            (theoretical, ordered), (slope, intercept, _) = probplot(residuals, dist='norm')
            b.scatter(theoretical, ordered, s=22, color=FOREST)
            b.plot(theoretical, slope * theoretical + intercept, color='#b0bd84', linewidth=1.2)
        else:
            b.scatter(np.zeros_like(residuals), residuals, s=22, color=FOREST)
        b.set_title('Gráfico Q–Q Normal dos resíduos', fontsize=10, color=FOREST)
        b.set_xlabel('Quantis normais teóricos', fontsize=9)
        b.set_ylabel('Resíduos ordenados', fontsize=9)
        self.style_axes(a)
        self.style_axes(b)
        figure.tight_layout(pad=2)
        self.add_plot(plot, figure)

        if self.show_diagnostics_details:
            diag = self.panel('Testes de diagnóstico sobre os resíduos e suas limitações',
                              'Diagnósticos exploratórios (Shapiro–Wilk, Jarque–Bera e Brown–Forsythe) têm baixo poder em amostras pequenas e aplicam-se a resíduos ajustados.')
            for name, item in result.get('diagnostics', {}).items():
                if isinstance(item, dict):
                    stat_txt = f"estatística = {fmt(item.get('statistic'), 4)} · " if item.get('statistic') is not None else ''
                    ttk.Label(diag, text=f"{item.get('name', name)}  ({stat_txt}p = {pformat(item.get('p'))})", style='CardTitle.TLabel').pack(anchor='w', pady=(8, 2))
                    self.wrapped_label(diag, f"{item.get('interpretation', '')} {item.get('warning', '')}".strip(), style='CardMuted.TLabel', pady=(0, 6))
            if result.get('diagnostics', {}).get('note'):
                self.wrapped_label(diag, result['diagnostics']['note'], style='CardMuted.TLabel', pady=(4, 0))

        rtf_panel = self.panel(
            'Relatório textual formatado (estilo AgroEstat)',
            'Prévia pronta para copiar ou salvar em arquivo .rtf (compatível com Word, WordPad e LibreOffice).'
        )
        formatted_text = build_anova_text_report(result, ds, config)
        txt_box = tk.Text(rtf_panel, wrap='none', height=16, bg='#fbfcf8', fg=INK, relief='solid', borderwidth=1,
                          font=self.fonts['mono'], padx=10, pady=8)
        txt_y = ttk.Scrollbar(rtf_panel, orient='vertical', command=txt_box.yview)
        txt_x = ttk.Scrollbar(rtf_panel, orient='horizontal', command=txt_box.xview)
        txt_box.configure(yscrollcommand=txt_y.set, xscrollcommand=txt_x.set)
        txt_frame = ttk.Frame(rtf_panel, style='Card.TFrame')
        txt_frame.pack(fill='both', expand=True)
        txt_frame.rowconfigure(0, weight=1)
        txt_frame.columnconfigure(0, weight=1)
        txt_box.grid(in_=txt_frame, row=0, column=0, sticky='nsew')
        txt_y.grid(in_=txt_frame, row=0, column=1, sticky='ns')
        txt_x.grid(in_=txt_frame, row=1, column=0, sticky='ew')
        txt_box.insert('1.0', formatted_text)
        txt_box.configure(state='disabled')
        rtf_btns = ttk.Frame(rtf_panel, style='Card.TFrame')
        rtf_btns.pack(fill='x', pady=(10, 0))
        ttk.Button(rtf_btns, text='Salvar relatório (.rtf)…', style='Primary.TButton', command=self.export_rtf_report).pack(side='left', padx=(0, 8))
        ttk.Button(rtf_btns, text='Copiar texto para área de transferência', command=lambda t=formatted_text: self._copy_text(t)).pack(side='left')

        self.notice('Lembrete: não detectar diferença estatística não comprova igualdade entre tratamentos, e significância estatística não mede importância agronômica.')

    def _copy_text(self, text: str):
        self.clipboard_clear()
        self.clipboard_append(text)
        self.status.set('Relatório copiado para a área de transferência.')

    def _render_tukey_panel(self, title: str, tukey: dict, allow_export: bool = False, extra_note: str = ''):
        subtitle = tukey['method']
        if extra_note:
            subtitle += f" {extra_note}"
        panel = self.panel(title, subtitle)
        self.table(
            panel,
            ['Tratamento / Grupo', 'n', 'Média', 'Grupo (Tukey)', 'EPM (modelo)', 'Desvio padrão'],
            [[g['name'], g['n'], fmt(g['mean'], 4), g['letters'], fmt(g.get('modelSE'), 4), fmt(g.get('sd'), 4)] for g in tukey['groups']],
            height=min(10, max(3, len(tukey['groups']))),
            widths=[180, 55, 115, 120, 120, 120]
        )
        if tukey.get('equalN'):
            dms_txt = (
                f"DMS (5%) = {fmt(tukey['dms5'], 4)}   |   "
                f"DMS (1%) = {fmt(tukey['dms1'], 4)}   |   "
                f"Médias seguidas da mesma letra não diferem entre si ao nível α = {fmt(tukey['alpha'] * 100, 0)}%."
            )
        else:
            dms_txt = (
                f"DMS aprox. pela média harmônica: DMS(5%) = {fmt(tukey['dmsHarmonic5'], 4)}   |   "
                f"DMS(1%) = {fmt(tukey['dmsHarmonic1'], 4)}   ·   "
                f"A atribuição de letras usa os tamanhos reais n_i e n_j em cada par (Tukey-Kramer)."
            )
        self.wrapped_label(panel, dms_txt, style='CardMuted.TLabel', pady=(8, 4))
        if allow_export:
            ttk.Button(panel, text='Exportar pares Tukey (CSV)…', command=self.export_tukey).pack(anchor='w', pady=(4, 0))

    def _format_equation(self, slope, intercept) -> str:
        if slope is None or intercept is None:
            return '—'
        sign = '+' if intercept >= 0 else '−'
        return f"y = {fmt(slope, 3)}x {sign} {fmt(abs(intercept), 3)}"

    def _compare_table_rows(self, pairs) -> list[list]:
        return [
            [
                p['variable'], self.display_unit(p['variable']),
                p['n'],
                p['nUnits'] if p.get('nUnits') is not None else '—',
                fmt(p['pearsonR'], 3), pformat(p['pearsonP']),
                fmt((p['rSquared'] or 0) * 100, 1) + '%' if p['rSquared'] is not None else '—',
                fmt(p['spearmanRho'], 3), pformat(p['spearmanP']),
                self._format_equation(p['slope'], p['intercept']),
                p['note'] if p['note'] else f"{p['strength'].capitalize()} ({p['direction']})",
            ]
            for p in pairs
        ]

    @staticmethod
    def _html_table(headers, rows) -> str:
        esc = lambda value: html.escape(str(value))
        return (
            '<table><thead><tr>' +
            ''.join('<th>' + esc(c) + '</th>' for c in headers) +
            '</tr></thead><tbody>' +
            ''.join('<tr>' + ''.join('<td>' + esc(v) + '</td>' for v in row) + '</tr>' for row in rows) +
            '</tbody></table>'
        )

    def _draw_scatter_points(self, ax, points, group_col: str, annotate_labels: bool = False):
        by_group = defaultdict(lambda: ([], []))
        for p in points:
            xs_g, ys_g = by_group[p['group']]
            xs_g.append(p['x'])
            ys_g.append(p['y'])
        groups_seen = list(by_group.keys())
        use_fast_markers = len(points) > 500
        raster = len(points) > 2000
        for idx, (gname, (xs_g, ys_g)) in enumerate(by_group.items()):
            color = COLORS[idx % len(COLORS)]
            lbl = gname if group_col and gname != 'Geral' else None
            if use_fast_markers:
                ax.plot(
                    xs_g, ys_g, linestyle='None', marker='o', markersize=3.5,
                    markerfacecolor=color, markeredgecolor='none', alpha=.82,
                    label=lbl, zorder=3, rasterized=raster,
                )
            else:
                sz = 42 if annotate_labels else 28
                ax.scatter(
                    xs_g, ys_g, s=sz, color=color, alpha=.88,
                    edgecolors=WHITE, linewidth=.6, label=lbl, zorder=3,
                )
        if annotate_labels and len(points) <= 30:
            for p in points:
                ax.annotate(p['label'], (p['x'], p['y']), textcoords='offset points', xytext=(4, 4),
                            fontsize=7, color='#425248', alpha=.85)
        return len(groups_seen) > 1 or (bool(group_col) and any(g != 'Geral' for g in groups_seen))

    def _draw_regression_line(self, ax, pair):
        pts = pair['points']
        if pair['slope'] is None or pair['intercept'] is None or len(pts) < 2:
            return
        x_min = min(p['x'] for p in pts)
        x_max = max(p['x'] for p in pts)
        if x_min == x_max:
            return
        ax.plot([x_min, x_max], [pair['intercept'] + pair['slope'] * x_min, pair['intercept'] + pair['slope'] * x_max],
                color=FOREST, linestyle='--', linewidth=1.3, alpha=.85, zorder=2)

    def _render_compare_detail_figure(self, fig, canvas, pairs, focus_var: str, target: str, group_col: str):
        fig.clear()
        ax_left, ax_right = fig.subplots(1, 2, gridspec_kw={'width_ratios': [1.25, 1]})
        focus_pair = next((p for p in pairs if p['variable'] == focus_var), pairs[0])
        has_legend = self._draw_scatter_points(ax_left, focus_pair['points'], group_col, annotate_labels=True)
        self._draw_regression_line(ax_left, focus_pair)
        ax_left.set_title(f"{self._axis_label(target)}  ×  {self._axis_label(focus_pair['variable'])}", fontsize=10, color=FOREST)
        ax_left.set_xlabel(self._axis_label(focus_pair['variable']), fontsize=9)
        ax_left.set_ylabel(self._axis_label(target), fontsize=9)
        self.style_axes(ax_left)
        ax_left.grid(axis='x', color='#eef2e9', linewidth=.6)
        if has_legend:
            ax_left.legend(frameon=False, fontsize=8, loc='best')
        if focus_pair['pearsonR'] is not None:
            stats_txt = (
                f"r = {fmt(focus_pair['pearsonR'], 3)} (p = {pformat(focus_pair['pearsonP'])})\n"
                f"R² = {fmt((focus_pair['rSquared'] or 0) * 100, 1)}%  ·  ρ = {fmt(focus_pair['spearmanRho'], 3)}\n"
                f"{self._format_equation(focus_pair['slope'], focus_pair['intercept'])}"
            )
            ax_left.text(0.03, 0.97, stats_txt, transform=ax_left.transAxes, va='top', ha='left', fontsize=8,
                         color=FOREST, bbox={'boxstyle': 'round,pad=0.35', 'facecolor': '#f5f8f0', 'edgecolor': '#ccd5c5', 'alpha': 0.92})

        valid_pairs = [p for p in pairs if p['pearsonR'] is not None]
        if valid_pairs:
            y_pos = list(range(len(valid_pairs)))
            rs = [p['pearsonR'] for p in valid_pairs]
            bar_colors = ['#426f53' if r >= 0 else '#cb9274' for r in rs]
            ax_right.barh(y_pos, rs, color=bar_colors, height=0.58)
            ax_right.axvline(0, color=FOREST, linewidth=1)
            ax_right.set_yticks(y_pos, [p['variable'] for p in valid_pairs], fontsize=8)
            ax_right.set_xlim(-1.12, 1.12)
            ax_right.set_xlabel('Correlação de Pearson (r)', fontsize=9)
            ax_right.set_title(f'Força e direção com {target}', fontsize=10, color=FOREST)
            for idx, r in enumerate(rs):
                offset = 0.04 if r >= 0 else -0.04
                ax_right.text(r + offset, idx, fmt(r, 2), va='center', ha='left' if r >= 0 else 'right', fontsize=8, color=INK)
        else:
            ax_right.text(0.5, 0.5, 'Sem correlações numéricas calculáveis', ha='center', va='center', transform=ax_right.transAxes, fontsize=9, color=MUTED)
        self.style_axes(ax_right)
        ax_right.grid(axis='x', color='#e5e9df', linewidth=.7)
        ax_right.grid(axis='y', visible=False)
        fig.tight_layout(pad=2)
        canvas.draw_idle()

    def view_compare(self):
        ds = self.dataset
        choices = self.response_variable_choices()
        if self.variable not in choices and choices:
            self.variable = choices[0]

        self.heading(
            f"4. Comparar variáveis · {ds.get('crop', 'Cultura agrícola')}",
            f"Comparar {self.variable or 'variável'} com altura, diâmetro, galhos e demais medidas",
            'Compare diretamente uma variável consolidada (ex.: Brix médio, sem dividir em R1–R4) com todas as outras variáveis numéricas do experimento.'
        )
        self._render_mismatched_roles_banner()

        if len(choices) < 2:
            self.notice(
                'São necessárias pelo menos duas variáveis resposta numéricas para comparar entre si. '
                'Confira o mapeamento de colunas na aba Dados ou clique em Mapear colunas e variáveis.',
                warning=True
            )
            ttk.Button(self.scroll.body, text='Mapear colunas e variáveis', style='Primary.TButton',
                       command=self.column_mapping_dialog).pack(anchor='w')
            self.compare_result = None
            return

        available_preds = [c for c in choices if c != self.variable]
        if self.compare_predictors is None:
            self.compare_predictors = list(available_preds)
        selected_preds = [c for c in available_preds if c in self.compare_predictors]
        if not selected_preds:
            selected_preds = list(available_preds)
            self.compare_predictors = list(available_preds)

        non_reading_cols = self.analysis_role_columns()
        if self.compare_group is None:
            group_col = self.treatment_column() if self.treatment_column() in non_reading_cols else ''
            self.compare_group = group_col
        elif self.compare_group == '':
            group_col = ''
        elif self.compare_group in non_reading_cols:
            group_col = self.compare_group
        else:
            group_col = self.treatment_column() if self.treatment_column() in non_reading_cols else ''
            self.compare_group = group_col

        default_unit = self.config.get('unit') or ds.get('meta', {}).get('idColumn') or ''
        if self.compare_unit is None:
            unit_col = default_unit if default_unit in non_reading_cols else ''
            self.compare_unit = unit_col
        elif self.compare_unit == '':
            unit_col = ''
        elif self.compare_unit in non_reading_cols:
            unit_col = self.compare_unit
        else:
            unit_col = default_unit if default_unit in non_reading_cols else ''
            self.compare_unit = unit_col

        date_col = self.config.get('date') or ds.get('meta', {}).get('defaultDate') or ''
        if date_col not in ds['columns']:
            date_col = ''
        distinct_dates = list(dict.fromkeys(
            storage._id_text(r.get(date_col)) for r in ds['rows'] if date_col and storage._id_text(r.get(date_col))
        )) if date_col else []
        if self.compare_date_filter not in distinct_dates:
            self.compare_date_filter = ''
        active_date = self.compare_date_filter
        rows_for_compare = (
            [r for r in ds['rows'] if storage._id_text(r.get(date_col)) == active_date]
            if (date_col and active_date) else ds['rows']
        )

        ctrl = self.panel(
            'Escolha o foco e as variáveis que deseja comparar',
            'As leituras repetidas (R1–Rn) já estão agrupadas nas suas médias (como Brix médio e Galhos médios). Marque ou desmarque as variáveis abaixo.'
        )
        top_row = ttk.Frame(ctrl, style='Card.TFrame')
        top_row.pack(fill='x', pady=(0, 10))
        for col_idx in range(3):
            top_row.columnconfigure(col_idx, weight=1)

        def on_target_change(val):
            self.variable = val
            self.compare_predictors = [c for c in choices if c != val]
            self.compare_focus = ''
            self.compare_result = None
            self.autosave()
            self.show_view('compare')

        def on_group_change(val):
            self.compare_group = val
            self.compare_result = None
            self.show_view('compare')

        def on_unit_change(val):
            self.compare_unit = val
            self.compare_result = None
            self.show_view('compare')

        f1, _, _ = self.combo(top_row, 'Variável principal em foco (eixo Y)', self.variable, choices, command=on_target_change)
        f1.grid(row=0, column=0, sticky='ew', padx=(0, 10))
        f2, _, _ = self.combo(top_row, 'Agrupar / colorir por (Cultivar, Manejo…)', group_col, [''] + non_reading_cols, command=on_group_change)
        f2.grid(row=0, column=1, sticky='ew', padx=(0, 10))
        f3, _, _ = self.combo(top_row, 'Rótulo da unidade / planta (opcional)', unit_col, [''] + non_reading_cols, command=on_unit_change)
        f3.grid(row=0, column=2, sticky='ew')

        unit_opt_row = ttk.Frame(ctrl, style='Card.TFrame')
        unit_opt_row.pack(fill='x', pady=(0, 8))
        agg_cmp_var = tk.BooleanVar(value=self.compare_aggregate)

        def on_agg_cmp_change():
            self.compare_aggregate = agg_cmp_var.get()
            self.compare_result = None
            self.show_view('compare')

        if unit_col:
            distinct_units_in_scope = {
                storage._id_text(r.get(unit_col)) for r in rows_for_compare if storage._id_text(r.get(unit_col))
            }
            scope_txt = f'Registros no escopo: {len(rows_for_compare)}  ·  Unidades distintas em "{unit_col}": {len(distinct_units_in_scope)}'
            ttk.Label(unit_opt_row, text=scope_txt, style='CardMuted.TLabel').pack(side='left')
            if len(distinct_units_in_scope) < len(rows_for_compare) or self.compare_aggregate:
                ttk.Checkbutton(
                    unit_opt_row,
                    text='Agrupar subamostras pela média da unidade experimental (mesma ocasião)',
                    variable=agg_cmp_var,
                    command=on_agg_cmp_change,
                ).pack(side='left', padx=(14, 0))
        else:
            ttk.Label(
                unit_opt_row,
                text=f'Registros no escopo: {len(rows_for_compare)}  ·  Sem coluna de unidade selecionada (cada linha tratada como observação independente)',
                style='CardMuted.TLabel',
            ).pack(side='left')

        if len(distinct_dates) >= 2:
            date_bar = ttk.Frame(ctrl, style='Card.TFrame')
            date_bar.pack(fill='x', pady=(0, 8))
            date_choices = ['Todas as datas'] + distinct_dates
            cur_date_label = active_date if active_date else 'Todas as datas'

            def on_date_filter_change(val):
                self.compare_date_filter = '' if val == 'Todas as datas' else val
                self.compare_result = None
                self.show_view('compare')

            df_f, _, _ = self.combo(
                date_bar,
                f'Filtrar data de avaliação ({date_col})',
                cur_date_label,
                date_choices,
                width=28,
                command=on_date_filter_change,
            )
            df_f.pack(side='left')

        ttk.Label(ctrl, text=f'Comparar "{self.variable}" com:', style='CardTitle.TLabel').pack(anchor='w', pady=(4, 4))
        checks_frame = ttk.Frame(ctrl, style='Card.TFrame')
        checks_frame.pack(fill='x', pady=(0, 8))
        check_vars = {}
        ncols_chk = 4
        for idx, col in enumerate(available_preds):
            checks_frame.columnconfigure(idx % ncols_chk, weight=1)
            var = tk.BooleanVar(value=col in selected_preds)
            check_vars[col] = var

            def on_toggle(c=col, v=var):
                current = [p for p in available_preds if check_vars[p].get()]
                if not current:
                    v.set(True)
                    self.info('Mantenha pelo menos uma variável selecionada para comparar.')
                    return
                self.compare_predictors = current
                self.show_view('compare')

            ttk.Checkbutton(checks_frame, text=col, variable=var, command=on_toggle).grid(
                row=idx // ncols_chk, column=idx % ncols_chk, sticky='w', padx=(0, 10), pady=2
            )

        btn_bar = ttk.Frame(ctrl, style='Card.TFrame')
        btn_bar.pack(fill='x', pady=(4, 0))
        ttk.Button(btn_bar, text='Selecionar todas', command=lambda: (setattr(self, 'compare_predictors', list(available_preds)), self.show_view('compare'))).pack(side='left', padx=(0, 8))
        ttk.Button(btn_bar, text='Exportar correlações (CSV)…', command=self.export_compare_correlations).pack(side='left', padx=(0, 8))
        ttk.Button(btn_bar, text='Exportar médias por grupo (CSV)…', command=self.export_compare_groups).pack(side='left', padx=(0, 8))
        ttk.Button(btn_bar, text='Exportar (.rtf)…', command=self.export_compare_rtf).pack(side='right', padx=(8, 0))
        ttk.Button(btn_bar, text='Exportar relatório comparativo (HTML)…', style='Primary.TButton', command=self.export_compare_report).pack(side='right')

        vmeta_map = {col: self._variable_meta(col) for col in choices}
        cache_key = (
            self.revision, self.variable, tuple(selected_preds),
            group_col, unit_col, date_col, bool(self.compare_aggregate),
            active_date, self.config.get('alpha', 0.05),
        )
        if self.compare_result is not None and self.active_experiment.get('compare_cache_key') == cache_key:
            res = self.compare_result
        else:
            try:
                res = compare_variables(
                    rows_for_compare, self.variable, selected_preds,
                    group_col=group_col, unit_col=unit_col,
                    alpha=self.config.get('alpha', 0.05), variable_meta=vmeta_map,
                    date_col=date_col, aggregate_units=bool(self.compare_aggregate),
                )
            except ValueError as exc:
                self.compare_result = None
                self.active_experiment['compare_cache_key'] = None
                self.notice(str(exc), warning=True)
                return
            self.compare_result = res
            self.active_experiment['compare_cache_key'] = cache_key

        if res['groupSummaries']:
            grp_panel = self.panel(
                f"Comparação lado a lado por {group_col}",
                f"Média ± desvio padrão de {self.variable} e das demais variáveis em cada grupo:"
            )
            all_comp_cols = [res['target'], *res['predictors']]
            grp_rows = []
            for g in res['groupSummaries']:
                row_vals = [g['group'], g['n']]
                for col in all_comp_cols:
                    st = g['variables'][col]
                    if st['n'] == 0:
                        row_vals.append('—')
                    elif st['sd'] is not None:
                        row_vals.append(f"{fmt(st['mean'])} ± {fmt(st['sd'])}")
                    else:
                        row_vals.append(fmt(st['mean']))
                grp_rows.append(row_vals)
            self.table(
                grp_panel,
                [group_col, 'n'] + [self._axis_label(c) for c in all_comp_cols],
                grp_rows,
                height=min(8, max(3, len(grp_rows))),
                widths=[140, 45] + [125] * len(all_comp_cols),
            )

        pairs = res['pairs']
        if self.compare_focus not in [p['variable'] for p in pairs]:
            strongest = max(pairs, key=lambda p: abs(p['pearsonR']) if p['pearsonR'] is not None else -1.0)
            self.compare_focus = strongest['variable']

        corr_panel = self.panel(
            f"Correlação e regressão linear com {self._axis_label(res['target'])}",
            'Clique em qualquer linha da tabela abaixo para destacar essa variável no gráfico detalhado.'
        )
        corr_rows = self._compare_table_rows(pairs)
        corr_tree = self.table(
            corr_panel,
            ['Variável comparada', 'Unidade', 'Pares válidos (n)', 'Unidades exp.', 'Pearson (r)', 'p (Pearson)', 'R² (%)', 'Spearman (ρ)', 'p (Spearman)', 'Equação linear', 'Tendência'],
            corr_rows,
            height=min(9, max(3, len(corr_rows))),
            widths=[145, 90, 95, 90, 85, 85, 70, 90, 85, 145, 140],
        )

        detail_panel = self.panel(
            f"Gráfico detalhado · {res['target']} × {self.compare_focus}",
            'Esquerda: pontos individuais com legenda por grupo, rótulos das plantas e linha de tendência linear. Direita: força e direção de cada correlação.'
        )
        focus_bar = ttk.Frame(detail_panel, style='Card.TFrame')
        focus_bar.pack(fill='x', pady=(0, 8))
        focus_fig = Figure(figsize=(8.8, 3.8), dpi=100, facecolor=WHITE)
        focus_canvas = self.add_plot(detail_panel, focus_fig)

        def select_focus_var(val):
            self.compare_focus = val
            self._render_compare_detail_figure(focus_fig, focus_canvas, pairs, val, res['target'], group_col)

        f_focus, v_focus, _ = self.combo(focus_bar, 'Variável em destaque', self.compare_focus, [p['variable'] for p in pairs], width=28, command=select_focus_var)
        f_focus.pack(side='left')
        self._render_compare_detail_figure(focus_fig, focus_canvas, pairs, self.compare_focus, res['target'], group_col)

        def on_corr_select(_event=None):
            sel = corr_tree.selection()
            if not sel:
                return
            idx = int(sel[0])
            if 0 <= idx < len(pairs):
                chosen = pairs[idx]['variable']
                v_focus.set(chosen)
                select_focus_var(chosen)

        corr_tree.bind('<<TreeviewSelect>>', on_corr_select)

        grid_pairs = pairs[:12]
        grid_subtitle = (
            'Cada painel mostra a dispersão das unidades experimentais, a cor do grupo e a reta de tendência linear.'
            if len(pairs) <= 12 else
            f'Exibindo os primeiros 12 painéis de {len(pairs)} variáveis selecionadas para fluidez visual; todas constam na tabela e no gráfico detalhado acima.'
        )
        grid_panel = self.panel(
            f"Visão conjunta · {self._axis_label(res['target'])} comparado com todas as variáveis selecionadas",
            grid_subtitle,
        )
        ncols = 2 if len(grid_pairs) <= 4 else 3
        nrows = math.ceil(len(grid_pairs) / ncols)
        grid_fig = Figure(figsize=(9.0, max(3.4, 2.95 * nrows)), dpi=100, facecolor=WHITE)
        axes = np.atleast_1d(grid_fig.subplots(nrows, ncols)).ravel()
        legend_handles = None
        legend_labels = None
        for idx, pair in enumerate(grid_pairs):
            ax = axes[idx]
            has_leg = self._draw_scatter_points(ax, pair['points'], group_col, annotate_labels=False)
            self._draw_regression_line(ax, pair)
            r_txt = f"r = {fmt(pair['pearsonR'], 2)}" if pair['pearsonR'] is not None else 'sem variação'
            p_txt = f"p = {pformat(pair['pearsonP'])}" if pair['pearsonP'] is not None else ''
            ax.set_title(f"{pair['variable']} ({r_txt}{', ' + p_txt if p_txt else ''})", fontsize=9, color=FOREST)
            ax.set_xlabel(self._axis_label(pair['variable']), fontsize=8)
            ax.set_ylabel(self._axis_label(res['target']), fontsize=8)
            self.style_axes(ax)
            ax.grid(axis='x', color='#eef2e9', linewidth=.6)
            if has_leg and legend_handles is None:
                legend_handles, legend_labels = ax.get_legend_handles_labels()
        for idx in range(len(grid_pairs), len(axes)):
            axes[idx].set_visible(False)
        if legend_handles:
            grid_fig.legend(legend_handles, legend_labels, loc='upper center', ncol=min(6, len(legend_labels)), frameon=False, fontsize=9)
            grid_fig.tight_layout(rect=(0, 0, 1, 0.93 if nrows > 1 else 0.88), pad=1.8)
        else:
            grid_fig.tight_layout(pad=1.8)
        self.add_plot(grid_panel, grid_fig)

        if res['warnings']:
            self.notice('Observações metodológicas:\n• ' + '\n• '.join(res['warnings']), warning=True)

    def export_compare_correlations(self):
        if not self.compare_result:
            self.info('Abra a aba "4. Comparar variáveis" com pelo menos duas variáveis numéricas antes de exportar.')
            return
        res = self.compare_result
        rows = [
            {
                'Variável principal': res['target'],
                'Variável comparada': p['variable'],
                'Unidade': self.display_unit(p['variable']),
                'Registros': p.get('nRecords', res['nRows']),
                'Pares válidos (n)': p['n'],
                'Unidades experimentais': p['nUnits'] if p.get('nUnits') is not None else '',
                'Pearson r': p['pearsonR'],
                'p (Pearson)': p['pearsonP'],
                'R2': p['rSquared'],
                'Spearman rho': p['spearmanRho'],
                'p (Spearman)': p['spearmanP'],
                'Inclinacao (a)': p['slope'],
                'Intercepto (b)': p['intercept'],
                'Tendência': p['note'] if p['note'] else f"{p['strength']} ({p['direction']})",
            }
            for p in res['pairs']
        ]
        self.export_rows(rows, f"Correlacoes-{self.dataset['name']}-{res['target']}")

    def export_compare_groups(self):
        if not self.compare_result or not self.compare_result.get('groupSummaries'):
            self.info('Selecione uma coluna de grupo (como Cultivar ou Tratamento) para exportar as médias comparadas por grupo.')
            return
        res = self.compare_result
        all_cols = [res['target'], *res['predictors']]
        rows = []
        for g in res['groupSummaries']:
            row = {res['groupColumn']: g['group'], 'n': g['n']}
            for col in all_cols:
                st = g['variables'][col]
                row[f'{col} (Média)'] = st['mean']
                row[f'{col} (DP)'] = st['sd']
            rows.append(row)
        self.export_rows(rows, f"Comparacao-Grupos-{self.dataset['name']}-{res['target']}")

    def compare_report_html(self) -> str:
        if not self.compare_result:
            raise ValueError('Execute uma comparação entre variáveis antes de exportar o relatório.')
        res = self.compare_result
        ds = self.dataset
        e = lambda value: html.escape(str(value))
        units_desc = (
            f"{res['nUnits']} ({'agregadas pela média' if res.get('aggregatedByUnit') else e(res.get('unitColumn', ''))})"
            if res.get('nUnits') is not None else 'Sem coluna de unidade (1 linha = 1 observação)'
        )
        body = (
            '<h1>AgroStat Desktop · Relatório de Comparação entre Variáveis</h1>'
            f"<h2>{e(ds['name'])}</h2>"
            f"<p><b>Cultura:</b> {e(ds.get('crop', 'Cultura agrícola'))} &nbsp;|&nbsp; "
            f"<b>Variável em foco:</b> {e(self._axis_label(res['target']))} &nbsp;|&nbsp; "
            f"<b>Registros na base:</b> {res['nRows']} &nbsp;|&nbsp; "
            f"<b>Unidades distintas:</b> {units_desc} &nbsp;|&nbsp; "
            f"<b>Gerado em:</b> {datetime.now().strftime('%d/%m/%Y %H:%M')}</p>"
        )
        if res['groupSummaries']:
            all_cols = [res['target'], *res['predictors']]
            grp_rows = []
            for g in res['groupSummaries']:
                r_vals = [g['group'], g['n']]
                for col in all_cols:
                    st = g['variables'][col]
                    r_vals.append('—' if st['n'] == 0 else (f"{fmt(st['mean'])} ± {fmt(st['sd'])}" if st['sd'] is not None else fmt(st['mean'])))
                grp_rows.append(r_vals)
            body += f"<h2>Médias lado a lado por {e(res['groupColumn'])}</h2>" + self._html_table(
                [res['groupColumn'], 'n'] + [self._axis_label(c) for c in all_cols],
                grp_rows,
            )
        body += f"<h2>Correlações e regressão linear com {e(res['target'])}</h2>" + self._html_table(
            ['Variável comparada', 'Unidade', 'Pares válidos (n)', 'Unidades exp.', 'Pearson (r)', 'p (Pearson)', 'R² (%)', 'Spearman (ρ)', 'p (Spearman)', 'Equação linear', 'Tendência'],
            self._compare_table_rows(res['pairs']),
        )
        body += '<h2>Observações metodológicas</h2><ul>' + ''.join('<li>' + e(w) + '</li>' for w in res['warnings']) + '</ul>'
        return (
            '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>Relatório Comparativo AgroStat</title>'
            '<style>body{font-family:"Segoe UI",Arial,sans-serif;max-width:1100px;margin:36px auto;padding:0 24px;color:#243b30;line-height:1.6}'
            'h1,h2{color:#193e32}table{border-collapse:collapse;width:100%;font-size:13px;margin:16px 0}'
            'th,td{border:1px solid #dce3d5;padding:9px;text-align:left}th{background:#eef4e5}'
            '@media print{body{margin:0}table{font-size:10px}}</style></head><body>' +
            body + '</body></html>'
        )

    def export_compare_report(self):
        if not self.compare_result:
            self.info('Abra a aba "4. Comparar variáveis" antes de exportar o relatório.')
            return
        default_name = safe_filename(f"Comparacao-{self.dataset['name']}-{self.compare_result['target']}") + '.html'
        path = filedialog.asksaveasfilename(
            parent=self,
            title='Salvar relatório de comparação entre variáveis (HTML)',
            defaultextension='.html',
            initialfile=default_name,
            filetypes=[('Relatório HTML para navegador ou impressão em PDF', '*.html')]
        )
        if not path:
            return
        try:
            resolved = Path(path).resolve()
            resolved.write_text(self.compare_report_html(), encoding='utf-8')
        except OSError as exc:
            self.error(str(exc))
            return
        self.last_saved_info = f'Relatório comparativo salvo em: {resolved}'
        self.status.set(f'Relatório comparativo salvo em: {resolved}')
        self.info(f'Relatório salvo com sucesso!\n\nLocal: {resolved}')

    def _invalidate_plan_on_edit(self, *_args):
        if self._updating_plan_ui:
            return
        if self.plan_rows:
            self.plan_rows = []
            if self.plan_output_panel is not None and self.plan_output_panel.winfo_exists():
                self.plan_output_panel.destroy()
                self.plan_output_panel = None
            self.status.set('Configuração do sorteio alterada. Gere o plano de campo novamente.')

    def _render_planner_list_editor(
        self,
        parent,
        key: str,
        title: str,
        example_hint: str,
        add_btn_text: str,
        role_tag: str,
        singular_label: str,
    ):
        card = tk.Frame(parent, bg='#f7f9f4', highlightbackground='#dbe3d4', highlightthickness=1, padx=14, pady=12)
        card.pack(fill='x', pady=(10, 8))
        ttk.Label(card, text=title, style='CardTitle.TLabel', font=(self.fontfamily, 10, 'bold')).pack(anchor='w')
        ttk.Label(card, text=example_hint, style='CardMuted.TLabel').pack(anchor='w', pady=(2, 8))

        items_ref = list(self.plan_config.get(key) or [])
        sync_var = tk.StringVar(value='; '.join(items_ref))
        sync_var.trace_add('write', self._invalidate_plan_on_edit)
        self.plan_vars[key] = sync_var

        editing_idx = {'value': None}
        input_var = tk.StringVar()
        feedback_var = tk.StringVar()

        top_row = ttk.Frame(card, style='Card.TFrame')
        top_row.pack(fill='x', pady=(0, 8))
        entry = ttk.Entry(top_row, textvariable=input_var)
        entry._agrostat_role = role_tag
        entry.pack(side='left', fill='x', expand=True, padx=(0, 8))

        list_wrap = ttk.Frame(card, style='Card.TFrame')
        list_wrap.pack(fill='x', pady=(0, 6))
        lb = tk.Listbox(
            list_wrap,
            height=min(7, max(4, len(items_ref) + 1)),
            exportselection=False,
            bg=WHITE, fg=INK, relief='solid', borderwidth=1,
            font=(self.fontfamily, 10),
        )
        for item in items_ref:
            lb.insert('end', item)
        lb.pack(side='left', fill='both', expand=True)
        sb = ttk.Scrollbar(list_wrap, orient='vertical', command=lb.yview)
        lb.configure(yscrollcommand=sb.set)
        sb.pack(side='left', fill='y')

        btn_col = ttk.Frame(list_wrap, style='Card.TFrame')
        btn_col.pack(side='left', fill='y', padx=(10, 0))

        feedback_lbl = ttk.Label(
            card, textvariable=feedback_var, background='#f7f9f4',
            foreground=MUTED, font=(self.fontfamily, 9), wraplength=780, justify='left',
        )

        def refresh_feedback(note: str = '', is_error: bool = False):
            val_errs = validate_treatment_items(items_ref, design=self.plan_config['design'], label=singular_label)
            if note and is_error:
                msg = note
                fg = '#a3301c'
            elif note:
                msg = f'{note}  ' + (val_errs[0] if val_errs else '')
                fg = '#8a5200' if val_errs else FOREST
            elif val_errs:
                msg = val_errs[0]
                fg = '#8a5200'
            else:
                msg = f'{len(items_ref)} nível(eis) cadastrado(s). Nomes completos (números, hífens e zeros à esquerda) são preservados.'
                fg = MUTED
            feedback_lbl.configure(foreground=fg)
            feedback_var.set(msg.strip())

        def sync_state(note: str = '', is_error: bool = False):
            lb.delete(0, 'end')
            for item in items_ref:
                lb.insert('end', item)
            self.plan_config[key] = list(items_ref)
            sync_var.set('; '.join(items_ref))
            refresh_feedback(note, is_error=is_error)

        save_edit_btn = ttk.Button(top_row, text='Salvar edição', style='Primary.TButton')
        cancel_edit_btn = ttk.Button(top_row, text='Cancelar')

        def stop_editing():
            editing_idx['value'] = None
            input_var.set('')
            save_edit_btn.pack_forget()
            cancel_edit_btn.pack_forget()

        def save_edit():
            idx = editing_idx['value']
            if idx is None or not (0 <= idx < len(items_ref)):
                stop_editing()
                return
            txt = input_var.get().strip()
            if not txt:
                refresh_feedback('O nome não pode ficar vazio.', is_error=True)
                return
            if any(i != idx and items_ref[i] == txt for i in range(len(items_ref))):
                refresh_feedback(f'Já existe outro item chamado "{txt}". Evite nomes duplicados.', is_error=True)
                return
            items_ref[idx] = txt
            stop_editing()
            sync_state(f'Item atualizado para "{txt}".')

        def add_item():
            txt = input_var.get().strip()
            if not txt:
                refresh_feedback('Digite um nome antes de adicionar (campo vazio não permitido).', is_error=True)
                return
            if txt in items_ref:
                refresh_feedback(f'Nome duplicado: "{txt}" já está na lista.', is_error=True)
                return
            items_ref.append(txt)
            input_var.set('')
            sync_state(f'Adicionado: "{txt}".')

        def start_edit():
            sel = lb.curselection()
            if not sel:
                refresh_feedback('Selecione um item da lista para editar.', is_error=True)
                return
            idx = int(sel[0])
            editing_idx['value'] = idx
            input_var.set(items_ref[idx])
            save_edit_btn.pack(side='left', padx=(0, 6))
            cancel_edit_btn.pack(side='left')
            entry.focus_set()

        def remove_selected():
            sel = lb.curselection()
            if not sel:
                refresh_feedback('Selecione um item da lista para remover.', is_error=True)
                return
            idx = int(sel[0])
            removed = items_ref.pop(idx)
            if editing_idx['value'] == idx:
                stop_editing()
            sync_state(f'Removido: "{removed}".')

        save_edit_btn.configure(command=save_edit)
        cancel_edit_btn.configure(command=stop_editing)
        add_btn = ttk.Button(top_row, text=add_btn_text, command=add_item)
        add_btn.pack(side='left', padx=(0, 6))
        entry.bind('<Return>', lambda _e: (save_edit() if editing_idx['value'] is not None else add_item()))

        ttk.Button(btn_col, text='Editar selecionado', command=start_edit).pack(fill='x', pady=(0, 6))
        ttk.Button(btn_col, text='Remover selecionado', command=remove_selected).pack(fill='x', pady=(0, 6))

        paste_frame = ttk.Frame(card, style='Card.TFrame')
        paste_visible = {'open': False}
        paste_text = tk.Text(paste_frame, height=4, bg=WHITE, fg=INK, relief='solid', borderwidth=1, font=(self.fontfamily, 10))
        paste_text.pack(fill='x', pady=(4, 6))

        def apply_paste():
            parsed = parse_pasted_treatment_lines(paste_text.get('1.0', 'end'), existing_items=items_ref)
            parts = []
            if parsed['emptyLines']:
                parts.append(f"Linhas vazias ignoradas ({len(parsed['emptyLines'])})")
            if parsed['duplicates']:
                parts.append(f"Nomes duplicados ignorados: {', '.join(dict.fromkeys(parsed['duplicates'][:5]))}")
            if not parsed['valid']:
                refresh_feedback('; '.join(parts) or 'Nenhum nome válido encontrado no texto colado.', is_error=True)
                return
            items_ref[:] = parsed['merged']
            paste_text.delete('1.0', 'end')
            note = f"{len(parsed['valid'])} nome(s) adicionado(s)." + (f" {'; '.join(parts)}." if parts else '')
            sync_state(note, is_error=bool(parts))

        ttk.Button(paste_frame, text='Adicionar linhas coladas', style='Primary.TButton', command=apply_paste).pack(anchor='w')

        def toggle_paste():
            if paste_visible['open']:
                paste_frame.pack_forget()
                paste_visible['open'] = False
            else:
                paste_frame.pack(fill='x', pady=(6, 4))
                paste_visible['open'] = True

        ttk.Button(btn_col, text='Colar vários nomes (1 por linha)', command=toggle_paste).pack(fill='x')
        feedback_lbl.pack(anchor='w', pady=(4, 0))
        refresh_feedback()

    def view_planner(self):
        self._updating_plan_ui = True
        try:
            self.heading('5. Planejamento e sorteio de ensaio', 'Sorteio reproduzível para qualquer cultura.',
                         'Personalize a cultura, o nome do ensaio, cadastre os tratamentos e gere um sorteio reproduzível pela semente.')
            panel = self.panel('Estrutura do experimento para sorteio',
                               'Aceita qualquer cultura (digite ou selecione uma sugestão) e qualquer tipo de tratamento ou fator.')
            keys = list(DESIGNS)
            labels = [DESIGN_OPTIONS[k]['accessible'] for k in keys]
            current_design = self.plan_config['design']
            self.plan_vars = {}
            f, v, b = self.combo(
                panel,
                'Como o experimento será organizado (delineamento)',
                DESIGN_OPTIONS[current_design]['accessible'],
                labels,
                command=lambda val: self.change_plan_design(keys[labels.index(val)]),
                hint=f"{DESIGN_OPTIONS[current_design]['description']} {DESIGN_OPTIONS[current_design]['example']}"
            )
            f.pack(fill='x', pady=(0, 14))
            grid = ttk.Frame(panel, style='Card.TFrame')
            grid.pack(fill='x')
            grid.columnconfigure(0, weight=1)
            grid.columnconfigure(1, weight=1)

            # Crop editable combobox + metadata fields
            crop_frame = ttk.Frame(grid, style='Card.TFrame')
            crop_frame.grid(row=0, column=0, sticky='ew', padx=(0, 16), pady=(0, 12))
            ttk.Label(crop_frame, text='Cultura ou espécie (escolha ou digite livremente)', style='CardTitle.TLabel', font=(self.fontfamily, 10, 'bold')).pack(anchor='w', pady=(0, 2))
            crop_var = tk.StringVar(value=self.plan_config.get('crop', 'Soja'))
            crop_var.trace_add('write', self._invalidate_plan_on_edit)
            ttk.Combobox(crop_frame, textvariable=crop_var, values=storage.CROP_SUGGESTIONS, state='normal').pack(fill='x')
            self.plan_vars['crop'] = crop_var

            fields = [
                ('experimentName', 'Nome do novo ensaio', self.plan_config.get('experimentName', 'Novo ensaio planejado'), 'Ex.: Ensaio de adubação em soja · 2026'),
                ('seed', 'Semente do sorteio (reprodutibilidade)', self.plan_config['seed'], 'Ex.: 2026 ou safra-soja-2026'),
                ('responseLabel', 'Variável resposta planejada (com unidade)', self.plan_config.get('responseLabel', 'Produtividade (kg/ha)'), 'Ex.: Produtividade (kg/ha), Altura (cm), Massa fresca (g)'),
            ]
            if current_design in ('factorial', 'split'):
                fields.extend([
                    ('factorALabel', 'Nome do Fator A', self.plan_config.get('factorALabel', 'Fator A'), 'Ex.: Dose de N, Lâmina de irrigação, Espaçamento'),
                    ('factorBLabel', 'Nome do Fator B', self.plan_config.get('factorBLabel', 'Fator B'), 'Ex.: Cultivar, Inoculação, Cobertura'),
                ])
            else:
                fields.append(('treatmentLabel', 'Rótulo do tratamento', self.plan_config.get('treatmentLabel', 'Tratamento'), 'Ex.: Tratamento, Cultivar, Dose, Produto, Manejo'))
            if current_design != 'dql':
                rep_label = (
                    'Repetições por tratamento (2 a 100)' if current_design == 'dic'
                    else 'Número de blocos completos (2 a 100)' if current_design in ('dbc', 'split')
                    else 'Blocos ou repetições por combinação (2 a 100)'
                )
                fields.append(('blocks', rep_label, str(self.plan_config['blocks']), 'Ex.: 4'))

            for idx, (key, label, value, example) in enumerate(fields, start=1):
                frame = ttk.Frame(grid, style='Card.TFrame')
                frame.grid(row=idx // 2, column=idx % 2, sticky='ew', padx=(0 if idx % 2 == 0 else 0, 16), pady=(0, 12))
                ttk.Label(frame, text=label, style='CardTitle.TLabel', font=(self.fontfamily, 10, 'bold')).pack(anchor='w', pady=(0, 2))
                ttk.Label(frame, text=example, style='CardMuted.TLabel').pack(anchor='w', pady=(0, 4))
                variable = tk.StringVar(value=value)
                variable.trace_add('write', self._invalidate_plan_on_edit)
                ttk.Entry(frame, textvariable=variable).pack(fill='x')
                self.plan_vars[key] = variable

            if current_design in ('factorial', 'split'):
                self._render_planner_list_editor(
                    panel, 'levelsA', 'Níveis do Fator A',
                    'Ex.: Dose 0, Dose 80, Dose 160', 'Adicionar nível A', 'factorA-input', 'Fator A',
                )
                self._render_planner_list_editor(
                    panel, 'levelsB', 'Níveis do Fator B',
                    'Ex.: Sem cobertura, Com cobertura', 'Adicionar nível B', 'factorB-input', 'Fator B',
                )
            else:
                self._render_planner_list_editor(
                    panel, 'treatments', 'Lista de tratamentos do ensaio',
                    'Tratamentos são as condições comparadas: cultivares (ex.: BRS-101, BRS-102), doses, produtos ou manejos.',
                    'Adicionar tratamento', 'treatment-input', 'tratamento',
                )

            self.plan_blocked = tk.BooleanVar(value=self.plan_config['factorialBlocks'])
            self.plan_blocked.trace_add('write', self._invalidate_plan_on_edit)
            if current_design == 'factorial':
                ttk.Checkbutton(panel, text='Casualizar dentro de blocos completos (DBC)', variable=self.plan_blocked).pack(anchor='w', pady=8)
            ttk.Button(panel, text='Gerar plano de campo sorteado', style='Primary.TButton', command=self.make_plan).pack(anchor='w', pady=(8, 0))
            self.notice('Posicione os blocos perpendicularmente ao gradiente do terreno. Em parcelas subdivididas, o Fator da parcela é sorteado nas áreas maiores e o Fator da subparcela dentro de cada parcela.')
            if self.plan_rows:
                output = self.panel(
                    f"Plano sorteado · {len(self.plan_rows)} unidades ({self.plan_config.get('crop', '')})",
                    f"Delineamento: {DESIGNS[self.plan_config['design']][0]}  ·  Semente: {self.plan_config['seed']}"
                )
                self.plan_output_panel = output
                columns = list(self.plan_rows[0])
                self.table(output, columns, [[r.get(c, '') for c in columns] for r in self.plan_rows[:500]], height=min(14, max(4, len(self.plan_rows))))
                if len(self.plan_rows) > 500:
                    ttk.Label(output, text='Prévia das primeiras 500 unidades; o CSV exportado contém todas.', style='CardMuted.TLabel').pack(anchor='w', pady=7)
                buttons = ttk.Frame(output, style='Card.TFrame')
                buttons.pack(fill='x', pady=(12, 0))
                ttk.Button(buttons, text='Salvar ficha de campo (CSV)…', command=lambda: self.export_rows(self.plan_rows, 'Plano-' + self.plan_config['design'])).pack(side='left', padx=(0, 10))
                ttk.Button(buttons, text='Criar novo experimento com este plano', command=self.use_plan, style='Primary.TButton').pack(side='left')
        finally:
            self._updating_plan_ui = False

    def read_plan(self):
        for key, var in self.plan_vars.items():
            text = var.get().strip()
            if key in ('treatments', 'levelsA', 'levelsB'):
                raw_parts = [x.strip() for x in var.get().split(';')]
                if not raw_parts or all(not p for p in raw_parts):
                    items = []
                elif any(not p for p in raw_parts):
                    raise ValueError('Há nome(s) vazio(s) na lista de tratamentos/níveis. Remova ou preencha antes de gerar.')
                else:
                    items = raw_parts
                if len(items) < 2 and ',' in text:
                    raise ValueError('Separe os tratamentos ou níveis usando ponto e vírgula (;), por exemplo: Tratamento 1; Tratamento 2.')
                self.plan_config[key] = items
            elif key == 'blocks':
                try:
                    n = int(text)
                except ValueError:
                    raise ValueError('Blocos / repetições: informe um número inteiro entre 2 e 100.')
                self.plan_config['blocks'] = n
                self.plan_config['repetitions'] = n
            else:
                self.plan_config[key] = text
        self.plan_config['factorialBlocks'] = self.plan_blocked.get()

    def change_plan_design(self, design):
        try:
            self.read_plan()
        except ValueError:
            pass
        self.plan_config['design'] = design
        self.plan_rows = []
        self.show_view('planner')

    def make_plan(self):
        previous = deepcopy(self.plan_config)
        try:
            self.read_plan()
            generated = storage.generate_plan(self.plan_config)
        except ValueError as exc:
            self.plan_config = previous
            self.plan_rows = []
            self.show_view('planner')
            self.error(str(exc))
            return
        self.plan_rows = generated
        self.show_view('planner')
        self.status.set(f"Plano sorteado com sucesso ({len(generated)} parcelas, semente '{self.plan_config['seed']}').")

    def use_plan(self):
        if not self.plan_rows:
            self.info('Gere um plano de campo antes de criar o experimento.')
            return
        design = self.plan_config['design']
        cols = list(self.plan_rows[0])
        resp_col = self.plan_config.get('responseLabel', '').strip() or 'Resposta'
        treat_col = 'Tratamento' if 'Tratamento' in cols else (self.plan_config.get('treatmentLabel', '').strip() or 'Tratamento')
        fa_col = self.plan_config.get('factorALabel', '').strip() or 'Fator A'
        fb_col = self.plan_config.get('factorBLabel', '').strip() or 'Fator B'
        meta = {
            'design': design,
            'idColumn': 'Parcela',
            'defaultResponse': resp_col,
            'defaultTreatment': treat_col if treat_col in cols else '',
            'defaultBlock': 'Bloco' if 'Bloco' in cols else '',
            'defaultFactorA': fa_col if fa_col in cols else '',
            'defaultFactorB': fb_col if fb_col in cols else '',
            'defaultRow': 'Linha' if 'Linha' in cols else '',
            'defaultColumn': 'Coluna' if 'Coluna' in cols else '',
            'factorialBlocks': bool(self.plan_config.get('factorialBlocks', True)),
            'notes': [f'Plano sorteado (semente {self.plan_config["seed"]}). Preencha "{resp_col}" com as medições antes de analisar.'],
        }
        dataset = {
            'id': 'plan-' + datetime.now().strftime('%Y%m%d%H%M%S'),
            'name': self.plan_config.get('experimentName', '').strip() or f'Novo ensaio · {DESIGNS[design][0]}',
            'crop': self.plan_config.get('crop', '').strip() or 'Cultura agrícola',
            'experimentalUnit': self.plan_config.get('experimentalUnit', 'Parcela de campo'),
            'columns': cols,
            'rows': deepcopy(self.plan_rows),
            'meta': meta,
        }
        try:
            storage._validate_dataset(dataset)
            exp = self.add_experiment(dataset, confirmed=False, show_target_view='data')
        except ValueError as exc:
            self.error(str(exc))
            return
        exp['config']['factorialBlocks'] = self.plan_config['factorialBlocks']
        self.autosave()

    def view_guide(self):
        self.heading('6. Guia de estatística experimental', 'Método antes do número.',
                     'Conceitos gerais aplicáveis a qualquer cultura agrícola, unidade experimental, medidas repetidas e limites dos modelos.')
        panel = self.panel('Guia metodológico de bolso', 'Role o texto abaixo para consultar orientações sobre culturas, tratamentos, subamostras, delineamentos e limitações.')
        text = tk.Text(panel, wrap='word', height=27, bg=WHITE, fg=INK, relief='flat', font=(self.fontfamily, 11), padx=10, pady=10)
        scrollbar = ttk.Scrollbar(panel, command=text.yview)
        text.configure(yscrollcommand=scrollbar.set)
        text.pack(side='left', fill='both', expand=True)
        scrollbar.pack(side='right', fill='y')
        text.insert('1.0', GUIDE_TEXT)
        text.configure(state='disabled')
        self.notice(
            f'Armazenamento local:\n'
            f'• Projeto com {len(self.experiments)} experimento(s) em memória.\n'
            f'• Cópia automática de recuperação: {self.autosave_path}\n'
            f'• Arquivo salvo manualmente: {self.project_path or "Ainda não salvo em pasta própria"}'
        )

    def new_experiment_dialog(self):
        """Cria um experimento em branco para qualquer cultura ou leva à importação/aos exemplos."""
        if self.busy:
            self.info('Aguarde o término da análise.')
            return
        dialog = tk.Toplevel(self)
        dialog.title('Novo experimento')
        sw = max(800, self.winfo_screenwidth())
        sh = max(600, self.winfo_screenheight())
        dw = min(680, max(520, sw - 120))
        dh = min(640, max(460, sh - 120))
        dialog.geometry(f'{dw}x{dh}')
        dialog.transient(self)
        dialog.grab_set()

        btn_bar = ttk.Frame(dialog, style='Card.TFrame', padding=(18, 12))
        btn_bar.pack(side='bottom', fill='x')

        area = ScrollArea(dialog, padding=(20, 16, 20, 16))
        area.pack(side='top', fill='both', expand=True)

        ttk.Label(area.body, text='CADASTRAR NOVO EXPERIMENTO', style='Eyebrow.TLabel').pack(anchor='w')
        ttk.Label(area.body, text='Informe a cultura e os dados iniciais do experimento, ou importe uma planilha existente.', style='CardMuted.TLabel', wraplength=dw - 60).pack(anchor='w', pady=(2, 10))

        top_actions = ttk.Frame(area.body, style='Card.TFrame', padding=12)
        top_actions.pack(fill='x', pady=(0, 12))
        ttk.Label(top_actions, text='Prefere importar seus dados já prontos?', style='CardTitle.TLabel').pack(anchor='w', pady=(0, 6))
        ttk.Button(top_actions, text='Importar planilha CSV, TSV ou Excel…',
                   command=lambda: (dialog.destroy(), self.open_file(add_as_new=True))).pack(side='left')

        form = ttk.Frame(area.body, style='Card.TFrame', padding=14)
        form.pack(fill='x')
        name_var = tk.StringVar(value='Novo experimento')
        crop_var = tk.StringVar(value='Soja')
        loc_var = tk.StringVar()
        period_var = tk.StringVar()
        unit_var = tk.StringVar(value='Parcela de campo')
        obj_var = tk.StringVar()
        obs_var = tk.StringVar()
        design_var = tk.StringVar(value='DBC')
        treat_lbl_var = tk.StringVar(value='Tratamento')
        treats_var = tk.StringVar(value='Testemunha; Tratamento 1; Tratamento 2')
        resp_var = tk.StringVar(value='Produtividade (kg/ha)')

        def add_field(lbl, widget):
            ttk.Label(form, text=lbl, style='CardMuted.TLabel').pack(anchor='w', pady=(6, 2))
            widget.pack(fill='x')

        add_field('Nome do experimento * (ex.: Ensaio de cultivares de soja · Safra 2026):', ttk.Entry(form, textvariable=name_var))
        add_field('Cultura ou espécie * (selecione uma sugestão ou digite livremente qualquer cultura):',
                  ttk.Combobox(form, textvariable=crop_var, values=storage.CROP_SUGGESTIONS, state='normal'))
        add_field('Local de realização (opcional):', ttk.Entry(form, textvariable=loc_var))
        add_field('Período / safra (opcional):', ttk.Entry(form, textvariable=period_var))
        add_field('Unidade experimental (opcional — selecione ou digite):',
                  ttk.Combobox(form, textvariable=unit_var, values=storage.EXPERIMENTAL_UNIT_SUGGESTIONS, state='normal'))
        add_field('Objetivo do experimento (opcional):', ttk.Entry(form, textvariable=obj_var))
        add_field('Observações gerais (opcional):', ttk.Entry(form, textvariable=obs_var))
        add_field('Delineamento inicial:', ttk.Combobox(form, textvariable=design_var, values=['DIC', 'DBC'], state='readonly'))
        add_field('Rótulo dos tratamentos (ex.: Tratamento, Cultivar, Dose, Manejo, Produto):', ttk.Entry(form, textvariable=treat_lbl_var))
        add_field('Tratamentos iniciais separados por ; :', ttk.Entry(form, textvariable=treats_var))
        add_field('Primeira variável resposta (com unidade entre parênteses, se houver):', ttk.Entry(form, textvariable=resp_var))

        def create():
            name = name_var.get().strip()
            crop = crop_var.get().strip()
            if not name:
                self.error('Informe o nome do experimento.', dialog)
                return
            if not crop:
                self.error('Informe ou selecione a cultura/espécie.', dialog)
                return
            treatments = [t.strip() for t in treats_var.get().split(';') if t.strip()]
            try:
                ds = storage.create_blank_experiment(
                    name=name, crop=crop,
                    treatment_label=treat_lbl_var.get().strip(),
                    treatments=treatments,
                    response_label=resp_var.get().strip(),
                    design=design_var.get().lower(),
                    location=loc_var.get().strip(),
                    period=period_var.get().strip(),
                    objective=obj_var.get().strip(),
                    observations=obs_var.get().strip(),
                    experimental_unit=unit_var.get().strip(),
                )
            except ValueError as exc:
                self.error(str(exc), dialog)
                return
            dialog.destroy()
            self.add_experiment(ds, confirmed=False, show_target_view='data')

        ttk.Button(btn_bar, text='Criar experimento', style='Primary.TButton', command=create).pack(side='right')
        ttk.Button(btn_bar, text='Cancelar', command=dialog.destroy).pack(side='right', padx=8)

    def edit_details(self):
        ds = self.dataset
        dialog = tk.Toplevel(self)
        dialog.title('Ficha do experimento')
        sw = max(800, self.winfo_screenwidth())
        sh = max(600, self.winfo_screenheight())
        dw = min(640, max(500, sw - 120))
        dh = min(560, max(420, sh - 120))
        dialog.geometry(f'{dw}x{dh}')
        dialog.transient(self)
        dialog.grab_set()

        btn_bar = ttk.Frame(dialog, style='Card.TFrame', padding=(18, 12))
        btn_bar.pack(side='bottom', fill='x')

        area = ScrollArea(dialog, padding=(20, 16, 20, 16))
        area.pack(side='top', fill='both', expand=True)

        name_var = tk.StringVar(value=ds.get('name', ''))
        crop_var = tk.StringVar(value=ds.get('crop', ''))
        loc_var = tk.StringVar(value=ds.get('location', ''))
        period_var = tk.StringVar(value=ds.get('period', ''))
        unit_var = tk.StringVar(value=ds.get('experimentalUnit', ''))
        obj_var = tk.StringVar(value=ds.get('objective', ''))
        obs_var = tk.StringVar(value=ds.get('observations', ''))

        for lbl, widget in [
            ('Nome do experimento *:', ttk.Entry(area.body, textvariable=name_var, width=55)),
            ('Cultura ou espécie * (selecione ou digite livremente):', ttk.Combobox(area.body, textvariable=crop_var, values=storage.CROP_SUGGESTIONS, state='normal')),
            ('Local de realização (opcional):', ttk.Entry(area.body, textvariable=loc_var, width=55)),
            ('Período / safra (opcional):', ttk.Entry(area.body, textvariable=period_var, width=55)),
            ('Unidade experimental (opcional — ex.: Parcela de campo, Vaso, Planta):', ttk.Combobox(area.body, textvariable=unit_var, values=storage.EXPERIMENTAL_UNIT_SUGGESTIONS, state='normal')),
            ('Objetivo do experimento (opcional):', ttk.Entry(area.body, textvariable=obj_var, width=55)),
            ('Observações metodológicas (opcional):', ttk.Entry(area.body, textvariable=obs_var, width=55)),
        ]:
            ttk.Label(area.body, text=lbl, style='CardMuted.TLabel').pack(anchor='w', pady=(8, 2))
            widget.pack(fill='x')

        def save():
            name = name_var.get().strip()
            crop = crop_var.get().strip()
            if not name:
                self.error('Informe o nome do experimento.', dialog)
                return
            if not crop:
                self.error('Informe a cultura ou espécie do experimento.', dialog)
                return
            ds['name'] = name
            ds['crop'] = crop
            ds['location'] = loc_var.get().strip()
            ds['period'] = period_var.get().strip()
            ds['experimentalUnit'] = unit_var.get().strip()
            ds['objective'] = obj_var.get().strip()
            ds['observations'] = obs_var.get().strip()
            self.touch()
            dialog.destroy()
            self.show_view(self.view)

        ttk.Button(btn_bar, text='Salvar ficha', command=save, style='Primary.TButton').pack(side='right')
        ttk.Button(btn_bar, text='Cancelar', command=dialog.destroy).pack(side='right', padx=8)

    def column_mapping_dialog(self):
        """Revisa e edita papéis de coluna, nomes de variáveis, unidades, descrições e tipos de escala."""
        ds = self.dataset
        meta = ds.setdefault('meta', {})
        profiles = storage.inspect_columns(
            ds['columns'], ds['rows'],
            existing_roles=meta.get('columnRoles', {}),
            derived_groups=meta.get('derivedGroups', {}),
        )
        dialog = tk.Toplevel(self)
        dialog.title(f'Mapear colunas e variáveis · {ds["name"]}')
        sw = max(800, self.winfo_screenwidth())
        sh = max(600, self.winfo_screenheight())
        dw = min(980, max(680, sw - 90))
        dh = min(680, max(480, sh - 100))
        dialog.geometry(f'{dw}x{dh}')
        dialog.transient(self)
        dialog.grab_set()

        btn_bar = ttk.Frame(dialog, style='Card.TFrame', padding=(18, 12))
        btn_bar.pack(side='bottom', fill='x')

        area = ScrollArea(dialog, padding=(20, 16, 20, 16))
        area.pack(side='top', fill='both', expand=True)

        ttk.Label(area.body, text='MAPEAMENTO DE COLUNAS E DEFINIÇÃO DE VARIÁVEIS', style='Eyebrow.TLabel').pack(anchor='w')
        self.wrapped_label(
            area.body,
            'Ajuste a função de cada coluna (Identificador, Tratamento, Bloco, Fatores, Data ou Variável resposta). '
            'Para variáveis resposta, informe unidade e descrição sem inventar unidades não medidas.',
            style='CardMuted.TLabel', pady=(2, 12)
        )

        role_choices = list(storage.COLUMN_ROLES.values())
        role_keys = list(storage.COLUMN_ROLES.keys())
        scale_choices = list(storage.SCALE_TYPES.values())
        scale_keys = list(storage.SCALE_TYPES.keys())

        controls = {}
        existing_vars = meta.get('variables', {})
        reading_cols = self._summarized_reading_columns()
        primary_profiles = [p for p in profiles if p['name'] not in reading_cols]
        reading_profiles = [p for p in profiles if p['name'] in reading_cols]

        def render_profile_card(prof):
            col = prof['name']
            card = ttk.Frame(area.body, style='Card.TFrame', padding=12)
            card.pack(fill='x', pady=(0, 10))
            top = ttk.Frame(card, style='Card.TFrame')
            top.pack(fill='x')
            samples = ', '.join(prof['sampleValues']) or '—'
            ttk.Label(top, text=f"{col}  [{prof['dataType']}]", style='CardTitle.TLabel').pack(side='left')
            ttk.Label(top, text=f"Exemplos: {samples}", style='CardMuted.TLabel').pack(side='right')
            if prof['issues']:
                ttk.Label(card, text='Atenção: ' + '; '.join(prof['issues']), style='Warning.TLabel').pack(anchor='w', pady=(4, 4))

            row_grid = ttk.Frame(card, style='Card.TFrame')
            row_grid.pack(fill='x', pady=(6, 0))
            row_grid.columnconfigure(0, weight=2)
            row_grid.columnconfigure(1, weight=1)
            row_grid.columnconfigure(2, weight=2)
            row_grid.columnconfigure(3, weight=2)

            cur_role = meta.get('columnRoles', {}).get(col, prof['suggestedRole'])
            role_var = tk.StringVar(value=storage.COLUMN_ROLES.get(cur_role, storage.COLUMN_ROLES['info']))
            vinfo = existing_vars.get(col, {})
            unit_var = tk.StringVar(value=vinfo.get('unit', prof['extractedUnit']))
            cur_scale = vinfo.get('scaleType', prof['suggestedScaleType'])
            scale_var = tk.StringVar(value=storage.SCALE_TYPES.get(cur_scale, storage.SCALE_TYPES['continuous']))
            desc_var = tk.StringVar(value=vinfo.get('description', ''))

            ttk.Label(row_grid, text='Função da coluna', style='CardMuted.TLabel').grid(row=0, column=0, sticky='w')
            ttk.Combobox(row_grid, textvariable=role_var, values=role_choices, state='readonly').grid(row=1, column=0, sticky='ew', padx=(0, 8))

            ttk.Label(row_grid, text='Unidade (se aplicável)', style='CardMuted.TLabel').grid(row=0, column=1, sticky='w')
            ttk.Entry(row_grid, textvariable=unit_var, width=14).grid(row=1, column=1, sticky='ew', padx=(0, 8))

            ttk.Label(row_grid, text='Tipo de escala', style='CardMuted.TLabel').grid(row=0, column=2, sticky='w')
            ttk.Combobox(row_grid, textvariable=scale_var, values=scale_choices, state='readonly').grid(row=1, column=2, sticky='ew', padx=(0, 8))

            ttk.Label(row_grid, text='Descrição (opcional)', style='CardMuted.TLabel').grid(row=0, column=3, sticky='w')
            ttk.Entry(row_grid, textvariable=desc_var).grid(row=1, column=3, sticky='ew')

            controls[col] = (role_var, unit_var, scale_var, desc_var)

        for prof in primary_profiles:
            render_profile_card(prof)
        if reading_profiles:
            ttk.Label(area.body, text='LEITURAS INDIVIDUAIS (R1–Rn) JÁ RESUMIDAS NAS MÉDIAS ACIMA', style='Eyebrow.TLabel').pack(anchor='w', pady=(10, 2))
            self.wrapped_label(
                area.body,
                'As leituras abaixo já compõem médias como Brix médio e Galhos médios. Mantenha-as como "Leitura repetida (R1–Rn)" para evitar confusão nas análises.',
                style='CardMuted.TLabel', pady=(0, 8)
            )
            for prof in reading_profiles:
                render_profile_card(prof)

        def save():
            new_roles = {}
            new_vars = {}
            for col, (rv, uv, sv, dv) in controls.items():
                r_key = role_keys[role_choices.index(rv.get())]
                s_key = scale_keys[scale_choices.index(sv.get())]
                new_roles[col] = r_key
                if r_key == 'response' or uv.get().strip() or dv.get().strip():
                    new_vars[col] = {
                        'label': col,
                        'unit': uv.get().strip(),
                        'description': dv.get().strip(),
                        'scaleType': s_key,
                    }
            try:
                updated_ds = storage.apply_column_mapping(ds, column_roles=new_roles, variable_defs=new_vars)
            except ValueError as exc:
                self.error(str(exc), dialog)
                return
            self.dataset = updated_ds
            self.config = {**self.config, **default_config(updated_ds)}
            if self.variable not in self.response_variable_choices():
                choices = self.response_variable_choices()
                if choices:
                    self.variable = choices[0]
            self.confirmed = False
            self.touch()
            dialog.destroy()
            self.show_view(self.view)
            self.status.set('Mapeamento de colunas e variáveis atualizado.')

        ttk.Button(btn_bar, text='Restaurar detecção automática', command=lambda: (dialog.destroy(), self.restore_auto_column_roles())).pack(side='left')
        ttk.Button(btn_bar, text='Aplicar mapeamento', style='Primary.TButton', command=save).pack(side='right')
        ttk.Button(btn_bar, text='Cancelar', command=dialog.destroy).pack(side='right', padx=8)

    def reading_groups_dialog(self):
        """Configura o significado de R1..Rn, o tratamento de valores ausentes, grupos de leituras personalizados ou a conversão de repetições largas."""
        ds = self.dataset
        meta = ds.setdefault('meta', {})
        reading_groups = deepcopy(meta.get('readingGroups', {}))
        derived_groups = deepcopy(meta.get('derivedGroups', {}))
        for out_col, cols in derived_groups.items():
            reading_groups.setdefault(out_col, {'columns': cols, 'meaning': 'subsamples', 'missingMode': 'complete', 'base': out_col})

        dialog = tk.Toplevel(self)
        dialog.title('Configurar leituras repetidas (R1–Rn) e subamostras')
        sw = max(800, self.winfo_screenwidth())
        sh = max(600, self.winfo_screenheight())
        dw = min(840, max(600, sw - 100))
        dh = min(640, max(440, sh - 120))
        dialog.geometry(f'{dw}x{dh}')
        dialog.transient(self)
        dialog.grab_set()

        btn_bar = ttk.Frame(dialog, style='Card.TFrame', padding=(18, 12))
        btn_bar.pack(side='bottom', fill='x')

        area = ScrollArea(dialog, padding=(20, 16, 20, 16))
        area.pack(side='top', fill='both', expand=True)

        ttk.Label(area.body, text='SIGNIFICADO DAS LEITURAS (R1–Rn) E SUBAMOSTRAS', style='Eyebrow.TLabel').pack(anchor='w')
        self.wrapped_label(
            area.body,
            'A nomenclatura R1–R4 por si só não comprova independência. Defina se as colunas são subamostras/leituras técnicas '
            '(resumidas pela média da linha, preservando originais) ou repetições independentes em colunas (formato largo).',
            style='CardMuted.TLabel', pady=(2, 12)
        )

        meaning_keys = list(storage.READING_MEANINGS.keys())
        meaning_labels = list(storage.READING_MEANINGS.values())
        missing_keys = list(storage.MISSING_READING_MODES.keys())
        missing_labels = list(storage.MISSING_READING_MODES.values())
        group_widgets = {}

        def render_groups_list():
            for child in groups_frame.winfo_children():
                child.destroy()
            group_widgets.clear()
            if not reading_groups:
                self.notice('Nenhum grupo de leituras R1–Rn está configurado atualmente. Você pode criar um grupo abaixo.', parent=groups_frame)
                return
            for out_col, gcfg in reading_groups.items():
                card = ttk.Frame(groups_frame, style='Card.TFrame', padding=12)
                card.pack(fill='x', pady=(0, 10))
                ttk.Label(card, text=f"Variável: {out_col}", style='CardTitle.TLabel').pack(anchor='w')
                ttk.Label(card, text=f"Colunas agrupadas: {', '.join(gcfg['columns'])}", style='CardMuted.TLabel').pack(anchor='w', pady=(2, 6))
                m_var = tk.StringVar(value=storage.READING_MEANINGS.get(gcfg.get('meaning', 'subsamples'), meaning_labels[0]))
                miss_var = tk.StringVar(value=storage.MISSING_READING_MODES.get(gcfg.get('missingMode', 'complete'), missing_labels[0]))
                ttk.Label(card, text='O que essas colunas representam?', style='CardMuted.TLabel').pack(anchor='w')
                ttk.Combobox(card, textvariable=m_var, values=meaning_labels, state='readonly').pack(fill='x', pady=(2, 6))
                ttk.Label(card, text='Como tratar valores ausentes ao calcular a média:', style='CardMuted.TLabel').pack(anchor='w')
                ttk.Combobox(card, textvariable=miss_var, values=missing_labels, state='readonly').pack(fill='x', pady=(2, 6))

                def unstack_this(cols=gcfg['columns'], name=gcfg.get('base', out_col)):
                    keep_cols = [c for c in ds['columns'] if c not in cols and c not in ds.get('meta', {}).get('derivedGroups', {})]
                    suggested_val = name if name and name not in keep_cols else f'{name or "Resposta"} (longo)'
                    idx_s = 2
                    while suggested_val in keep_cols:
                        suggested_val = f'{name or "Resposta"} ({idx_s})'
                        idx_s += 1
                    suggested_rep = 'Repetição' if 'Repetição' not in keep_cols else 'Repetição (leitura)'
                    sub = tk.Toplevel(dialog)
                    sub.title('Desempilhar leituras em novo experimento')
                    sub.transient(dialog)
                    sub.grab_set()
                    sub.resizable(False, False)
                    sbody = ttk.Frame(sub, padding=18)
                    sbody.pack(fill='both', expand=True)
                    ttk.Label(sbody, text=f'Colunas a desempilhar: {", ".join(cols)}', style='CardMuted.TLabel').pack(anchor='w', pady=(0, 8))
                    val_var = tk.StringVar(value=suggested_val)
                    rep_var = tk.StringVar(value=suggested_rep)
                    ttk.Label(sbody, text='Nome da nova coluna de resposta (exclusivo):', style='CardMuted.TLabel').pack(anchor='w')
                    ttk.Entry(sbody, textvariable=val_var, width=42).pack(fill='x', pady=(2, 8))
                    ttk.Label(sbody, text='Nome da coluna de repetição (exclusivo):', style='CardMuted.TLabel').pack(anchor='w')
                    ttk.Entry(sbody, textvariable=rep_var, width=42).pack(fill='x', pady=(2, 12))

                    def do_unstack():
                        try:
                            new_ds = storage.unstack_independent_readings(ds, cols, val_var.get().strip(), rep_column=rep_var.get().strip())
                        except ValueError as exc:
                            self.error(str(exc), sub)
                            return
                        sub.destroy()
                        dialog.destroy()
                        self.add_experiment(new_ds, confirmed=False, show_target_view='data')
                        self.info(f'Novo experimento "{new_ds["name"]}" criado em formato longo com {len(new_ds["rows"])} linhas. O experimento original foi preservado.')

                    sbtns = ttk.Frame(sbody)
                    sbtns.pack(fill='x')
                    ttk.Button(sbtns, text='Criar novo experimento', style='Primary.TButton', command=do_unstack).pack(side='right')
                    ttk.Button(sbtns, text='Cancelar', command=sub.destroy).pack(side='right', padx=8)

                ttk.Button(card, text='Desempilhar estas colunas como repetições independentes (novo experimento)…',
                           command=unstack_this).pack(anchor='w', pady=(4, 0))
                group_widgets[out_col] = (m_var, miss_var, gcfg)

        groups_frame = ttk.Frame(area.body, style='Main.TFrame')
        groups_frame.pack(fill='x')
        render_groups_list()

        # Seção para criar um novo grupo personalizado a partir de colunas numéricas existentes
        add_card = ttk.Frame(area.body, style='Card.TFrame', padding=14)
        add_card.pack(fill='x', pady=(8, 0))
        ttk.Label(add_card, text='Criar novo grupo de leituras manualmente', style='CardTitle.TLabel').pack(anchor='w', pady=(0, 4))
        default_group_name = 'Variável média'
        n_idx = 2
        while default_group_name in ds['columns'] or default_group_name in reading_groups:
            default_group_name = f'Variável média ({n_idx})'
            n_idx += 1
        new_name_var = tk.StringVar(value=default_group_name)
        ttk.Label(add_card, text='Nome da variável resumida:', style='CardMuted.TLabel').pack(anchor='w')
        ttk.Entry(add_card, textvariable=new_name_var).pack(fill='x', pady=(2, 6))
        ttk.Label(add_card, text='Selecione 2 ou mais colunas numéricas pertencentes à mesma variável:', style='CardMuted.TLabel').pack(anchor='w')
        col_listbox = tk.Listbox(add_card, selectmode='multiple', height=min(6, len(ds['columns'])), exportselection=False)
        for c in ds['columns']:
            col_listbox.insert('end', c)
        col_listbox.pack(fill='x', pady=(2, 8))

        def add_custom_group():
            selected_cols = [ds['columns'][i] for i in col_listbox.curselection()]
            out_name = new_name_var.get().strip()
            if not out_name or len(selected_cols) < 2:
                self.error('Informe o nome da variável e selecione pelo menos duas colunas.', dialog)
                return
            if out_name in selected_cols:
                self.error(f'A coluna de saída "{out_name}" não pode estar entre as colunas agrupadas (autorreferência).', dialog)
                return
            if set(selected_cols) & set(derived_groups):
                self.error('Selecione apenas colunas de leituras originais (não médias já derivadas).', dialog)
                return
            if out_name in ds.get('meta', {}).get('derivedConversions', {}):
                self.error(f'A coluna "{out_name}" já é uma conversão de unidade. Escolha outro nome.', dialog)
                return
            if out_name in ds['columns'] and out_name not in derived_groups:
                suggestion = f'{out_name} (média)'
                s_idx = 2
                while suggestion in ds['columns'] or suggestion in reading_groups:
                    suggestion = f'{out_name} (média {s_idx})'
                    s_idx += 1
                if messagebox.askyesno(
                    'Conflito com coluna original',
                    f'Já existe uma coluna original chamada "{out_name}".\n\n'
                    f'Para não sobrescrever os dados originais, deseja criar o grupo com o nome exclusivo "{suggestion}"?',
                    parent=dialog,
                ):
                    out_name = suggestion
                    new_name_var.set(suggestion)
                else:
                    return
            if out_name in reading_groups:
                self.error(f'Já existe um grupo configurado com o nome "{out_name}". Escolha outro nome.', dialog)
                return
            reading_groups[out_name] = {'columns': selected_cols, 'meaning': 'subsamples', 'missingMode': 'complete', 'base': out_name}
            render_groups_list()

        ttk.Button(add_card, text='+ Adicionar grupo selecionado', command=add_custom_group).pack(anchor='w')

        def save():
            updated_configs = {}
            for out_col, (mv, miv, gcfg) in group_widgets.items():
                updated_configs[out_col] = {
                    'columns': gcfg['columns'],
                    'meaning': meaning_keys[meaning_labels.index(mv.get())],
                    'missingMode': missing_keys[missing_labels.index(miv.get())],
                    'base': gcfg.get('base', out_col),
                }
            try:
                updated_ds = storage.apply_column_mapping(ds, reading_configs=updated_configs)
            except ValueError as exc:
                self.error(str(exc), dialog)
                return
            self.dataset = updated_ds
            self.confirmed = False
            self.touch()
            dialog.destroy()
            self.show_view(self.view)
            self.status.set('Configurações de leituras repetidas atualizadas.')

        ttk.Button(btn_bar, text='Aplicar alterações', style='Primary.TButton', command=save).pack(side='right')
        ttk.Button(btn_bar, text='Cancelar', command=dialog.destroy).pack(side='right', padx=8)

    def convert_unit_dialog(self):
        """Conversão de unidade controlada pelo usuário, criando uma nova coluna sem alterar as originais."""
        ds = self.dataset
        choices = self.response_variable_choices() or self.numeric_columns()
        if not choices:
            self.info('Não há colunas numéricas disponíveis para conversão.')
            return
        dialog = tk.Toplevel(self)
        dialog.title('Converter unidade (preservando coluna original)')
        dialog.transient(self)
        dialog.grab_set()
        dialog.resizable(False, False)
        body = ttk.Frame(dialog, padding=22)
        body.pack(fill='both', expand=True)

        ttk.Label(body, text='CONVERSÃO EXPLÍCITA DE UNIDADE', style='Eyebrow.TLabel').pack(anchor='w')
        self.wrapped_label(body, 'A medição original é sempre preservada. Será criada uma nova coluna com os valores convertidos.', style='CardMuted.TLabel', pady=(2, 10))

        src_var = tk.StringVar(value=self.variable if self.variable in choices else choices[0])
        mode_var = tk.StringVar(value='kg/parcela → kg/ha (informar área útil em m²)')
        param_var = tk.StringVar(value='10')
        new_col_var = tk.StringVar(value='Produtividade (kg/ha)')
        unit_var = tk.StringVar(value='kg/ha')

        modes = [
            'kg/parcela → kg/ha (informar área útil em m²)',
            'g/parcela → kg/ha (informar área útil em m²)',
            'kg/ha → t/ha (÷ 1000)',
            'kg/ha → sacas/ha (informar kg por saca, ex.: 60)',
            'g → kg (÷ 1000)',
            'cm → m (÷ 100)',
            'Multiplicador personalizado (informar fator)',
        ]
        ttk.Label(body, text='Coluna de origem (original preservada):', style='CardMuted.TLabel').pack(anchor='w')
        ttk.Combobox(body, textvariable=src_var, values=choices, state='readonly', width=45).pack(fill='x', pady=(2, 8))
        ttk.Label(body, text='Tipo de conversão:', style='CardMuted.TLabel').pack(anchor='w')
        mode_box = ttk.Combobox(body, textvariable=mode_var, values=modes, state='readonly', width=45)
        mode_box.pack(fill='x', pady=(2, 8))
        param_lbl = ttk.Label(body, text='Área útil da parcela (m²) / fator necessário:', style='CardMuted.TLabel')
        param_lbl.pack(anchor='w')
        param_entry = ttk.Entry(body, textvariable=param_var)
        param_entry.pack(fill='x', pady=(2, 8))
        ttk.Label(body, text='Nome da nova coluna gerada:', style='CardMuted.TLabel').pack(anchor='w')
        ttk.Entry(body, textvariable=new_col_var).pack(fill='x', pady=(2, 8))
        ttk.Label(body, text='Unidade da nova coluna:', style='CardMuted.TLabel').pack(anchor='w')
        ttk.Entry(body, textvariable=unit_var).pack(fill='x', pady=(2, 12))

        def on_mode_change(_=None):
            m = mode_var.get()
            if m.startswith('kg/parcela'):
                unit_var.set('kg/ha'); param_entry.configure(state='normal')
            elif m.startswith('g/parcela'):
                unit_var.set('kg/ha'); param_entry.configure(state='normal')
            elif m.startswith('kg/ha → t/ha'):
                unit_var.set('t/ha'); param_entry.configure(state='disabled')
            elif m.startswith('kg/ha → sacas'):
                unit_var.set('sacas/ha'); param_var.set('60'); param_entry.configure(state='normal')
            elif m.startswith('g → kg'):
                unit_var.set('kg'); param_entry.configure(state='disabled')
            elif m.startswith('cm → m'):
                unit_var.set('m'); param_entry.configure(state='disabled')
            else:
                unit_var.set(''); param_entry.configure(state='normal')

        mode_box.bind('<<ComboboxSelected>>', on_mode_change)

        def convert():
            src = src_var.get()
            m = mode_var.get()
            p = numeric(param_var.get())
            if m.startswith('kg/parcela'):
                if p is None or p <= 0:
                    self.error('Informe a área útil da parcela em m² (> 0).', dialog)
                    return
                factor, formula = 10000.0 / p, f'{src} × (10000 / {p:g} m²)'
            elif m.startswith('g/parcela'):
                if p is None or p <= 0:
                    self.error('Informe a área útil da parcela em m² (> 0).', dialog)
                    return
                factor, formula = 10.0 / p, f'({src} / 1000) × (10000 / {p:g} m²)'
            elif m.startswith('kg/ha → t/ha'):
                factor, formula = 0.001, f'{src} / 1000'
            elif m.startswith('kg/ha → sacas'):
                if p is None or p <= 0:
                    self.error('Informe o peso da saca em kg (> 0, ex.: 60).', dialog)
                    return
                factor, formula = 1.0 / p, f'{src} / {p:g} kg/saca'
            elif m.startswith('g → kg'):
                factor, formula = 0.001, f'{src} / 1000'
            elif m.startswith('cm → m'):
                factor, formula = 0.01, f'{src} / 100'
            else:
                if p is None or p == 0:
                    self.error('Informe um fator numérico diferente de zero.', dialog)
                    return
                factor, formula = p, f'{src} × {p:g}'
            try:
                updated = storage.convert_variable_column(
                    ds, src, new_col_var.get().strip(), factor,
                    unit=unit_var.get().strip(), formula_label=formula
                )
            except ValueError as exc:
                self.error(str(exc), dialog)
                return
            self.dataset = updated
            self.variable = new_col_var.get().strip()
            self.config['response'] = self.variable
            self.confirmed = False
            self.touch()
            dialog.destroy()
            self.show_view(self.view)
            self.status.set(f'Nova coluna "{self.variable}" criada. Os valores originais de "{src}" foram preservados.')

        btns = ttk.Frame(body)
        btns.pack(fill='x')
        ttk.Button(btns, text='Criar coluna convertida', style='Primary.TButton', command=convert).pack(side='right')
        ttk.Button(btns, text='Cancelar', command=dialog.destroy).pack(side='right', padx=8)

    def edit_row(self, index):
        if self.busy:
            self.info('Aguarde o término da análise.')
            return
        dataset = self.dataset
        original = dataset['rows'][index] if index is not None else {}
        dialog = tk.Toplevel(self)
        dialog.title(f'Editar registro #{index + 1}' if index is not None else 'Adicionar novo registro')
        sw = max(800, self.winfo_screenwidth())
        sh = max(600, self.winfo_screenheight())
        dw = min(780, max(540, sw - 100))
        dh = min(650, max(440, sh - 120))
        dialog.geometry(f'{dw}x{dh}')
        dialog.minsize(500, 380)
        dialog.transient(self)
        dialog.grab_set()

        buttons = ttk.Frame(dialog, style='Card.TFrame', padding=(18, 12))
        buttons.pack(side='bottom', fill='x')

        header_frame = ttk.Frame(dialog, style='Card.TFrame', padding=(20, 12))
        header_frame.pack(side='top', fill='x')
        ttk.Label(
            header_frame,
            text=f'Editar valores do registro #{index + 1}' if index is not None else 'Preencher novo registro',
            style='CardTitle.TLabel'
        ).pack(anchor='w')
        ttk.Label(
            header_frame,
            text='Campos marcados com "· calculado" são bloqueados e recalculados automaticamente a partir das leituras originais.',
            style='CardMuted.TLabel', wraplength=dw - 50
        ).pack(anchor='w', pady=(2, 0))

        area = ScrollArea(dialog, padding=(20, 16, 20, 16))
        area.pack(side='top', fill='both', expand=True)

        derived_groups = dataset.get('meta', {}).get('derivedGroups', {})
        derived_convs = dataset.get('meta', {}).get('derivedConversions', {})
        derived = set(dataset.get('meta', {}).get('derivedColumns', [])) | set(derived_groups) | set(derived_convs)
        entries = {}
        grid = ttk.Frame(area.body, style='Main.TFrame')
        grid.pack(fill='x')
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)
        for i, column in enumerate(dataset['columns']):
            frame = ttk.Frame(grid, style='Main.TFrame')
            frame.grid(row=i // 2, column=i % 2, sticky='ew', padx=(0, 14), pady=(0, 12))
            is_calc = column in derived
            label_text = f'{column} · calculado' if is_calc else column
            ttk.Label(frame, text=label_text, style='Subtitle.TLabel').pack(anchor='w', pady=(0, 3))
            entry = ttk.Entry(frame)
            raw_val = original.get(column)
            entry.insert(0, '' if raw_val is None else str(raw_val))
            entry.pack(fill='x')
            if is_calc:
                entry.configure(state='readonly')
            entries[column] = entry

        def update_derived_preview(*_args):
            reading_groups = dataset.get('meta', {}).get('readingGroups', {})
            try:
                order = storage._derived_execution_order(dataset['columns'], dataset.get('meta', {}))
            except ValueError:
                return
            preview_vals = {}
            for kind, out_col in order:
                if out_col not in entries:
                    continue
                if kind == 'group':
                    in_cols = derived_groups.get(out_col, [])
                    vals = [
                        preview_vals[c] if c in preview_vals else storage.numeric_value(entries[c].get())
                        for c in in_cols if c in entries
                    ]
                    mode = reading_groups.get(out_col, {}).get('missingMode', 'complete')
                    if mode == 'available':
                        valid = [float(v) for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))]
                        new_val = math.fsum(valid) / len(valid) if valid else ''
                    else:
                        new_val = (
                            math.fsum(float(v) for v in vals) / len(vals)
                            if len(vals) == len(in_cols) and all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v)) for v in vals)
                            else ''
                        )
                else:
                    conv = derived_convs.get(out_col, {})
                    src = conv.get('source')
                    factor = conv.get('factor')
                    if src in entries and isinstance(factor, (int, float)):
                        v = preview_vals[src] if src in preview_vals else storage.numeric_value(entries[src].get())
                        if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v)):
                            prod = float(v) * float(factor)
                            new_val = prod if math.isfinite(prod) else 'Erro (limite)'
                        else:
                            new_val = ''
                    else:
                        new_val = ''
                preview_vals[out_col] = new_val if isinstance(new_val, (int, float)) and math.isfinite(new_val) else ''
                target_entry = entries[out_col]
                target_entry.configure(state='normal')
                target_entry.delete(0, 'end')
                if isinstance(new_val, str):
                    target_entry.insert(0, new_val)
                else:
                    target_entry.insert(0, str(round(new_val, 6)))
                target_entry.configure(state='readonly')

        for in_cols in derived_groups.values():
            for c in in_cols:
                if c in entries:
                    entries[c].bind('<KeyRelease>', update_derived_preview)
        for conv in derived_convs.values():
            src = conv.get('source')
            if src in entries:
                entries[src].bind('<KeyRelease>', update_derived_preview)

        col_roles = dataset.get('meta', {}).get('columnRoles', {})
        text_mapped_cols = {
            self.config.get(k) for k in ('treatment', 'block', 'factorA', 'factorB', 'row', 'column', 'date', 'unit')
            if self.config.get(k)
        }

        def save():
            row = {}
            for c, entry in entries.items():
                value = entry.get().strip()
                if value == '':
                    row[c] = ''
                elif col_roles.get(c) in storage.TEXT_ROLES or (c in text_mapped_cols and col_roles.get(c) not in storage.NUMERIC_ROLES):
                    row[c] = value
                else:
                    row[c] = storage.numeric_value(value)
            if not any(value != '' for k, value in row.items() if k not in derived):
                self.error('Preencha ao menos um valor nas colunas editáveis.', dialog)
                return
            candidate = deepcopy(dataset)
            if index is None:
                if len(candidate['rows']) + 1 > storage.MAX_ROWS or (len(candidate['rows']) + 1) * len(candidate['columns']) > storage.MAX_CELLS:
                    self.error('Adicionar este registro excede o limite de 10.000 linhas ou 500.000 células.', dialog)
                    return
                candidate['rows'].append(row)
            else:
                candidate['rows'][index] = row
            try:
                storage.recompute_derived(candidate)
                storage._validate_dataset(candidate)
            except ValueError as exc:
                self.error(str(exc), dialog)
                return
            self.dataset = candidate
            self.confirmed = False
            self.touch()
            dialog.destroy()
            self.show_view('data')
            self.status.set('Registro salvo e campos calculados atualizados automaticamente.')

        def delete():
            if len(dataset['rows']) <= 1:
                self.error('Mantenha pelo menos um registro no experimento.', dialog)
                return
            if messagebox.askyesno('Excluir registro', 'Excluir este registro do experimento atual?', parent=dialog):
                dataset['rows'].pop(index)
                self.confirmed = False
                self.touch()
                dialog.destroy()
                self.show_view('data')

        if index is not None:
            ttk.Button(buttons, text='Excluir registro', style='Danger.TButton', command=delete).pack(side='left')
        ttk.Button(buttons, text='Salvar registro', command=save, style='Primary.TButton').pack(side='right')
        ttk.Button(buttons, text='Cancelar', command=dialog.destroy).pack(side='right', padx=8)

    def preview_import_dialog(self, path: Path, sheets: list[str] | None = None, default_add_new: bool = True) -> tuple[dict, bool] | None:
        """Diálogo de pré-visualização, metadados do experimento e mapeamento de papéis das colunas antes da importação."""
        outcome = {'result': None}
        initial_sheet = sheets[0] if sheets else None
        raw_spreadsheet = storage.read_spreadsheet(path, initial_sheet)
        split_cultivar_var = tk.BooleanVar(value=False)
        current_data = storage.prepare_imported_dataset(raw_spreadsheet, split_cultivar_suffix=False)
        current_data.update(
            id='import-' + datetime.now().strftime('%Y%m%d%H%M%S'),
            name=Path(path).stem,
            crop='Soja' if 'soja' in Path(path).stem.lower() else ('Milho' if 'milho' in Path(path).stem.lower() else ('Café' if 'cafe' in Path(path).stem.lower() else 'Cultura agrícola'))
        )
        dialog = tk.Toplevel(self)
        dialog.title(f'Conferência e mapeamento de importação · {Path(path).name}')
        sw = max(800, self.winfo_screenwidth())
        sh = max(600, self.winfo_screenheight())
        dw = min(980, max(660, sw - 90))
        dh = min(720, max(500, sh - 90))
        dialog.geometry(f'{dw}x{dh}')
        dialog.minsize(620, 440)
        dialog.transient(self)
        dialog.grab_set()

        btn_bar = ttk.Frame(dialog, style='Card.TFrame', padding=(18, 12))
        btn_bar.pack(side='bottom', fill='x')

        body = ScrollArea(dialog, padding=(20, 16, 20, 16))
        body.pack(side='top', fill='both', expand=True)

        ttk.Label(body.body, text='PRÉVIA E MAPEAMENTO ANTES DA IMPORTAÇÃO', style='Eyebrow.TLabel').pack(anchor='w')
        ttk.Label(body.body, text=f'Arquivo: {Path(path).name}', style='CardTitle.TLabel').pack(anchor='w', pady=(2, 8))

        meta_card = ttk.Frame(body.body, style='Card.TFrame', padding=14)
        meta_card.pack(fill='x', pady=(0, 12))
        meta_grid = ttk.Frame(meta_card, style='Card.TFrame')
        meta_grid.pack(fill='x')
        meta_grid.columnconfigure(0, weight=1)
        meta_grid.columnconfigure(1, weight=1)

        ttk.Label(meta_grid, text='Nome do experimento *:', style='CardMuted.TLabel').grid(row=0, column=0, sticky='w', padx=(0, 10))
        name_var = tk.StringVar(value=current_data['name'])
        ttk.Entry(meta_grid, textvariable=name_var).grid(row=1, column=0, sticky='ew', padx=(0, 10), pady=(2, 8))

        ttk.Label(meta_grid, text='Cultura ou espécie * (escolha ou digite):', style='CardMuted.TLabel').grid(row=0, column=1, sticky='w')
        crop_var = tk.StringVar(value=current_data['crop'])
        ttk.Combobox(meta_grid, textvariable=crop_var, values=storage.CROP_SUGGESTIONS, state='normal').grid(row=1, column=1, sticky='ew', pady=(2, 8))

        ttk.Label(meta_grid, text='Local / Período (opcional):', style='CardMuted.TLabel').grid(row=2, column=0, sticky='w', padx=(0, 10))
        loc_var = tk.StringVar(value='')
        ttk.Entry(meta_grid, textvariable=loc_var).grid(row=3, column=0, sticky='ew', padx=(0, 10), pady=(2, 8))

        ttk.Label(meta_grid, text='Unidade experimental (opcional):', style='CardMuted.TLabel').grid(row=2, column=1, sticky='w')
        exp_unit_var = tk.StringVar(value='')
        ttk.Combobox(meta_grid, textvariable=exp_unit_var, values=storage.EXPERIMENTAL_UNIT_SUGGESTIONS, state='normal').grid(row=3, column=1, sticky='ew', pady=(2, 8))

        add_new_var = tk.BooleanVar(value=default_add_new)
        ttk.Checkbutton(meta_card, text='Adicionar como novo experimento no projeto (mantém experimentos atuais abertos)', variable=add_new_var).pack(anchor='w', pady=(4, 4))

        split_option_frame = ttk.Frame(meta_card, style='Card.TFrame')
        split_option_frame.pack(fill='x')

        sheet_var = tk.StringVar(value=initial_sheet or '')
        if sheets and len(sheets) > 1:
            ttk.Label(meta_card, text='Este Excel tem várias abas. Escolha qual aba importar:', style='CardTitle.TLabel').pack(anchor='w', pady=(6, 3))
            sheet_box = ttk.Combobox(meta_card, textvariable=sheet_var, values=sheets, state='readonly', width=45)
            sheet_box.pack(anchor='w', pady=(0, 6))
        else:
            sheet_box = None

        mapping_container = ttk.Frame(body.body, style='Card.TFrame', padding=14)
        mapping_container.pack(fill='x', pady=(0, 12))
        preview_container = ttk.Frame(body.body, style='Card.TFrame', padding=14)
        preview_container.pack(fill='both', expand=True)

        role_choices = list(storage.COLUMN_ROLES.values())
        role_keys = list(storage.COLUMN_ROLES.keys())
        col_controls = {}

        def rebuild_current_from_raw():
            nonlocal current_data
            loaded = storage.prepare_imported_dataset(
                deepcopy(raw_spreadsheet),
                split_cultivar_suffix=bool(split_cultivar_var.get()),
            )
            loaded.update(
                id='import-' + datetime.now().strftime('%Y%m%d%H%M%S'),
                name=name_var.get().strip() or Path(path).stem,
                crop=crop_var.get().strip() or 'Cultura agrícola',
            )
            current_data = loaded
            render_preview_and_mapping(current_data)

        def render_split_option():
            for child in split_option_frame.winfo_children():
                child.destroy()
            pattern = storage.detect_cultivar_suffix_pattern(raw_spreadsheet['columns'], raw_spreadsheet['rows'])
            if not pattern:
                split_cultivar_var.set(False)
                return
            sample_preview = '; '.join(
                f'{full} → {pattern["targetIdColumn"]}="{full}", {pattern["column"]}="{pref}"'
                for full, pref in pattern['samples'][:2]
            )
            ttk.Checkbutton(
                split_option_frame,
                text=(
                    f'Separar sufixo "-número" de "{pattern["column"]}" em nova coluna "{pattern["targetIdColumn"]}" '
                    '(use apenas se o sufixo for nº de planta/parcela)'
                ),
                variable=split_cultivar_var,
                command=rebuild_current_from_raw,
            ).pack(anchor='w', pady=(4, 2))
            self.wrapped_label(
                split_option_frame,
                f'Desmarcado por padrão para preservar cultivares comerciais com hífen e número (ex.: BRS-101, IAC-125). '
                f'Prévia se marcado: {sample_preview}.',
                style='CardMuted.TLabel',
                pady=(0, 4),
            )

        def render_preview_and_mapping(ds: dict):
            for child in mapping_container.winfo_children():
                child.destroy()
            for child in preview_container.winfo_children():
                child.destroy()
            col_controls.clear()

            ttk.Label(mapping_container, text='Conferência das colunas detectadas (corrija se necessário):', style='CardTitle.TLabel').pack(anchor='w', pady=(0, 6))
            profiles = storage.inspect_columns(
                ds['columns'], ds['rows'],
                existing_roles=ds.get('meta', {}).get('columnRoles', {}),
                derived_groups=ds.get('meta', {}).get('derivedGroups', {}),
            )
            mgrid = ttk.Frame(mapping_container, style='Card.TFrame')
            mgrid.pack(fill='x')
            mgrid.columnconfigure(0, weight=2)
            mgrid.columnconfigure(1, weight=2)
            mgrid.columnconfigure(2, weight=1)
            ttk.Label(mgrid, text='Coluna (tipo / exemplos)', style='CardMuted.TLabel').grid(row=0, column=0, sticky='w')
            ttk.Label(mgrid, text='Função sugerida', style='CardMuted.TLabel').grid(row=0, column=1, sticky='w', padx=(8, 8))
            ttk.Label(mgrid, text='Unidade', style='CardMuted.TLabel').grid(row=0, column=2, sticky='w')

            vars_meta = ds.get('meta', {}).get('variables', {})
            derived = ds.get('meta', {}).get('derivedGroups', {})
            reading_cols = {c for cols in derived.values() for c in cols}
            ordered_profiles = [p for p in profiles if p['name'] not in reading_cols] + [p for p in profiles if p['name'] in reading_cols]
            for r_idx, prof in enumerate(ordered_profiles, start=1):
                col = prof['name']
                samples = ', '.join(prof['sampleValues'][:2]) or '—'
                suffix = ' (leitura R1–Rn)' if col in reading_cols else ''
                lbl_txt = f"{col} [{prof['dataType']}]{suffix} · {samples}"
                ttk.Label(mgrid, text=lbl_txt, style='CardText.TLabel').grid(row=r_idx, column=0, sticky='w', pady=3)
                cur_role = ds.get('meta', {}).get('columnRoles', {}).get(col, prof['suggestedRole'])
                r_var = tk.StringVar(value=storage.COLUMN_ROLES.get(cur_role, storage.COLUMN_ROLES['info']))
                ttk.Combobox(mgrid, textvariable=r_var, values=role_choices, state='readonly', width=28).grid(row=r_idx, column=1, sticky='ew', padx=(8, 8), pady=3)
                u_var = tk.StringVar(value=vars_meta.get(col, {}).get('unit', prof['extractedUnit']))
                ttk.Entry(mgrid, textvariable=u_var, width=12).grid(row=r_idx, column=2, sticky='ew', pady=3)
                col_controls[col] = (r_var, u_var, prof['suggestedScaleType'])

            info_lines = [f"Registros encontrados: {len(ds['rows'])}  ·  Colunas: {len(ds['columns'])}"]
            if derived:
                info_lines.append(f"Grupos R1–Rn detectados e resumidos automaticamente: {', '.join(derived)}")
            for note in ds.get('meta', {}).get('notes', []):
                info_lines.append(f"• {note}")
            self.wrapped_label(preview_container, '\n'.join(info_lines), style='CardMuted.TLabel', pady=(0, 10))
            non_reading_cols = [c for c in ds['columns'] if c not in reading_cols]
            cols = (non_reading_cols or ds['columns'])[:12]
            preview_rows = ds['rows'][:15]
            self.table(
                preview_container,
                ['#'] + cols,
                [[i + 1] + [fmt(r.get(c), 0 if isinstance(r.get(c), int) and not isinstance(r.get(c), bool) else 2) for c in cols] for i, r in enumerate(preview_rows)],
                height=min(9, max(3, len(preview_rows)))
            )

        render_split_option()
        render_preview_and_mapping(current_data)

        def on_sheet_change(_event=None):
            nonlocal raw_spreadsheet, current_data
            try:
                chosen = sheet_var.get()
                raw_spreadsheet = storage.read_spreadsheet(path, chosen)
                split_cultivar_var.set(False)
                render_split_option()
                loaded = storage.prepare_imported_dataset(deepcopy(raw_spreadsheet), split_cultivar_suffix=False)
                loaded.update(
                    id='import-' + datetime.now().strftime('%Y%m%d%H%M%S'),
                    name=name_var.get().strip() or f"{Path(path).stem} ({chosen})",
                    crop=crop_var.get().strip() or 'Cultura agrícola'
                )
                current_data = loaded
                render_preview_and_mapping(current_data)
            except Exception as exc:
                self.error(str(exc), dialog)

        if sheet_box is not None:
            sheet_box.bind('<<ComboboxSelected>>', on_sheet_change)

        def confirm():
            name = name_var.get().strip() or Path(path).stem
            crop = crop_var.get().strip()
            if not crop:
                self.error('Informe ou selecione a cultura deste experimento.', dialog)
                return
            new_roles = {}
            new_vars = {}
            for col, (rv, uv, s_type) in col_controls.items():
                rk = role_keys[role_choices.index(rv.get())]
                new_roles[col] = rk
                if rk == 'response' or uv.get().strip():
                    new_vars[col] = {'label': col, 'unit': uv.get().strip(), 'description': '', 'scaleType': s_type}
            raw_for_mapping = deepcopy(raw_spreadsheet.get('rawRows')) if raw_spreadsheet.get('rawRows') else None
            if raw_for_mapping and split_cultivar_var.get():
                id_col = current_data.get('meta', {}).get('idColumn')
                treat_col = current_data.get('meta', {}).get('defaultTreatment')
                if id_col and treat_col:
                    for r_raw, r_cur in zip(raw_for_mapping, current_data['rows']):
                        r_raw[id_col] = r_cur.get(id_col, '')
                        r_raw[treat_col] = r_cur.get(treat_col, '')
            try:
                final_ds = storage.apply_column_mapping(
                    current_data, column_roles=new_roles, variable_defs=new_vars, raw_rows=raw_for_mapping
                )
            except ValueError as exc:
                self.error(str(exc), dialog)
                return
            final_ds['name'] = name
            final_ds['crop'] = crop
            final_ds['location'] = loc_var.get().strip()
            final_ds['experimentalUnit'] = exp_unit_var.get().strip()
            outcome['result'] = (final_ds, bool(add_new_var.get()))
            dialog.destroy()

        ttk.Button(btn_bar, text='Confirmar e importar planilha', style='Primary.TButton', command=confirm).pack(side='right')
        ttk.Button(btn_bar, text='Cancelar', command=dialog.destroy).pack(side='right', padx=8)
        dialog.wait_window()
        return outcome['result']

    def open_file(self, path=None, preview=None, add_as_new=False):
        if self.busy:
            self.info('Aguarde o término da análise antes de trocar os dados.')
            return
        interactive = path is None
        if path is None:
            path = filedialog.askopenfilename(
                parent=self,
                title='Importar planilha (CSV, TSV, Excel) ou abrir projeto JSON',
                filetypes=[
                    ('Planilhas e projetos', '*.xlsx *.csv *.tsv *.txt *.json'),
                    ('Excel (.xlsx)', '*.xlsx'),
                    ('CSV / TSV / Texto', '*.csv *.tsv *.txt'),
                    ('Projeto AgroStat (.json)', '*.json'),
                ]
            )
        if not path:
            return
        use_preview = interactive if preview is None else bool(preview)
        try:
            if str(path).lower().endswith('.json'):
                project = storage.load_project(path)
                if not self.confirm_replace():
                    return
                self.apply_project(project)
                self.project_path = Path(path)
                self.last_saved_info = f'Projeto aberto de: {Path(path).resolve()}'
                self.autosave()
                self.show_view('overview')
                self.status.set(f'Projeto aberto com sucesso: {Path(path).resolve()}')
                return
            sheets = storage.list_excel_sheets(path) if str(path).lower().endswith('.xlsx') else None
            if use_preview:
                outcome = self.preview_import_dialog(Path(path), sheets, default_add_new=(add_as_new or len(self.experiments) >= 1))
                if outcome is None:
                    return
                data, do_add_new = outcome
            else:
                sheet = None
                if sheets and len(sheets) > 1:
                    sheet = self.choose_sheet(sheets)
                    if sheet is None:
                        return
                data = storage.prepare_imported_dataset(storage.read_spreadsheet(path, sheet))
                data.update(id='import-' + datetime.now().strftime('%Y%m%d%H%M%S'), name=Path(path).stem, crop='Cultura agrícola')
                do_add_new = add_as_new

            if do_add_new:
                self.add_experiment(data, confirmed=False, show_target_view='data')
                self.last_saved_info = f'Planilha importada de: {Path(path).resolve()} (cópia automática em {self.autosave_path})'
            elif self.replace_dataset(data):
                self.last_saved_info = f'Planilha importada de: {Path(path).resolve()} (cópia automática em {self.autosave_path})'
                self.show_view('data')
                self.status.set(f'Planilha importada: {Path(path).name} ({len(data["rows"])} registros, {len(data["columns"])} colunas)')
        except Exception as exc:
            logging.exception('Falha ao abrir arquivo')
            self.error(str(exc))

    def choose_sheet(self, sheets):
        selection = {'sheet': None}
        dialog = tk.Toplevel(self)
        dialog.title('Escolher aba da planilha Excel')
        dialog.transient(self)
        dialog.grab_set()
        dialog.resizable(False, False)
        frame = ttk.Frame(dialog, padding=22)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='Selecione a aba com os dados do experimento:').pack(anchor='w', pady=(0, 10))
        selected = tk.StringVar(value=sheets[0])
        ttk.Combobox(frame, textvariable=selected, values=sheets, state='readonly', width=45).pack(fill='x')
        def choose():
            selection['sheet'] = selected.get()
            dialog.destroy()
        btn_row = ttk.Frame(frame)
        btn_row.pack(fill='x', pady=(15, 0))
        ttk.Button(btn_row, text='Importar esta aba', style='Primary.TButton', command=choose).pack(side='right')
        ttk.Button(btn_row, text='Cancelar', command=dialog.destroy).pack(side='right', padx=8)
        dialog.wait_window()
        return selection['sheet']

    def confirm_replace(self):
        answer = messagebox.askyesnocancel(
            'Abrir outro projeto / experimento',
            'Deseja salvar uma cópia em arquivo JSON do projeto atual antes de continuar?\n\n'
            '• Sim: salvar o projeto atual antes de trocar.\n'
            '• Não: continuar sem salvar outra cópia.\n'
            '• Cancelar: permanecer como está.',
            parent=self
        )
        if answer is None:
            return False
        return self.save_project(True) if answer else True

    def replace_dataset(self, dataset, confirmed=False, ask=True):
        exp = _make_experiment(dataset, confirmed=confirmed)
        storage._validate_dataset(exp['dataset'])
        if ask and not self.confirm_replace():
            return False
        idx = next((i for i, e in enumerate(self.experiments) if e['id'] == self.active_exp_id), 0)
        existing_ids = {e['id'] for i, e in enumerate(self.experiments) if i != idx}
        if exp['id'] in existing_ids:
            exp['id'] = exp['id'] + '-' + datetime.now().strftime('%H%M%S%f')
            exp['dataset']['id'] = exp['id']
        self.experiments[idx] = exp
        self.active_exp_id = exp['id']
        self.project_path = None
        self.data_page = 0
        self.touch()
        self.show_view('overview')
        return True

    def load_demo(self, design):
        dataset = storage.demo_dataset(design)
        if self.replace_dataset(dataset, True):
            self.show_view('analysis')

    def project_snapshot(self):
        return {
            'format': storage.FORMAT,
            'version': storage.VERSION,
            'activeExperimentId': self.active_exp_id,
            'experiments': [
                {
                    'id': exp['id'],
                    'dataset': deepcopy(exp['dataset']),
                    'config': deepcopy(exp['config']),
                    'confirmed': bool(exp['confirmed']),
                    'variable': exp['variable'],
                }
                for exp in self.experiments
            ],
            'dataset': deepcopy(self.dataset),
            'config': deepcopy(self.config),
            'confirmed': bool(self.confirmed),
            'variable': self.variable,
        }

    def apply_project(self, project):
        validated = storage._validate_project(project)
        exps = []
        for entry in validated['experiments']:
            exp = _make_experiment(
                entry['dataset'],
                config=entry.get('config'),
                confirmed=entry.get('confirmed', False),
                variable=entry.get('variable', ''),
            )
            exp['id'] = entry['id']
            exps.append(exp)
        self.experiments = exps
        self.active_exp_id = validated['activeExperimentId']
        self.data_page = 0

    def touch(self):
        self.result = None
        self.aggregation_summary = None
        self.compare_result = None
        self.revision += 1
        self.autosave()

    def autosave(self):
        try:
            storage.save_project(self.autosave_path, self.project_snapshot())
            if hasattr(self, 'status'):
                self.status.set(f'Alterações guardadas automaticamente ({len(self.experiments)} experimento(s)) · use "Salvar projeto JSON" para salvar uma cópia própria.')
        except (OSError, ValueError, TypeError) as exc:
            logging.warning('Não foi possível salvar automaticamente: %s', exc)
            if hasattr(self, 'status'):
                self.status.set('Não foi possível salvar a cópia automática. Use Arquivo → Salvar projeto como.')

    def save_project(self, save_as=False):
        path = self.project_path
        if save_as or path is None:
            default_name = safe_filename(self.dataset['name']) + '.agrostat.json'
            path = filedialog.asksaveasfilename(
                parent=self,
                title='Salvar projeto AgroStat (todos os experimentos e configurações)',
                defaultextension='.agrostat.json',
                initialfile=default_name,
                filetypes=[('Projeto AgroStat (.agrostat.json)', '*.agrostat.json'), ('Arquivo JSON (.json)', '*.json')]
            )
        if not path:
            return False
        try:
            storage.save_project(path, self.project_snapshot())
        except (OSError, ValueError, TypeError) as exc:
            self.error(str(exc))
            return False
        resolved = Path(path).resolve()
        self.project_path = resolved
        self.last_saved_info = f'Projeto JSON salvo em: {resolved}'
        self.status.set(f'Projeto salvo com sucesso em: {resolved}')
        return True

    def export_rows(self, rows, name, columns=None):
        if not rows:
            self.info('Não há dados disponíveis para exportar.')
            return
        default_name = safe_filename(name) + '.csv'
        path = filedialog.asksaveasfilename(
            parent=self,
            title='Exportar tabela CSV (compatível com Excel)',
            defaultextension='.csv',
            initialfile=default_name,
            filetypes=[('Planilha CSV separada por ponto e vírgula', '*.csv')]
        )
        if not path:
            return
        try:
            resolved = Path(path).resolve()
            resolved.write_text(storage.to_csv(rows, columns), encoding='utf-8', newline='')
        except OSError as exc:
            self.error(str(exc))
            return
        self.last_saved_info = f'CSV exportado em: {resolved}'
        self.status.set(f'Arquivo CSV salvo em: {resolved}')
        self.info(f'Arquivo CSV exportado com sucesso!\n\nO que foi salvo: {name} ({len(rows)} linhas)\nLocal: {resolved}')

    def export_data(self):
        self.export_rows(self.dataset['rows'], self.dataset['name'], self.dataset['columns'])

    def export_summary(self):
        groups = self.groups()
        self.export_rows([
            {
                'Grupo': g['name'],
                'n': g['n'],
                'Média': g['mean'],
                'Erro padrão': g['se'],
                'Desvio padrão': g['sd'],
                'CV descritivo (%)': g['cv'],
                'Mediana': g['median'],
                'Q1': g['q1'],
                'Q3': g['q3'],
                'Mínimo': g['min'],
                'Máximo': g['max'],
            }
            for g in groups
        ], f"Resumo-{self.dataset['name']}-{self.variable}")

    def export_anova(self):
        if not self.result:
            self.info('Execute uma análise antes de exportar a tabela ANOVA.')
            return
        rows = [
            {
                'Fonte de variação': r['source'],
                'GL': r['df'],
                'SQ': r['ss'],
                'QM': r['ms'],
                'Estatística F': r['f'],
                'p-valor': r['p'],
                'Erro usado no teste': r.get('errorName') or '',
            }
            for r in self.result['table']
        ]
        self.export_rows(rows, f"ANOVA-{self.dataset['name']}-{self.config['response']}")

    def export_analysis_groups(self):
        if not self.result:
            self.info('Execute uma análise antes de exportar as médias dos grupos.')
            return
        rows = [
            {
                'Grupo / Combinação': g['name'],
                'n': g['n'],
                'Média': g['mean'],
                'Erro padrão': g['se'],
                'Desvio padrão': g['sd'],
                'CV descritivo (%)': g['cv'],
                'Mediana': g['median'],
                'Q1': g['q1'],
                'Q3': g['q3'],
                'Mínimo': g['min'],
                'Máximo': g['max'],
            }
            for g in self.result['groups']
        ]
        self.export_rows(rows, f"Medias-{self.dataset['name']}-{self.config['response']}")

    def export_comparisons(self):
        if not self.result or not self.result.get('comparisons'):
            self.info('Não há comparações múltiplas disponíveis para exportar nesta análise.')
            return
        rows = [
            {
                'Grupo A': r['a'],
                'Grupo B': r['b'],
                'Diferença (A - B)': r['diff'],
                'Erro padrão': r['se'],
                'Estatística t': r['t'],
                'GL': r['df'],
                'p sem ajuste': r['pRaw'],
                'p ajustado (Holm)': r['p'],
                'Diferença detectada': 'Sim' if r['significant'] else 'Não',
            }
            for r in self.result['comparisons']
        ]
        self.export_rows(rows, f"Comparacoes-Holm-{self.dataset['name']}-{self.config['response']}")

    def export_tukey(self):
        if not self.result or not self.result.get('tukey'):
            self.info('Não há comparações de Tukey disponíveis para exportar nesta análise.')
            return
        rows = [
            {
                'Grupo A': r['a'],
                'Grupo B': r['b'],
                'Diferença (A - B)': r['diff'],
                'Erro padrão': r['se'],
                'Estatística q': r['q'],
                'GL': r['df'],
                'DMS (alpha)': r['dms'],
                'p (Tukey)': r['p'],
                'Diferença detectada': 'Sim' if r['significant'] else 'Não',
            }
            for r in self.result['tukey']['pairs']
        ]
        self.export_rows(rows, f"Tukey-{self.dataset['name']}-{self.config['response']}")

    def export_rtf_report(self):
        if not self.result:
            self.info('Execute uma análise antes de exportar o relatório RTF.')
            return
        default_name = safe_filename(f"Relatorio-AgroStat-{self.dataset['name']}-{self.config['response']}") + '.rtf'
        path = filedialog.asksaveasfilename(
            parent=self,
            title='Salvar relatório estilo AgroEstat (RTF)',
            defaultextension='.rtf',
            initialfile=default_name,
            filetypes=[('Rich Text Format (.rtf)', '*.rtf')]
        )
        if not path:
            return
        try:
            resolved = Path(path).resolve()
            resolved.write_text(to_rtf(build_anova_text_report(self.result, self.dataset, self.config)), encoding='ascii')
        except OSError as exc:
            self.error(str(exc))
            return
        self.last_saved_info = f'Relatório RTF salvo em: {resolved}'
        self.status.set(f'Relatório RTF salvo com sucesso em: {resolved}')
        self.info(f'Relatório RTF salvo com sucesso!\n\nLocal: {resolved}\n\nAbra em Word, WordPad ou LibreOffice Writer.')

    def export_compare_rtf(self):
        if not self.compare_result:
            self.info('Abra a aba "4. Comparar variáveis" antes de exportar o relatório RTF.')
            return
        default_name = safe_filename(f"Comparacao-{self.dataset['name']}-{self.compare_result['target']}") + '.rtf'
        path = filedialog.asksaveasfilename(
            parent=self,
            title='Salvar comparação entre variáveis (RTF)',
            defaultextension='.rtf',
            initialfile=default_name,
            filetypes=[('Rich Text Format (.rtf)', '*.rtf')]
        )
        if not path:
            return
        try:
            resolved = Path(path).resolve()
            resolved.write_text(to_rtf(build_compare_text_report(self.compare_result, self.dataset)), encoding='ascii')
        except OSError as exc:
            self.error(str(exc))
            return
        self.last_saved_info = f'Relatório comparativo RTF salvo em: {resolved}'
        self.status.set(f'Relatório comparativo RTF salvo em: {resolved}')
        self.info(f'Relatório RTF salvo com sucesso!\n\nLocal: {resolved}')

    def report_html(self):
        if not self.result:
            raise ValueError('Execute uma análise antes de exportar o relatório.')
        result = self.result
        config = self.config
        ds = self.dataset
        unit_text = self.display_unit(config['response'])
        vmeta = self._variable_meta(config['response'])
        headline, explanation = self._plain_language_conclusion(result, config)
        e = lambda value: html.escape(str(value))
        table = self._html_table
        cv_label = 'CV residual da subparcela' if config['design'] == 'split' else 'CV residual da ANOVA'
        meta_bits = [f"<b>Cultura:</b> {e(ds.get('crop', 'Cultura agrícola'))}"]
        if ds.get('location'):
            meta_bits.append(f"<b>Local:</b> {e(ds['location'])}")
        if ds.get('period'):
            meta_bits.append(f"<b>Período:</b> {e(ds['period'])}")
        if ds.get('experimentalUnit'):
            meta_bits.append(f"<b>Unidade experimental:</b> {e(ds['experimentalUnit'])}")
        meta_bits.extend([
            f"<b>Variável analisada:</b> {e(config['response'])}",
            f"<b>Unidade informada:</b> {e(unit_text)}",
            f"<b>Delineamento:</b> {e(DESIGNS[config['design']][0])} ({e(DESIGNS[config['design']][1])})",
        ])
        body = (
            '<h1>AgroStat Desktop · Relatório de Análise Estatística</h1>'
            f"<h2>{e(ds['name'])}</h2>"
            f"<p>{' &nbsp;|&nbsp; '.join(meta_bits)}</p>"
        )
        if ds.get('objective'):
            body += f"<p><b>Objetivo:</b> {e(ds['objective'])}</p>"
        if vmeta['description']:
            body += f"<p><b>Descrição da variável:</b> {e(vmeta['description'])}</p>"
        se_txt = fmt(result.get('residualSE'), 4) if result.get('residualSE') is not None else 'ver EPM por grupo'
        body += (
            f"<p><b>Método:</b> {e(result['method'])}<br>"
            f"<b>Número de observações (unidades na análise):</b> {result['n']} &nbsp;|&nbsp; "
            f"<b>Nível de significância (α):</b> {fmt(config['alpha'] * 100, 0)}% ({fmt(config['alpha'])}) &nbsp;|&nbsp; "
            f"<b>Média geral:</b> {fmt(result['grandMean'], 4)} &nbsp;|&nbsp; "
            f"<b>Desvio padrão residual:</b> {fmt(result.get('residualSD'), 4)} &nbsp;|&nbsp; "
            f"<b>Erro padrão da média:</b> {e(se_txt)} &nbsp;|&nbsp; "
            f"<b>{e(cv_label)}:</b> {fmt(result['cv']) + '%' if result['cv'] is not None else '—'} &nbsp;|&nbsp; "
            f"<b>GL do resíduo:</b> {result['dfError']} &nbsp;|&nbsp; "
            f"<b>Gerado em:</b> {datetime.now().strftime('%d/%m/%Y %H:%M')}</p>"
            f"<div class='summary'><b>Síntese em português simples:</b> {e(headline)}<br>{e(explanation)}</div>"
        )
        if result.get('aggregationSummary'):
            agg = result['aggregationSummary']
            body += (
                f"<p><b>Agregação de subamostras:</b> {agg['rawRowCount']} registros originais agrupados em "
                f"{agg['unitCount']} unidades por <i>{e(agg['unitColumn'])}</i> ({e(agg['formula'])} {e(agg['missingRule'])}).</p>"
            )
        body += '<h2>Tabela da ANOVA</h2>' + table(
            ['Fonte de variação', 'GL', 'SQ', 'QM', 'F', 'Sig.', 'p-valor', 'Erro usado'],
            [[r['source'], r['df'], fmt(r['ss'], 4), fmt(r['ms'], 4), fmt(r['f'], 4), r.get('sig') or '—', pformat(r['p']), r.get('errorName') or '—'] for r in result['table']]
        )
        body += '<p><i>Legenda: ** significativo a 1% (p &lt; 0,01); * significativo a 5% (p &lt; 0,05); NS não significativo.</i></p>'
        if result.get('wholePlotError'):
            wp = result['wholePlotError']
            body += f"<p><b>CV da parcela principal:</b> {fmt(wp['cv']) + '%' if wp.get('cv') is not None else '—'} (GL = {wp['df']}; QM = {fmt(wp['ms'], 4)}).</p>"
        body += (
            '<h2>Estatística descritiva e médias observadas por grupo</h2>'
            '<p><i>Nota: o CV descritivo mede a dispersão bruta dentro de cada grupo, enquanto o CV residual da ANOVA mede a precisão experimental após descontar o modelo.</i></p>'
            + table(
                ['Grupo', 'n', 'Média', 'Variância', 'Desvio padrão', 'Erro padrão (EPM)', 'CV descritivo (%)', 'Mediana', 'Mínimo', 'Máximo'],
                [[g['name'], g['n'], fmt(g['mean'], 4), fmt(g['variance'], 4), fmt(g['sd'], 4), fmt(g['se'], 4), fmt(g['cv'], 2), fmt(g['median'], 4), fmt(g['min'], 4), fmt(g['max'], 4)] for g in result['groups']]
            )
        )
        if result.get('marginalA') and result.get('marginalB'):
            body += '<h2>Médias marginais dos Fatores A e B</h2>' + table(
                ['Fator e nível', 'n', 'Média marginal', 'Variância', 'Desvio padrão', 'CV descritivo (%)'],
                [[f"{config.get('factorA')}: {g['name']}", g['n'], fmt(g['mean'], 4), fmt(g['variance'], 4), fmt(g['sd'], 4), fmt(g['cv'], 2)] for g in result['marginalA']] +
                [[f"{config.get('factorB')}: {g['name']}", g['n'], fmt(g['mean'], 4), fmt(g['variance'], 4), fmt(g['sd'], 4), fmt(g['cv'], 2)] for g in result['marginalB']]
            )
        if result.get('tukey'):
            tk_res = result['tukey']
            dms_line = (
                f"DMS (5%) = {fmt(tk_res['dms5'], 4)} &nbsp;|&nbsp; DMS (1%) = {fmt(tk_res['dms1'], 4)}"
                if tk_res.get('equalN') else
                f"DMS aprox. (média harmônica): 5% = {fmt(tk_res['dmsHarmonic5'], 4)} &nbsp;|&nbsp; 1% = {fmt(tk_res['dmsHarmonic1'], 4)}"
            )
            body += (
                '<h2>Comparação de médias — Teste de Tukey</h2>'
                f"<p><i>{e(tk_res['method'])}</i></p>"
                + table(
                    ['Tratamento / Grupo', 'n', 'Média', 'Grupo (Tukey)', 'EPM (modelo)', 'Desvio padrão'],
                    [[g['name'], g['n'], fmt(g['mean'], 4), g['letters'], fmt(g.get('modelSE'), 4), fmt(g.get('sd'), 4)] for g in tk_res['groups']]
                )
                + f"<p><b>{dms_line}</b> &nbsp;—&nbsp; Médias seguidas pela mesma letra não diferem entre si (α = {fmt(tk_res['alpha'] * 100, 0)}%).</p>"
            )
        for factor_key, tk_key in (('factorA', 'tukeyA'), ('factorB', 'tukeyB')):
            tk_fac = result.get(tk_key)
            if tk_fac:
                dms_fac = (
                    f"DMS (5%) = {fmt(tk_fac['dms5'], 4)} &nbsp;|&nbsp; DMS (1%) = {fmt(tk_fac['dms1'], 4)}"
                    if tk_fac.get('equalN') else
                    f"DMS aprox.: 5% = {fmt(tk_fac['dmsHarmonic5'], 4)}"
                )
                body += (
                    f"<h2>Teste de Tukey · {e(config.get(factor_key, factor_key))} (médias marginais)</h2>"
                    + table(
                        ['Nível', 'n', 'Média', 'Grupo (Tukey)', 'EPM (modelo)', 'Desvio padrão'],
                        [[g['name'], g['n'], fmt(g['mean'], 4), g['letters'], fmt(g.get('modelSE'), 4), fmt(g.get('sd'), 4)] for g in tk_fac['groups']]
                    )
                    + f"<p><b>{dms_fac}</b></p>"
                )
        if result.get('comparisons') and self.show_holm_table:
            body += (
                '<h2>Comparações múltiplas t com ajuste de Holm</h2>'
                '<p><i>Testes t bilaterais com erro residual agrupado da ANOVA e ajuste sequencial de Holm para todos os pares. Não é o teste de Tukey.</i></p>'
                + table(
                    ['Grupo A', 'Grupo B', 'Diferença (A − B)', 'Erro padrão', 'Estatística t', 'GL', 'p bruto', 'p ajustado (Holm)', 'Conclusão'],
                    [[
                        r['a'], r['b'], fmt(r['diff'], 4), fmt(r['se'], 4), fmt(r['t'], 4), r['df'],
                        pformat(r['pRaw']), pformat(r['p']),
                        'Diferença detectada' if r['significant'] else 'Não detectada (não prova igualdade)'
                    ] for r in result['comparisons']]
                )
            )
        body += '<h2>Diagnósticos dos resíduos</h2>'
        for key, item in result.get('diagnostics', {}).items():
            if isinstance(item, dict):
                stat_txt = f"estatística = {fmt(item.get('statistic'), 4)} · " if item.get('statistic') is not None else ''
                body += (
                    f"<p><b>{e(item.get('name', key))}</b> ({stat_txt}p = {pformat(item.get('p'))})<br>"
                    f"{e(item.get('interpretation', ''))} {e(item.get('warning', ''))}</p>"
                )
        body += (
            '<h2>Limitações, pressupostos e observações</h2><ul>' +
            ''.join('<li>' + e(w) + '</li>' for w in result['warnings']) +
            '</ul>'
            '<p><b>Princípios de interpretação:</b> Não detectar diferença estatística não comprova igualdade entre tratamentos. '
            'Significância estatística não mede importância agronômica. '
            'Independência e casualização dependem de como o experimento foi instalado e conduzido.</p>'
            '<p><b>Referências conceituais:</b> Costa (2011), <i>Estatística</i>, 3ª ed., UFSM/CTISM; '
            'Dessaune Filho (1987), <i>Noções Básicas de Estatística Experimental</i>, EMCAPA, Documentos 32.</p>'
        )
        return (
            '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>Relatório AgroStat</title>'
            '<style>body{font-family:"Segoe UI",Arial,sans-serif;max-width:1100px;margin:36px auto;padding:0 24px;color:#243b30;line-height:1.6}'
            'h1,h2{color:#193e32}.summary{background:#eef4e5;border-left:4px solid #193e32;padding:12px 16px;margin:16px 0}'
            'table{border-collapse:collapse;width:100%;font-size:13px;margin:16px 0}th,td{border:1px solid #dce3d5;padding:9px;text-align:left}'
            'th{background:#eef4e5}@media print{body{margin:0}table{font-size:10px}}</style></head><body>' +
            body + '</body></html>'
        )

    def export_report(self):
        if not self.result:
            self.info('Execute uma análise antes de gerar o relatório HTML.')
            return
        default_name = safe_filename(f"Relatorio-{self.dataset['name']}-{self.config['response']}") + '.html'
        path = filedialog.asksaveasfilename(
            parent=self,
            title='Salvar relatório completo da análise (HTML)',
            defaultextension='.html',
            initialfile=default_name,
            filetypes=[('Relatório HTML para navegador ou impressão em PDF', '*.html')]
        )
        if not path:
            return
        try:
            resolved = Path(path).resolve()
            resolved.write_text(self.report_html(), encoding='utf-8')
        except OSError as exc:
            self.error(str(exc))
            return
        self.last_saved_info = f'Relatório HTML salvo em: {resolved}'
        self.status.set(f'Relatório HTML salvo com sucesso em: {resolved}')
        self.info(f'Relatório salvo com sucesso!\n\nLocal: {resolved}\n\nAbra esse arquivo HTML em qualquer navegador para ler ou imprimir / salvar como PDF.')

    def info(self, text):
        messagebox.showinfo('AgroStat Desktop', text, parent=self)

    def error(self, text, parent=None):
        messagebox.showerror('Confira os dados ou configurações', text, parent=parent or self)

    def report_callback_exception(self, exc, val, tb):
        """Trata erros inesperados ocorridos em botões, menus e eventos da interface.

        CORREÇÃO: sem este método, o Tkinter apenas imprime o erro no console. No
        executável (.exe), que não tem console, o erro ficava invisível: o botão
        simplesmente não fazia nada. Agora o erro é gravado em agrostat.log e
        mostrado ao usuário.
        """
        logging.error('Erro inesperado na interface', exc_info=(exc, val, tb))
        try:
            messagebox.showerror(
                'Erro inesperado',
                f'Ocorreu um erro inesperado:\n\n{val}\n\n'
                f'Os detalhes técnicos foram gravados em:\n{self.data_directory / "agrostat.log"}',
                parent=self,
            )
        except tk.TclError:
            pass

    def close(self):
        self.autosave()
        self._clear_plots()
        try:
            for callback in self.tk.splitlist(self.tk.call('after', 'info')):
                try:
                    self.after_cancel(callback)
                except tk.TclError:
                    pass
        except tk.TclError:
            pass
        self.destroy()
        gc.collect()

# =============================================================================
# 7. INICIADOR E AUTO-TESTE
# =============================================================================

storage = sys.modules[__name__]
for _sub_name in ('theme', 'guide', 'reports', 'data', 'statistics', 'app'):
    setattr(storage, _sub_name, storage)
    sys.modules[f'agrostat.{_sub_name}'] = storage
sys.modules['agrostat'] = storage


def _run_self_test(directory: Path) -> int:
    app = AgroStatApp(data_directory=directory)
    app.withdraw()
    try:
        for view in ('overview', 'data', 'analysis', 'compare', 'planner', 'guide'):
            app.show_view(view)
            app.update_idletasks()
        ds = coffee_dataset()
        res = analyze(ds['rows'], {'design': 'dic', 'response': 'Peso (kg)', 'treatment': 'Cultivar'})
        assert res['n'] == 11 and res['dfError'] == 8
        comp = compare_variables(ds['rows'], 'Brix médio', ['Altura (m)', 'Diâmetro (cm)', 'Galhos médios'], group_col='Cultivar', unit_col='Planta')
        assert len(comp['pairs']) == 3 and comp['pairs'][0]['n'] == 11
        app.result = res
        html_report = app.report_html()
        assert 'ANOVA' in html_report
        (directory / 'self_test_ok.txt').write_text('OK', encoding='utf-8')
        return 0
    finally:
        app.close()


def main() -> None:
    directory = app_directory()
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError:
        directory = Path(tempfile.gettempdir()) / 'AgroStat'
        directory.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=directory / 'agrostat.log', level=logging.INFO,
                        format='%(asctime)s %(levelname)s %(message)s', encoding='utf-8')
    if sys.platform == 'win32':
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    try:
        if '--self-test' in sys.argv:
            raise SystemExit(_run_self_test(directory))
        app = AgroStatApp(data_directory=directory)
        app.mainloop()
    except SystemExit:
        raise
    except Exception:
        logging.exception('Falha ao iniciar o AgroStat')
        raise


if __name__ == '__main__':
    main()
