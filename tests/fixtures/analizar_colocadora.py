#!/usr/bin/env python3
"""
Analiza el CSV exportado por la app "Stats colocadora".

Uso:
    python analizar_colocadora.py colocadora_todos.csv
    python analizar_colocadora.py partido1.csv partido2.csv --partido "CV Rival"
    python analizar_colocadora.py datos.csv --out informe.png

Salida:
    - Diagnóstico en consola: puntos flojos ordenados por gravedad, con números.
    - Un PNG con 6 gráficos (por defecto: informe_colocadora.png).
    - Un PNG con la pista y flechas de distribución (informe_colocadora_pista.png).

Requisitos: pip install pandas matplotlib
"""
import argparse
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

# ---------------------------------------------------------------- umbrales
# Ajustables. Están pensados para nivel amateur / federado.
UMBRAL = {
    "calidad_media": 2.0,        # calidad media global por debajo = flojo
    "calidad_pase_perfecto": 2.5,  # con pase perfecto debería rozar el 3
    "caida_pase_malo": 1.0,      # caída de calidad de pase perfecto a malo
    "faltas_pct": 0.05,          # % de colocaciones que acaban en falta de manos
    "previsible_mal_pase": 0.70, # % al mismo destino con pase malo / sin pase
    "previsible_global": 0.55,   # % al mismo destino en general
    "saque_error_pct": 0.15,
    "min_n": 8,                  # mínimo de acciones para opinar de algo
}

PASES = ["Pase perfecto", "Pase bueno", "Pase malo", "Sin pase"]
DESTINOS = ["Zona 4", "Central", "Zona 2", "Zaguero", "Segunda"]
NARANJA, AZUL, VERDE, ROJO, GRIS = "#e2672a", "#1d3fa8", "#1d7a46", "#b8261b", "#9aa3af"


def cargar(paths, partido=None):
    df = pd.concat([pd.read_csv(p, dtype=str) for p in paths], ignore_index=True)
    df["set"] = pd.to_numeric(df["set"], errors="coerce").fillna(1).astype(int)
    df["calidad"] = pd.to_numeric(df["calidad"], errors="coerce")
    df["partido_id"] = df["partido"].fillna("?") + " (" + df["fecha"].fillna("") + ")"
    if partido:
        df = df[df["partido"].str.contains(partido, case=False, na=False)]
        if df.empty:
            sys.exit(f"No hay partidos que contengan '{partido}'.")
    return df


def eficacia(s):
    """(puntos - errores - faltas) / intentos"""
    if len(s) == 0:
        return float("nan")
    return ((s == "Punto").sum() - s.isin(["Error", "Falta"]).sum()) / len(s)


def diagnostico(df):
    """Devuelve lista de (gravedad 1-3, texto). 3 = lo más importante."""
    z = df[df["accion"] == "set"]
    n = len(z)
    out = []
    if n < UMBRAL["min_n"]:
        return [(1, f"Solo hay {n} colocaciones: muy pocas para sacar conclusiones fiables.")]

    q = z["calidad"].mean()
    if q < UMBRAL["calidad_media"]:
        out.append((3, f"Calidad media baja: {q:.2f}/3 (objetivo ≥ {UMBRAL['calidad_media']})."))

    # Calidad según pase
    qp = z.groupby("pase")["calidad"].agg(["mean", "size"])
    if "Pase perfecto" in qp.index and qp.loc["Pase perfecto", "size"] >= 5:
        v = qp.loc["Pase perfecto", "mean"]
        if v < UMBRAL["calidad_pase_perfecto"]:
            out.append((3, f"Con pase perfecto coloca a {v:.2f}/3: el fallo es técnico, no del pase. "
                           "Trabajar toque de dedos y posición bajo el balón."))
        malos = z[z["pase"].isin(["Pase malo", "Sin pase"])]
        if len(malos) >= 5:
            caida = v - malos["calidad"].mean()
            if caida > UMBRAL["caida_pase_malo"]:
                out.append((2, f"Sufre mucho con balón malo: pierde {caida:.2f} puntos de calidad "
                               "respecto al pase perfecto. Trabajar desplazamiento y colocación en carrera."))

    # Faltas de manos
    f = (z["resultado"] == "Falta").mean()
    if f > UMBRAL["faltas_pct"]:
        out.append((3, f"Faltas de manos en el {f:.0%} de las colocaciones (dobles/retenidas/red). "
                       "Cada una es un punto regalado."))

    # Previsibilidad
    malos = z[z["pase"].isin(["Pase malo", "Sin pase"])]
    if len(malos) >= 5:
        top = malos["destino"].value_counts(normalize=True)
        if top.iloc[0] > UMBRAL["previsible_mal_pase"]:
            out.append((2, f"Previsible con mal pase: {top.iloc[0]:.0%} de balones a {top.index[0]}. "
                           "El bloqueo rival lo sabe."))
    topg = z["destino"].value_counts(normalize=True)
    if topg.iloc[0] > UMBRAL["previsible_global"]:
        out.append((2, f"Distribución muy cargada: {topg.iloc[0]:.0%} de todos los balones a {topg.index[0]}."))

    # Uso vs eficacia por destino
    ef = z.groupby("destino").agg(n=("resultado", "size"), ef=("resultado", eficacia))
    ef = ef[ef["n"] >= 5]
    if len(ef) >= 2:
        media = eficacia(z["resultado"])
        ef["uso"] = ef["n"] / n
        for d, r in ef.iterrows():
            if r["uso"] >= 0.25 and r["ef"] < media - 0.15:
                out.append((2, f"Abusa de {d}: recibe el {r['uso']:.0%} de los balones pero su eficacia "
                               f"es {r['ef']:+.2f} (media {media:+.2f})."))
        best = ef["ef"].idxmax()
        if ef.loc[best, "uso"] < 0.15 and ef.loc[best, "ef"] > media + 0.15:
            out.append((1, f"{best} rinde mejor ({ef.loc[best, 'ef']:+.2f}) y solo recibe el "
                           f"{ef.loc[best, 'uso']:.0%} de balones: usarla más."))

    # Segunda
    seg = z[z["destino"] == "Segunda"]
    if len(seg) >= 4 and eficacia(seg["resultado"]) < 0:
        out.append((1, f"La segunda le sale negativa ({eficacia(seg['resultado']):+.2f}): "
                       "elegir mejor el momento o variar la dirección."))

    # Fatiga por set
    ps = z.groupby("set")["calidad"].agg(["mean", "size"])
    ps = ps[ps["size"] >= 5]
    if len(ps) >= 3:
        primeros, ultimos = ps["mean"].iloc[:2].mean(), ps["mean"].iloc[-2:].mean()
        if primeros - ultimos > 0.4:
            out.append((2, f"Baja en los últimos sets: {primeros:.2f} → {ultimos:.2f}. "
                           "Posible fatiga o concentración."))

    # Saque
    sq = df[df["accion"] == "saque"]
    if len(sq) >= UMBRAL["min_n"]:
        e = (sq["resultado"] == "err").mean()
        if e > UMBRAL["saque_error_pct"]:
            out.append((2, f"Saque: {e:.0%} de errores (objetivo < {UMBRAL['saque_error_pct']:.0%})."))

    if not out:
        out.append((1, "Nada claramente flojo con estos umbrales. ¡Buen trabajo!"))
    return sorted(out, key=lambda x: -x[0])


def graficos(df, path):
    z = df[df["accion"] == "set"]
    fig, ax = plt.subplots(2, 3, figsize=(16, 9.5))
    fig.suptitle("Informe colocadora", fontsize=20, fontweight="bold", x=0.02, ha="left")
    plt.rcParams.update({"font.size": 11})
    for a in ax.flat:
        a.spines[["top", "right"]].set_visible(False)

    # 1. Distribución
    a = ax[0, 0]
    dist = z["destino"].value_counts(normalize=True).reindex(DESTINOS).fillna(0)
    a.barh(dist.index[::-1], dist.values[::-1], color=AZUL)
    for i, v in enumerate(dist.values[::-1]):
        a.text(v + 0.01, i, f"{v:.0%}", va="center")
    a.set_title("¿A quién coloca?", loc="left", fontweight="bold")
    a.set_xlim(0, max(0.6, dist.max() + 0.1))
    a.xaxis.set_major_formatter(lambda x, _: f"{x:.0%}")

    # 2. Calidad según pase
    a = ax[0, 1]
    qp = z.groupby("pase")["calidad"].agg(["mean", "size"]).reindex(PASES)
    cols = [VERDE if (m or 0) >= 2.5 else NARANJA if (m or 0) >= 2 else ROJO for m in qp["mean"].fillna(0)]
    a.bar(range(len(PASES)), qp["mean"].fillna(0), color=cols)
    for i, (m, n) in enumerate(zip(qp["mean"], qp["size"])):
        if pd.notna(m):
            a.text(i, m + 0.05, f"{m:.2f}\n(n={int(n)})", ha="center", fontsize=9)
    a.set_xticks(range(len(PASES)), ["Perfecto", "Bueno", "Malo", "Sin pase"])
    a.set_ylim(0, 3.4)
    a.axhline(2.5, color=GRIS, ls="--", lw=1)
    a.set_title("Calidad de su colocación según el pase", loc="left", fontweight="bold")

    # 3. Uso vs eficacia por destino
    a = ax[0, 2]
    ef = z.groupby("destino").agg(n=("resultado", "size"), ef=("resultado", eficacia)).reindex(DESTINOS).dropna()
    ef["uso"] = ef["n"] / len(z)
    a.scatter(ef["uso"], ef["ef"], s=ef["n"] * 12 + 40, color=NARANJA, alpha=.8, edgecolor="white")
    for i, (d, r) in enumerate(ef.iterrows()):
        a.annotate(d, (r["uso"], r["ef"]), xytext=(8, 10 if i % 2 else -14), textcoords="offset points")
    a.axhline(eficacia(z["resultado"]), color=GRIS, ls="--", lw=1)
    a.set_xlabel("% de balones")
    a.set_ylabel("Eficacia del ataque")
    a.xaxis.set_major_formatter(lambda x, _: f"{x:.0%}")
    a.set_title("Uso vs eficacia (ideal: arriba a la derecha)", loc="left", fontweight="bold")

    # 4. Calidad por set
    a = ax[1, 0]
    ps = z.groupby("set")["calidad"].mean()
    a.plot(ps.index, ps.values, marker="o", color=AZUL, lw=2.5)
    a.set_xticks(ps.index, [f"Set {s}" for s in ps.index])
    a.set_ylim(0, 3.2)
    a.set_title("Calidad media por set", loc="left", fontweight="bold")

    # 5. Evolución por partido
    a = ax[1, 1]
    orden = df.drop_duplicates("partido_id")["partido_id"].tolist()
    pm = z.groupby("partido_id")["calidad"].mean().reindex(orden).dropna()
    a.plot(range(len(pm)), pm.values, marker="o", color=NARANJA, lw=2.5)
    a.set_xticks(range(len(pm)), [p.split(" (")[0][:12] for p in pm.index], rotation=30, ha="right")
    a.set_ylim(0, 3.2)
    a.set_title("Evolución por partido", loc="left", fontweight="bold")

    # 6. Resultado del ataque tras su colocación + faltas
    a = ax[1, 2]
    res = z["resultado"].value_counts(normalize=True).reindex(["Punto", "Sigue", "Error", "Falta"]).fillna(0)
    a.bar(res.index, res.values, color=[VERDE, GRIS, ROJO, "#7a1410"])
    for i, v in enumerate(res.values):
        a.text(i, v + 0.01, f"{v:.0%}", ha="center")
    a.yaxis.set_major_formatter(lambda x, _: f"{x:.0%}")
    a.set_title("¿Cómo acaba el ataque?", loc="left", fontweight="bold")

    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(path, dpi=130)
    print(f"\nGráficos guardados en: {path}")


# ---------------------------------------------------------------- pista
from matplotlib.patches import FancyArrowPatch, Rectangle, Circle
from matplotlib import cm, colors as mcolors

SETTER = (6.0, 8.2)
DEST_XY = {"Zona 4": (1.2, 8.0), "Central": (3.9, 8.0), "Zona 2": (8.3, 7.7), "Zaguero": (5.6, 3.6)}
LABEL_XY = {"Zona 4": (1.15, 5.6), "Central": (3.65, 5.6), "Zona 2": (7.7, 5.6), "Zaguero": (5.6, 2.9)}
CMAP = matplotlib.colormaps["RdYlGn"]
NORM = mcolors.Normalize(-0.3, 0.4)


def _pista(a, z, titulo):
    a.set_xlim(-0.6, 9.6); a.set_ylim(-0.4, 10.6); a.set_aspect("equal"); a.axis("off")
    a.add_patch(Rectangle((0, 0), 9, 9, color="#24466b", zorder=0))
    a.add_patch(Rectangle((0, 6), 9, 3, color="#2f5a87", zorder=0))  # zona de ataque
    for y in (0, 9):
        a.plot([0, 9], [y, y], color="white", lw=3)
    a.plot([0, 0], [0, 9], color="white", lw=3); a.plot([9, 9], [0, 9], color="white", lw=3)
    a.plot([0, 9], [6, 6], color="white", lw=2)
    a.plot([-0.4, 9.4], [9.15, 9.15], color="#16181c", lw=5)  # red
    a.text(4.5, 9.55, "RED", ha="center", fontsize=9, color="#16181c", fontweight="bold")
    for x, t in [(1.5, "4"), (4.5, "3"), (7.5, "2"), (1.5, "5"), (4.5, "6"), (7.5, "1")]:
        y = 6.6 if t in "432" else 0.5
        a.text(x, y, t, ha="center", color="white", alpha=.25, fontsize=22, fontweight="bold")
    n = len(z)
    a.set_title(f"{titulo}  (n={n})", loc="left", fontweight="bold", fontsize=13)
    if n == 0:
        a.text(4.5, 4.5, "Sin datos", ha="center", color="white", fontsize=14); return
    sx, sy = SETTER
    for d, (x, y) in DEST_XY.items():
        sub = z[z["destino"] == d]
        if sub.empty:
            continue
        share, ef = len(sub) / n, eficacia(sub["resultado"])
        col = CMAP(NORM(ef))
        rad = -0.3 if x < sx else 0.3
        a.add_patch(FancyArrowPatch((sx, sy), (x, y), connectionstyle=f"arc3,rad={rad}",
                                    arrowstyle="-|>,head_length=8,head_width=6",
                                    lw=2 + 22 * share, color=col, alpha=.95, zorder=3,
                                    shrinkA=14, shrinkB=10))
        lx, ly = LABEL_XY[d]
        a.text(lx, ly, f"{d}\n{share:.0%} · ef {ef:+.2f}", ha="center", va="top",
               fontsize=10, zorder=5,
               bbox=dict(boxstyle="round,pad=0.3", fc="white", ec=col, lw=2))
    seg = z[z["destino"] == "Segunda"]
    a.add_patch(Circle(SETTER, 0.42, color="#e2672a", ec="white", lw=2, zorder=4))
    a.text(sx, sy, "C", color="white", ha="center", va="center", fontweight="bold", zorder=5)
    if len(seg):
        a.text(sx + 0.55, sy + 0.35, f"Segunda {len(seg)/n:.0%}\nef {eficacia(seg['resultado']):+.2f}",
               fontsize=9, zorder=5, color="#16181c",
               bbox=dict(boxstyle="round,pad=0.25", fc="white", ec=CMAP(NORM(eficacia(seg['resultado']))), lw=2))


def pista(df, path):
    z = df[df["accion"] == "set"]
    buenos = z[z["pase"].isin(["Pase perfecto", "Pase bueno"])]
    malos = z[z["pase"].isin(["Pase malo", "Sin pase"])]
    fig, ax = plt.subplots(1, 3, figsize=(18, 7.2), gridspec_kw={"width_ratios": [1, 1, 1]})
    fig.suptitle("¿A dónde coloca y cómo sale?", fontsize=20, fontweight="bold", x=0.02, ha="left")
    _pista(ax[0], z, "Todo")
    _pista(ax[1], buenos, "Con pase bueno / perfecto")
    _pista(ax[2], malos, "Con pase malo / sin pase")
    sm = cm.ScalarMappable(norm=NORM, cmap=CMAP)
    cb = fig.colorbar(sm, ax=ax, orientation="horizontal", fraction=0.04, pad=0.02, aspect=50)
    cb.set_label("Eficacia del ataque  (rojo = pierde puntos · verde = gana puntos)   ·   grosor de flecha = % de balones")
    fig.savefig(path, dpi=130, bbox_inches="tight")
    print(f"Pista guardada en: {path}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv", nargs="+")
    ap.add_argument("--partido", help="filtrar por nombre de partido (contiene)")
    ap.add_argument("--out", default="informe_colocadora.png")
    a = ap.parse_args()

    df = cargar(a.csv, a.partido)
    z = df[df["accion"] == "set"]
    print(f"Partidos: {df['partido_id'].nunique()} · Colocaciones: {len(z)} · "
          f"Calidad media: {z['calidad'].mean():.2f}/3 · Eficacia ataque: {eficacia(z['resultado']):+.2f}")
    print("\nPUNTOS FLOJOS (de más a menos importante)")
    marca = {3: "‼", 2: "!", 1: "·"}
    for g, t in diagnostico(df):
        print(f"  {marca[g]} {t}")
    graficos(df, a.out)
    pista(df, a.out.replace(".png", "_pista.png"))


if __name__ == "__main__":
    main()