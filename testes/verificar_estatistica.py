"""Confere a ANOVA do AgroStat contra o statsmodels (biblioteca estatística de referência).

Para cada conjunto de dados de exemplo do AgroStat (5 delineamentos + 5 culturas + café),
calcula a ANOVA pelos dois caminhos e exige que as somas de quadrados (SQ), as
estatísticas F e os valores-p sejam iguais.

Uso (na pasta do projeto):
    pip install statsmodels pandas
    python testes/verificar_estatistica.py

Sai com código 0 se tudo bater e 1 se houver qualquer divergência.
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
warnings.filterwarnings("ignore")

import pandas as pd  # noqa: E402
import statsmodels.formula.api as smf  # noqa: E402
from scipy import stats  # noqa: E402
from statsmodels.stats.anova import anova_lm  # noqa: E402

import agrostat  # noqa: E402

FORMULAS = {
    "dic": "y ~ C(t)",
    "dbc": "y ~ C(b) + C(t)",
    "dql": "y ~ C(r) + C(c) + C(t)",
    "factorial": "y ~ C(A) * C(B)",
    "factorial_blocos": "y ~ C(b) + C(A) * C(B)",
    "split": "y ~ C(b) + C(A) + C(b):C(A) + C(B) + C(A):C(B)",
}
COLUNAS = {"y": "response", "t": "treatment", "b": "block", "r": "row", "c": "column", "A": "factorA", "B": "factorB"}


def anova_referencia(linhas, cfg):
    """ANOVA sequencial (tipo I) do statsmodels, com nomes de coluna simplificados."""
    df = pd.DataFrame({k: [linha.get(cfg[v]) for linha in linhas] for k, v in COLUNAS.items() if cfg.get(v)})
    df["y"] = pd.to_numeric(df["y"])
    chave = cfg["design"]
    if chave == "factorial" and cfg.get("factorialBlocks"):
        chave = "factorial_blocos"
    return anova_lm(smf.ols(FORMULAS[chave], data=df).fit(), typ=1)


def iguais(a, b, tolerancia=1e-6):
    return abs(a - b) <= tolerancia * max(1.0, abs(b))


def conferir(nome, dataset):
    cfg = agrostat.default_config(dataset)
    res = agrostat.analyze(dataset["rows"], cfg)
    ref = anova_referencia(dataset["rows"], cfg)
    problemas = []

    sq_ref = [float(v) for v in ref["sum_sq"]]
    sq_app = [linha["ss"] for linha in res["table"] if linha["source"] != "Total"]
    if not (all(any(iguais(a, b) for b in sq_ref) for a in sq_app) and all(any(iguais(b, a) for a in sq_app) for b in sq_ref)):
        problemas.append(f"SQ diferentes: app={sq_app} ref={sq_ref}")

    # F e p de referência. Nas parcelas subdivididas, Blocos e Fator A são testados
    # contra o erro (a) = Blocos × A; as demais fontes, contra o resíduo.
    qm_res, gl_res = ref["mean_sq"].iloc[-1], ref["df"].iloc[-1]
    esperado = []
    for fonte in ref.index[:-1]:
        if cfg["design"] == "split" and fonte in ("C(A)", "C(b)"):
            qm_den, gl_den = ref.loc["C(b):C(A)", "mean_sq"], ref.loc["C(b):C(A)", "df"]
        else:
            qm_den, gl_den = qm_res, gl_res
        f = ref.loc[fonte, "mean_sq"] / qm_den
        esperado.append((ref.loc[fonte, "sum_sq"], f, stats.f.sf(f, ref.loc[fonte, "df"], gl_den)))
    for linha in res["table"]:
        if linha["f"] is None:
            continue
        par = next((e for e in esperado if iguais(linha["ss"], e[0], 1e-5)), None)
        if par is None or not iguais(linha["f"], par[1], 1e-4) or abs(linha["p"] - par[2]) > 1e-6:
            problemas.append(f"F/p diferentes em '{linha['source']}': app F={linha['f']} p={linha['p']} ref={par}")

    situacao = "OK " if not problemas else "ERRO"
    fontes = "; ".join(f"{l['source']} F={l['f']:.2f} p={l['p']:.4f}" for l in res["table"] if l["f"] is not None)
    print(f"[{situacao}] {nome:18s} {res['design']:9s} n={res['n']:3d} | {fontes}")
    for p in problemas:
        print("       ", p)
    return not problemas


def main():
    conjuntos = [(f"exemplo-{d}", agrostat.demo_dataset(d)) for d in ("dic", "dbc", "factorial", "dql", "split")]
    conjuntos += [(p, agrostat.crop_demo_dataset(p)) for p, _ in agrostat.DEMO_PRESETS]
    conjuntos.append(("café", agrostat.coffee_dataset()))
    resultados = [conferir(nome, ds) for nome, ds in conjuntos]
    falhas = resultados.count(False)
    print(f"\n{len(resultados) - falhas} de {len(resultados)} conjuntos idênticos ao statsmodels.")
    return 1 if falhas else 0


if __name__ == "__main__":
    raise SystemExit(main())
