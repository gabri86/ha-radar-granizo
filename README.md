# Radar Granizo Mendoza para Home Assistant

Integración no oficial que avisa cuando hay **granizo probable cerca de tu casa o en camino**, con las imágenes del radar de la Dirección de Contingencias Climáticas de la Provincia de Mendoza, Argentina.

> [!IMPORTANT]
> **Es solo para la provincia de Mendoza.** Usa los radares del Gobierno de Mendoza, que cubren los oasis de la provincia. Fuera de Mendoza no tiene uso.

> [!WARNING]
> **Versión beta. Es una ayuda, no un sistema de alerta.** Puede no avisar, o avisar de granizo que no llega. No está afiliada al Gobierno de Mendoza ni reemplaza las alertas oficiales de Contingencias Climáticas, Defensa Civil o el Servicio Meteorológico Nacional. No la uses como única protección para personas, vehículos o cultivos. En [Qué tan bien funciona](#qué-tan-bien-funciona) están los números.

| Reflectividad | Granizo | Sensores |
|---|---|---|
| ![Tarjeta con la reflectividad del radar, una tormenta dentro del radio y su trayectoria](docs/reflectividad.png) | ![Tarjeta con la capa de granizo probable](docs/granizo.png) | ![Sensores y controles de la integración](docs/sensores.png) |

*Una tormenta real del 19 de diciembre de 2026: está dentro del radio de 50 km, pero su trayectoria va hacia el noreste, así que "Viene hacia casa" no se activa.*

## Qué incluye

- **Dos avisos:** granizo probable dentro de un radio que elegís, y granizo cuya trayectoria estimada pasa por tu casa.
- **Datos de la tormenta principal:** distancia, dirección, velocidad, rumbo, probabilidad y minutos estimados de llegada. La principal es la que viene hacia tu casa y llega antes; si ninguna viene, la más cercana.
- **Un aviso por tormenta:** si llega otra mientras la primera sigue viniendo, vuelve a avisar.
- **Una tarjeta con el radar animado sobre el mapa,** con tu ubicación, tu radio y la trayectoria estimada.
- **Aviso de falta de datos:** si el radar deja de publicar, nunca queda en "sin peligro".
- **No repite avisos:** recuerda qué tormentas ya avisó, aunque reinicies o actualices Home Assistant.

## Requisitos

- Home Assistant **2026.10 o posterior**.
- Una ubicación dentro de la provincia de Mendoza.
- Conexión a internet. No hace falta cuenta ni clave.

## Instalación

### Con el Marketplace (Home Assistant 2026.11 o posterior)
1. Andá a **Ajustes → Marketplace**.
2. Arriba a la derecha elegí **Add from link** (Agregar desde enlace).
3. Pegá `https://github.com/gabri86/ha-radar-granizo`. Si te pregunta el tipo, elegí **Integración**.
4. Abrí **Radar Granizo Mendoza**, instalala y reiniciá Home Assistant.

### Con HACS (Home Assistant 2026.10)
1. En HACS, abrí el menú de los tres puntos → **Repositorios personalizados**.
2. Pegá `https://github.com/gabri86/ha-radar-granizo` y elegí la categoría **Integración**.
3. Buscá **Radar Granizo Mendoza**, descargala y reiniciá Home Assistant.

### Manual
1. Copiá la carpeta `custom_components/radar_granizo` dentro de la carpeta `custom_components` de tu configuración de Home Assistant (la carpeta donde está `configuration.yaml`). Si `custom_components` no existe, creala.
2. Reiniciá Home Assistant.

Para actualizar a mano, reemplazá la carpeta entera y reiniciá.

## Configuración

Andá a **Ajustes → Dispositivos y servicios → Agregar integración → Radar Granizo Mendoza**.

| Opción | Por defecto | Qué hace |
|---|---|---|
| Ubicación | La de tu Home Assistant | El punto que se vigila. |
| Radio de aviso | 30 km (de 5 a 150) | Avisa si hay granizo probable a menos de esa distancia. |
| Probabilidad mínima | 50 % (de 50 a 90) | Ignora zonas con una probabilidad menor. Con 50 % se tiene en cuenta todo lo que marca el radar. |

Para cambiarlas después, entrá a **Configurar** en la integración. El radio y la probabilidad también son controles deslizantes que podés poner en un tablero.

**¿Qué radio conviene?** Las tormentas que medimos se movían en general entre 5 y 50 km/h, con unos 33 km/h típicos. A esa velocidad, 30 km son cerca de 55 minutos y 15 km, menos de media hora. Un radio más grande avisa antes, pero con más avisos de granizo que no llega.

## La tarjeta del mapa

Editá un tablero, tocá **Agregar tarjeta** y buscá **Radar Granizo Mendoza**. No hay que agregar ningún recurso a mano.

La tarjeta no tiene editor visual: se configura con unas pocas líneas de YAML. Al agregarla se abre el editor de código; pegá ahí cualquiera de los ejemplos de abajo.

### Opciones

| Opción | Valores | Por defecto |
|---|---|---|
| `capa` | `dbz`: reflectividad, toda la lluvia. `granizo`: solo granizo probable | `dbz` |
| `compacta` | `true`: solo el resumen, el mapa con la imagen más reciente y la escala. Sin reproducción, con dos botones arriba a la derecha para cambiar de capa | `false` |
| `zoom` | Acercamiento inicial, en números enteros (ver abajo) | `8` |

| `zoom` | Qué se ve, en una tarjeta de unos 400 píxeles de ancho |
|---|---|
| `7` | Unos 400 km de ancho: casi toda la provincia |
| `8` | Unos 200 km de ancho: sirve con radios de 30 a 50 km |
| `9` | Unos 100 km de ancho: sirve con radios chicos |
| `10` | Unos 50 km de ancho: tu ciudad y alrededores |

Siempre se puede acercar o alejar con los botones `+` y `−`; el zoom solo define cómo arranca.

### Ejemplos según para qué la quieras

**Radar completo, para la computadora.** Reflectividad animada de la última hora, con reproducción y botones de capa.

```yaml
type: custom:radar-granizo-card
capa: dbz
zoom: 8
```

**Solo granizo.** Igual que la anterior, pero arranca mostrando solo las zonas con granizo probable.

```yaml
type: custom:radar-granizo-card
capa: granizo
zoom: 8
```

**Compacta, para el celular.** Ocupa menos lugar y muestra lo importante. En tableros por secciones, dale al menos 4 filas de alto (5 queda cómodo).

```yaml
type: custom:radar-granizo-card
compacta: true
capa: granizo
zoom: 8
grid_options:
  columns: 12
  rows: 5
```

**Reflectividad y granizo lado a lado.** Dos tarjetas en la misma sección de un tablero por secciones.

```yaml
type: custom:radar-granizo-card
capa: dbz
zoom: 7
grid_options:
  columns: 6
  rows: 8
```

```yaml
type: custom:radar-granizo-card
capa: granizo
zoom: 7
grid_options:
  columns: 6
  rows: 8
```

**Que aparezca solo cuando hay granizo.** La tarjeta compacta se oculta mientras no haya granizo probable en la zona del radar. Si el radar deja de publicar, también aparece, para que se vea "Sin datos".

```yaml
type: custom:radar-granizo-card
compacta: true
capa: granizo
visibility:
  - condition: state
    entity_id: sensor.radar_granizo_estado
    state: [sin_datos, lejos, en_radio, viene, encima]
```

**Mapa con los datos del aviso.** La compacta más tres mosaicos con el estado, la distancia y la llegada estimada.

```yaml
type: vertical-stack
cards:
  - type: custom:radar-granizo-card
    compacta: true
    capa: granizo
  - type: tile
    entity: sensor.radar_granizo_estado
  - type: grid
    columns: 2
    square: false
    cards:
      - type: tile
        entity: sensor.radar_granizo_distancia
      - type: tile
        entity: sensor.radar_granizo_llegada
```

### Cómo leer el mapa

- El punto azul es tu ubicación y el círculo punteado, tu radio de aviso.
- Cada zona con granizo probable tiene un círculo. En **rojo**, las que vienen hacia tu casa.
- La línea con puntos es la trayectoria estimada a 10, 20 y 30 minutos.
- El resumen de arriba habla de la tormenta principal: la que viene hacia tu casa o, si ninguna viene, la más cercana.

**Vas a ver manchas fijas sobre la cordillera en la capa de reflectividad, aunque esté despejado.** Son ecos de los cerros, no tormentas, y no disparan avisos.

Si la tarjeta no aparece en la lista después de instalar, recargá la página con Ctrl + F5, o cerrá y volvé a abrir la app.

## Entidades

| Entidad | entity_id | Qué muestra |
|---|---|---|
| Estado | `sensor.radar_granizo_estado` | Resumen (ver abajo) |
| Granizo en el radio | `binary_sensor.radar_granizo_en_radio` | Hay granizo probable dentro del radio |
| Viene hacia casa | `binary_sensor.radar_granizo_viene_hacia_casa` | La trayectoria estimada pasa por tu ubicación |
| Aviso de granizo | `event.radar_granizo_aviso` | Se dispara una vez por tormenta: `viene` cuando su trayectoria pasa por tu casa y `encima` si llega. Trae los datos de esa tormenta (ver abajo) |
| Tormentas en el radio | `sensor.radar_granizo_tormentas_en_radio` | Cuántas zonas de granizo probable hay dentro del radio |
| Distancia | `sensor.radar_granizo_distancia` | Km a la tormenta principal |
| Dirección | `sensor.radar_granizo_direccion` | Hacia dónde está, visto desde tu casa (`N`, `NE`, `E`, `SE`, `S`, `SO`, `O`, `NO`) |
| Rumbo | `sensor.radar_granizo_rumbo` | Hacia dónde se mueve |
| Velocidad | `sensor.radar_granizo_velocidad` | En km/h |
| Probabilidad | `sensor.radar_granizo_probabilidad` | Piso de la franja que informa el radar: 70 significa "de 70 a 80 %" |
| Llegada estimada | `sensor.radar_granizo_llegada` | Minutos; solo si viene hacia tu casa |
| Radio de aviso | `number.radar_granizo_radio` | Control para cambiarlo |
| Probabilidad mínima | `number.radar_granizo_probabilidad_minima` | Control para cambiarla |
| Última imagen | `sensor.radar_granizo_ultima_imagen` | Hora de la última imagen usada |
| Radar sin datos | `binary_sensor.radar_granizo_radar_sin_datos` | Encendido si la última imagen tiene más de 20 minutos |

Distancia, dirección, rumbo, velocidad y probabilidad describen la **tormenta principal**: la que viene hacia tu casa y llega antes o, si ninguna viene, la más cercana. Cuando no hay granizo probable aparecen como "desconocido". Es normal.

**Atributos de `event.radar_granizo_aviso`:** `celula` (número que identifica la tormenta mientras se la sigue), `distancia`, `direccion`, `rumbo`, `velocidad`, `probabilidad`, `llegada` (minutos), `latitud` y `longitud`.

**Valores de `sensor.radar_granizo_estado`**

| Valor | Significa |
|---|---|
| `sin_granizo` | No hay granizo probable en toda la zona del radar |
| `lejos` | Hay, pero fuera de tu radio |
| `en_radio` | Hay dentro de tu radio, sin trayectoria hacia tu casa |
| `viene` | La trayectoria estimada pasa por tu casa |
| `encima` | Está a 3 km o menos |
| `sin_datos` | El radar no publica imágenes nuevas: **no se sabe si hay peligro** |

## Ejemplos de automatización

La integración no manda notificaciones sola: hay que crear la automatización. Cambiá `notify.notify` por la acción de tu celular, por ejemplo `notify.mobile_app_tu_celular`.

**Granizo dentro del radio, como máximo un aviso por hora**

```yaml
alias: Granizo en el radio
triggers:
  - trigger: state
    entity_id: binary_sensor.radar_granizo_en_radio
    to: "on"
conditions:
  - condition: template
    value_template: >-
      {{ this.attributes.last_triggered is none
         or (now() - this.attributes.last_triggered).total_seconds() > 3600 }}
actions:
  # Espera a que se actualicen todos los sensores de la misma imagen.
  - delay: {seconds: 3}
  - action: notify.notify
    data:
      title: Granizo probable cerca
      message: >-
        A {{ states('sensor.radar_granizo_distancia') | float(0) | round }} km
        ({{ states('sensor.radar_granizo_direccion') }}), probabilidad de
        {{ states('sensor.radar_granizo_probabilidad') }} % o más.
mode: single
```

**Granizo en camino o encima, una vez por tormenta**

Usa el evento, que ya trae los datos de la tormenta que avisa. Si viene otra, avisa de nuevo.

```yaml
alias: Viene granizo a casa
triggers:
  - trigger: event.received
    target:
      entity_id: event.radar_granizo_aviso
    options:
      event_type: [viene, encima]
actions:
  - variables:
      a: "{{ trigger.to_state.attributes }}"
  - action: notify.notify
    data:
      title: >-
        {% if a.event_type == 'encima' %}Granizo probable encima de tu casa
        {% elif a.llegada is number %}Viene granizo: unos {{ a.llegada | round(0) | int }} min
        {% else %}Viene granizo hacia tu casa{% endif %}
      message: >-
        A {{ a.distancia | round(0) | int }} km ({{ a.direccion }}), probabilidad de
        {{ a.probabilidad }} % o más.
      data:
        # Solo Android: entrega inmediata, por el canal de alarma.
        ttl: 0
        priority: high
        channel: alarm_stream
mode: queued
```

**Probá el aviso antes de necesitarlo**, también con el celular en silencio: que suene o no depende del volumen de alarma, del modo No molestar y de cada teléfono.

## Cómo decide

1. Cada 2 minutos consulta si hay imágenes nuevas y descarga solo las que faltan.
2. **Granizo en el radio** usa la capa de probabilidad de granizo que calcula Contingencias. Se activa si hay al menos 1 km² con la probabilidad mínima dentro del radio, y se sostiene 10 minutos para no parpadear.
3. **Cada tormenta se sigue entre imágenes** comparando dónde estaba, hacia dónde iba y dónde aparece después. Así los avisos salen una vez por tormenta.
4. **Viene hacia casa** mide cuánto se movió cada tormenta comparando las imágenes de los últimos 18 minutos, y la proyecta en línea recta hasta 45 minutos. El margen es de 3 km más 0,2 km por cada minuto de anticipación. Pide dos imágenes en las que la trayectoria de esa misma tormenta pase por tu casa, salvo que ya esté encima.
5. Los ecos fijos de los cerros se detectan comparando imágenes de varios días y no se usan para medir el movimiento.
6. Si la última imagen tiene más de 20 minutos, los avisos pasan a **no disponible**. El radar a veces deja de publicar durante horas.

## Qué tan bien funciona

La integración traduce lo que marca el radar; no predice granizo por su cuenta. Por eso se mide contra el propio radar: "llegó" quiere decir que **el radar marcó granizo probable a 3 km o menos**. Si después cae granizo o no depende del cálculo de Contingencias, no de la integración.

Se repitió el cálculo de la integración, imagen por imagen, en los 17 períodos con granizo del 1 al 25 de diciembre de 2026, en 200 lugares al azar de la provincia por mitad del mes. Los ajustes se hicieron con la primera mitad y se comprobaron con la segunda, que no se usó para ajustar.

**Fuera de la cordillera** (lugares sin ecos de los cerros a menos de 10 km):

| | 1 al 14 de diciembre | 16 al 25 de diciembre |
|---|---|---|
| Lugares / llegadas medidas | 169 / 179 | 138 / 17 |
| **Granizo en el radio (30 km)**: avisó antes | 97 % | 100 % |
| … con 10 min o más | 93 % | 82 % |
| … anticipación mediana | 44 min | 26 min |
| **Granizo en el radio (50 km)**: avisó antes | 99 % | 100 % |
| **Viene hacia casa**: avisó antes | 85 % | 76 % |
| … con 10 min o más | 75 % | 59 % |
| … anticipación mediana | 34 min | 20 min |
| **Llegada estimada** de 40 min o menos: acierto dentro de ±10 min | 78 % (99 casos) | 83 % (12 casos) |
| Avisos "viene" en los que no pasó ni a 10 km | 44 % | 50 % |
| Avisos "viene" repetidos para la misma tormenta | 0 % | 0 % |

La anticipación se mide dentro de la hora previa, así que 60 min es el máximo posible. La segunda mitad tuvo pocas tormentas en zonas habitadas, por eso tiene pocas llegadas.

- **El radio es lo más confiable para no perderte nada.** La mayoría de las veces el granizo no llega a tu casa: es un "atento, hay granizo cerca".
- **"Viene hacia casa" acierta en la mayoría de los casos, pero no en todos.** Que no se active no significa que estés a salvo: hay tormentas que nacen cerca, giran o duran poco. Cerca de la mitad de sus avisos son por tormentas que después se desvían.
- **La llegada estimada es buena hasta unos 40 minutos.** Más allá, tomala como orientativa.

**En la cordillera** el radar tiene ecos fijos de los cerros, que se filtran para medir el movimiento. Ahí el aviso por radio funciona igual, pero **"Viene hacia casa" casi nunca se activa** (lo hizo en 1 de cada 10 llegadas). Si vivís cerca de la cordillera, usá el aviso por radio.

Para repetir la medición con otras fechas o después de un cambio: `python tools/backtest.py CARPETA_CON_IMÁGENES` y `python tools/backtest_report.py resultado.json`.

## Privacidad y uso del servidor

- Tu ubicación no sale de tu Home Assistant: las cuentas se hacen ahí. Al sitio de Contingencias solo se le piden las imágenes, iguales para todos.
- El mapa de calles lo sirve Home Assistant, con datos de OpenStreetMap.
- El intervalo de 2 minutos es fijo, para no cargar el servidor de la provincia. Es el mismo ritmo con el que publica imágenes.

## Problemas

| Qué pasa | Qué revisar |
|---|---|
| Estado `sin_datos` | Fijate si el [radar oficial](https://www2.contingencias.mendoza.gov.ar/radar/web/) muestra imágenes recientes. Si ahí tampoco hay, hay que esperar. |
| No aparece la tarjeta | Ctrl + F5, o cerrar y abrir la app. Si sigue igual, reiniciá Home Assistant. |
| El mapa de fondo está gris | Revisá que tengas Home Assistant 2026.10 o posterior y acceso a internet. |
| "Esa ubicación está fuera del alcance del radar" | El punto elegido está lejos de Mendoza. La integración no sirve para esa zona. |

Contingencias no publica una API documentada. Si cambia su sitio, la integración puede dejar de funcionar hasta que se actualice.

Para reportar un problema, activá el registro de depuración, reiniciá y adjuntá al [issue](https://github.com/gabri86/ha-radar-granizo/issues) las líneas de `radar_granizo`:

```yaml
logger:
  logs:
    custom_components.radar_granizo: debug
```

## Desarrollo

```bash
pip install -r requirements-test.txt
pytest
```

Las pruebas usan tormentas simuladas, así que no consultan el radar. `python tools/demo.py viene` (o `lejos`, o `nada`) levanta un radar falso para ver la tarjeta sin esperar una tormenta: cambiá `WEB_URL` en `const.py` por `http://127.0.0.1:9100/` mientras probás.

## Licencia

Código: MIT. La tarjeta incluye [Leaflet](https://leafletjs.com/) (BSD de 2 cláusulas, ver `LICENSE-leaflet`).

Datos e imágenes del radar: Dirección de Contingencias Climáticas, Gobierno de Mendoza.
