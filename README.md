# Detector de suplantación de correo a partir de informes DMARC

Detector estadístico que analiza los informes DMARC de un dominio y avisa cuando aparece una actividad de suplantación anómala. Se diseña con **teoría de la detección** (test de Neyman-Pearson sobre un modelo de Poisson) y se valida con **simulación Monte Carlo**: umbrales, probabilidad de falsa alarma, probabilidad de detección y curvas ROC.

> Proyecto personal que aplica a un problema real de ciberseguridad lo visto en la asignatura de Procesado de Señal (estimación y detección) del grado en Ingeniería de Telecomunicaciones (UPC, ETSETB).

---

## 1. El problema

Cualquiera puede enviar un correo poniendo `From: facturas@tuempresa.com`. **DMARC** permite al dueño del dominio decir a los servidores de correo qué hacer con los mensajes que no superan la autenticación (SPF/DKIM). Además, le hace llegar **informes diarios** con todas las IPs que han enviado correo en su nombre.

Esos informes suelen tener ruido de fondo: reenvíos, listas de correo, algún servicio mal configurado. Una campaña de suplantación (por ejemplo, un fraude de cambio de IBAN) se manifiesta como **muchas IPs nuevas que fallan DMARC a la vez**.

La pregunta es cuándo un día deja de ser ruido y pasa a ser un ataque, sin llenar de falsas alarmas a quien lee los informes.

## 2. Modelo

**Señal.** Cada día *n* se calcula

$$x[n] = \text{número de IPs nuevas que fallan DMARC el día } n$$

Se cuentan las IPs **distintas** y no los correos. Una lista de correo puede generar 40 fallos desde una sola IP conocida; una botnet genera fallos desde decenas de IPs nuevas.

**Hipótesis.** Al ser un recuento de sucesos raros e independientes, se modela con una distribución de Poisson:

$$H_0 \text{ (día normal)}: \; x[n] \sim \text{Poisson}(\lambda) \qquad\qquad H_1 \text{ (ataque)}: \; x[n] \sim \text{Poisson}(\lambda + A)$$

donde λ es el ruido de fondo del dominio y *A* es el número medio de IPs extra que aporta el ataque.

## 3. Estimación de λ

Cada dominio tiene su propio λ, que se estima con los últimos *N* = 30 días **sin incidentes**. Los días con alarma se excluyen de la estimación para que un ataque no se convierta en «lo normal».

El estimador de máxima verosimilitud de una Poisson es la media muestral:

$$\hat\lambda = \frac{1}{N}\sum_{n=1}^{N} x[n], \qquad \operatorname{var}(\hat\lambda) = \frac{\lambda}{N}$$

Es insesgado y **eficiente**: su varianza alcanza la cota de Cramér-Rao. Con *N* = 30 y λ = 1,5, la desviación típica es ≈ 0,22.

## 4. Detectores

En la Poisson, el cociente de verosimilitudes es creciente en *x*, así que el test de Neyman-Pearson se reduce a **comparar con un umbral** γ. Ese umbral se elige para que la probabilidad de falsa alarma no supere un valor fijado, P_FA ≤ 0,005 por detector y día:

$$\gamma = \min\{\, g : P(X \ge g \mid H_0) \le P_{FA} \,\}$$

| Detector | Estadístico | Distribución bajo H₀ | Umbral (λ̂ = 1,47) | Pensado para |
|---|---|---|---|---|
| **Corto** | $x[n]$ | Poisson(λ) | γ = 6 | ataques de un día, alarma inmediata |
| **Largo** | $y[n] = x[n] + \dots + x[n-4]$ | Poisson(5λ) | γ = 16 | campañas de varios días |
| **Combinado** | corto **OR** largo | — | — | los dos casos |

El detector largo usa que la suma de Poisson independientes es otra Poisson con la suma de los parámetros.

## 5. Resultados de la simulación

Datos generados con λ = 1,5 y umbrales calculados con λ̂, de modo que se incluye el error de estimación. Cada punto corresponde a 100.000 realizaciones.

**Validación del modelo** (detector corto, un día):

| | Medido | Teórico |
|---|---|---|
| P_FA | 0,0047 | 0,0045 |
| P_D con A = 5 | 0,630 | 0,631 |

### Curvas ROC: campaña de 5 días con A = 2

![ROC](figuras/roc_campanya.png)

La suma domina al máximo con **cualquier** P_FA. Con P_FA ≈ 0,005 por ventana, el detector largo detecta ≈ 0,67 frente a ≈ 0,29 del corto.

No es casualidad. Con días independientes y una campaña de intensidad constante, el cociente de verosimilitudes depende de los datos solo a través de la suma, que es un **estadístico suficiente**. Por Neyman-Pearson, el test sobre la suma es el más potente para este escenario.

*Nota:* por debajo de P_FA ≈ 10⁻⁴ hay muy pocas falsas alarmas simuladas, y los puntos de esa zona no son fiables.

### Campaña de 5 días

![Campaña](figuras/pd_campanya.png)

### Ataque de un solo día

![Un día](figuras/pd_un_dia.png)

Con un solo día de ataque, la suma arrastra el ruido de 4 días normales y el detector corto gana para cualquier *A*. Con A = 5:

| | Corto | Largo | OR |
|---|---|---|---|
| Ataque de 1 día | 0,639 | 0,195 | 0,646 |

### Coste del detector combinado

| P_FA por ventana de 5 días | Corto | Largo | OR |
|---|---|---|---|
| Medida | 0,0229 | 0,0046 | 0,0254 |

El OR tiene menos falsas alarmas que la suma de las dos (0,0275) porque las alarmas se solapan: un día muy alto también empuja la suma por encima de su umbral.

## 6. Conclusiones

1. **La simulación valida el modelo**: umbrales, P_FA y P_D medidos coinciden con los teóricos.
2. **Ningún detector es mejor en todo.** La suma gana con campañas de varios días; el máximo gana con ataques de un día y además avisa el mismo día.
3. **El detector combinado (OR)** iguala o supera al mejor en cada escenario. A cambio, tiene algo más de falsas alarmas que el corto solo (+11 %).
4. En producción, λ̂ y los umbrales se recalculan cada día con la ventana móvil de 30 días.

## 7. Limitaciones y trabajo futuro

- **Modelo supuesto, no medido:** falta contrastar con datos reales que el ruido de fondo sea Poisson y estacionario. Puede haber efecto fin de semana o sobredispersión (varianza mayor que la media); en ese caso, una binomial negativa podría encajar mejor.
- **Comparación del OR a igual P_FA:** las curvas de P_D frente a A comparan detectores con P_FA distintas. Una ROC del detector combinado permitiría una comparación justa.
- **CUSUM:** un detector secuencial que acumula evidencia día a día podría detectar campañas de duración desconocida mejor que una ventana fija de 5 días.
- **Siguiente paso:** aplicar el detector a informes DMARC reales (parseo del XML agregado, `rua`).

## 8. Cómo ejecutarlo

Requiere Python 3.10 o superior.

```bash
pip install -r requirements.txt
python simulacion_detector.py
```

El script imprime los resultados en la terminal, guarda las gráficas en `figuras/` y las muestra en pantalla (**Esc** las cierra todas). Los parámetros (λ, P_FA, días de la ventana, número de simulaciones…) están al principio del archivo.

## Estructura

```
├── simulacion_detector.py   # estimación, umbrales, Monte Carlo y gráficas
├── requirements.txt
├── figuras/                 # gráficas generadas por el script
└── README.md
```
