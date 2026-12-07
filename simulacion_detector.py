"""
Simulación de un detector de anomalías para informes DMARC.

Problema
--------
Cada día, los informes DMARC de un dominio indican desde qué IPs se han
enviado correos en su nombre. Contamos x[n] = número de IPs nuevas que
fallan DMARC el día n. En días normales es un ruido de fondo pequeño
(reenvíos, listas de correo); una campaña de suplantación lo dispara.

Modelo
------
    H0 (día normal):  x[n] ~ Poisson(λ)
    H1 (ataque):      x[n] ~ Poisson(λ + A)

Detectores (Neyman-Pearson: umbral elegido para una P_FA fijada)
------------------------------------------------------------------
    Corto:      alarma si x[n] ≥ γ_corto                  (ataques de un día)
    Largo:      alarma si x[n] + ... + x[n-4] ≥ γ_largo   (campañas de varios días)
    Combinado:  alarma si salta el corto O el largo

Qué hace este script
--------------------
    1. Estima λ con 30 días normales (estimador ML = media muestral).
    2. Calcula los umbrales de los dos detectores.
    3. Comprueba por Monte Carlo la P_FA y la P_D frente a la teoría.
    4. Compara los detectores con curvas ROC y en dos escenarios:
       campaña de 5 días y ataque de un solo día.
    5. Guarda las gráficas en la carpeta figuras/.
"""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from scipy.stats import poisson


# ===== Parámetros =====
SEMILLA = 42             # semilla fija: resultados repetibles
LAMBDA_REAL = 1.5        # λ real de los días normales (en la realidad es desconocido)
N_DIAS_ESTIMACION = 30   # días normales con los que se estima λ
PFA_OBJETIVO = 0.005     # P_FA de diseño de cada detector (por día)
DIAS_VENTANA = 5         # días que suma el detector largo
N_SIM = 100_000          # ventanas simuladas en cada Monte Carlo
VALORES_A = range(0, 16) # tamaños de ataque A que se barren
A_EJEMPLO = 5            # ataque usado para las comprobaciones puntuales
A_ROC = 2                # ataque pequeño para las ROC: ahí se ve la diferencia

CARPETA_FIGURAS = Path(__file__).parent / "figuras"

rng = np.random.default_rng(SEMILLA)
plt.rcParams["keymap.quit_all"] = ["escape"]   # Esc cierra todas las figuras


# ===== Funciones =====
def umbral(lam, pfa):
    """Menor umbral entero γ tal que P(X ≥ γ) ≤ pfa, con X ~ Poisson(lam)."""
    gamma = 0
    # poisson.sf(k) = P(X > k), así que P(X ≥ γ) = poisson.sf(γ - 1)
    while poisson.sf(gamma - 1, lam) > pfa:
        gamma += 1
    return gamma


def simular_ventanas(A, escenario):
    """
    Devuelve una matriz N_SIM × DIAS_VENTANA: cada fila es una ventana de días.

    escenario = "campanya": los 5 días tienen ataque, Poisson(λ + A).
    escenario = "un_dia":   4 días normales y el último con ataque.
    Con A = 0 los dos escenarios son días normales (sirven para medir P_FA).
    """
    if escenario == "campanya":
        return rng.poisson(LAMBDA_REAL + A, size=(N_SIM, DIAS_VENTANA))

    ventanas = rng.poisson(LAMBDA_REAL, size=(N_SIM, DIAS_VENTANA))
    ventanas[:, -1] = rng.poisson(LAMBDA_REAL + A, N_SIM)   # último día: ataque
    return ventanas


def detectar(ventanas, gamma_corto, gamma_largo):
    """
    Aplica los tres detectores a cada ventana (cada fila).
    Devuelve tres vectores booleanos de longitud N_SIM: corto, largo y OR.
    """
    # «Algún día ≥ γ» equivale a «el máximo de la ventana ≥ γ»
    corto = ventanas.max(axis=1) >= gamma_corto
    largo = ventanas.sum(axis=1) >= gamma_largo
    return corto, largo, corto | largo


# ===== 1. Estimación de λ =====
# Estimador ML de una Poisson: la media muestral.
# Es insesgado y eficiente: su varianza alcanza la cota de Cramér-Rao, λ/N.
x = rng.poisson(LAMBDA_REAL, N_DIAS_ESTIMACION)
lam_hat = np.mean(x)
desv_lam_hat = np.sqrt(lam_hat / N_DIAS_ESTIMACION)

print("===== 1. Estimación =====")
print(f"Días normales observados: {x}")
print(f"λ̂ = {lam_hat:.3f}  (desviación típica ≈ {desv_lam_hat:.3f}, λ real = {LAMBDA_REAL})")


# ===== 2. Umbrales =====
# El cociente de verosimilitudes es creciente en x, así que el test de
# Neyman-Pearson se reduce a comparar con un umbral: x ≥ γ.
# Detector largo: la suma de DIAS_VENTANA Poisson(λ) independientes es Poisson(DIAS_VENTANA·λ).
gamma_corto = umbral(lam_hat, PFA_OBJETIVO)
gamma_largo = umbral(DIAS_VENTANA * lam_hat, PFA_OBJETIVO)

print("\n===== 2. Umbrales =====")
print(f"γ_corto = {gamma_corto}   (P_FA de diseño = {poisson.sf(gamma_corto - 1, lam_hat):.4f})")
print(f"γ_largo = {gamma_largo}  (P_FA de diseño = {poisson.sf(gamma_largo - 1, DIAS_VENTANA * lam_hat):.4f})")


# ===== 3. Comprobación por Monte Carlo (detector corto, un día) =====
# Los umbrales salen de λ̂, pero los datos se generan con el λ real:
# así la simulación incluye el error de estimación, como en la realidad.
dias_normales = rng.poisson(LAMBDA_REAL, N_SIM)
dias_ataque = rng.poisson(LAMBDA_REAL + A_EJEMPLO, N_SIM)

pfa_medida = np.mean(dias_normales >= gamma_corto)
pd_medida = np.mean(dias_ataque >= gamma_corto)
pfa_teorica = poisson.sf(gamma_corto - 1, LAMBDA_REAL)
pd_teorica = poisson.sf(gamma_corto - 1, LAMBDA_REAL + A_EJEMPLO)

print("\n===== 3. Monte Carlo, detector corto =====")
print(f"P_FA: medida {pfa_medida:.4f}  |  teórica {pfa_teorica:.4f}")
print(f"P_D (A = {A_EJEMPLO}): medida {pd_medida:.4f}  |  teórica {pd_teorica:.4f}")


# ===== 4. Barrido del tamaño del ataque en los dos escenarios =====
# Para cada escenario y cada A guardamos la P_D de los tres detectores.
pd = {
    escenario: {"corto": [], "largo": [], "or": []}
    for escenario in ("campanya", "un_dia")
}

for A in VALORES_A:
    for escenario in ("campanya", "un_dia"):
        ventanas = simular_ventanas(A, escenario)
        corto, largo, combinado = detectar(ventanas, gamma_corto, gamma_largo)
        pd[escenario]["corto"].append(np.mean(corto))
        pd[escenario]["largo"].append(np.mean(largo))
        pd[escenario]["or"].append(np.mean(combinado))

# Con A = 0 no hay ataque: la «P_D» medida es en realidad la P_FA por ventana.
print("\n===== 4. P_FA por ventana de 5 días (A = 0) =====")
for detector in ("corto", "largo", "or"):
    print(f"{detector:>5}: {pd['campanya'][detector][0]:.4f}")
# El OR da menos que corto + largo: las dos alarmas se solapan
# (un día muy alto también empuja la suma por encima de γ_largo).

i = VALORES_A.index(A_EJEMPLO)
print(f"\nP_D con A = {A_EJEMPLO}:")
print(f"  campaña de 5 días: corto {pd['campanya']['corto'][i]:.3f} | "
      f"largo {pd['campanya']['largo'][i]:.3f} | OR {pd['campanya']['or'][i]:.3f}")
print(f"  ataque de 1 día:   corto {pd['un_dia']['corto'][i]:.3f} | "
      f"largo {pd['un_dia']['largo'][i]:.3f} | OR {pd['un_dia']['or'][i]:.3f}")


# ===== 5. Curvas ROC (campaña de 5 días con A = A_ROC) =====
# Se recorren todos los umbrales posibles: cada umbral da un punto (P_FA, P_D).
# Los estadísticos (máximo y suma) se calculan una sola vez.
ventanas_normales = simular_ventanas(0, "campanya")
ventanas_ataque = simular_ventanas(A_ROC, "campanya")

estadisticos = {
    "corto": (ventanas_normales.max(axis=1), ventanas_ataque.max(axis=1)),
    "largo": (ventanas_normales.sum(axis=1), ventanas_ataque.sum(axis=1)),
}

roc = {}
for detector, (normales, ataque) in estadisticos.items():
    umbrales = range(0, ataque.max() + 2)
    roc[detector] = (
        [np.mean(normales >= g) for g in umbrales],   # P_FA de cada umbral
        [np.mean(ataque >= g) for g in umbrales],     # P_D de cada umbral
    )


# ===== 6. Gráficas =====
CARPETA_FIGURAS.mkdir(exist_ok=True)
ETIQUETAS = {
    "corto": ("Detector corto (máximo)", "o", "-"),
    "largo": ("Detector largo (suma)", "s", "-"),
    "or": ("Combinado OR", "^", "--"),
}

# --- ROC ---
plt.figure()
for detector, (lista_pfa, lista_pd) in roc.items():
    etiqueta, marcador, linea = ETIQUETAS[detector]
    plt.plot(lista_pfa, lista_pd, marker=marcador, linestyle=linea, label=etiqueta)
plt.xscale("log")
plt.xlabel("P_FA (por ventana de 5 días)")
plt.ylabel("P_D")
plt.title(f"Curvas ROC: campaña de 5 días con A = {A_ROC}")
plt.grid(True)
plt.legend()
# Con P_FA < 1e-4 hay muy pocas falsas alarmas simuladas: esa zona no es fiable.
plt.savefig(CARPETA_FIGURAS / "roc_campanya.png", dpi=150)

# --- P_D frente a A en cada escenario ---
TITULOS = {
    "campanya": ("Campaña de 5 días", "A (IPs extra por día)"),
    "un_dia": ("Ataque de 1 día", "A (IPs extra el día de ataque)"),
}

for escenario, (titulo, eje_x) in TITULOS.items():
    plt.figure()
    for detector, (etiqueta, marcador, linea) in ETIQUETAS.items():
        plt.plot(VALORES_A, pd[escenario][detector],
                 marker=marcador, linestyle=linea, label=etiqueta)
    plt.xlabel(eje_x)
    plt.ylabel("P_D")
    plt.title(f"P_D frente al tamaño del ataque: {titulo.lower()}")
    plt.ylim(0, 1)
    plt.grid(True)
    plt.legend()
    plt.savefig(CARPETA_FIGURAS / f"pd_{escenario}.png", dpi=150)

print(f"\nGráficas guardadas en: {CARPETA_FIGURAS}")
plt.show()   # muestra todas las figuras a la vez (Esc las cierra todas)
