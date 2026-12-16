<p align="center">
  <a href="README.md"><img src="custom_components/naturgy_energia/brand/logo@2x.png" alt="Ha-Naturgy" width="420"></a>
</p>

# 📘 Guía de Ha-Naturgy

[Configuración](#️-configuración) · [Tarjeta](#-tarjeta) · [Aviso](#-aviso-de-fin-de-contrato) · [Actualización](#-cuándo-se-actualiza) · [Facturas](#-facturas-en-pdf) · [Base de datos](#️-base-de-datos) · [Sensores](#-sensores) · [Cálculos](#-cómo-se-calcula) · [Seguridad](#-seguridad) · [Problemas](#️-problemas-frecuentes)

## ⚙️ Configuración

Se hace en **Ajustes → Dispositivos y servicios**. El DNI y la contraseña son los del Área de Clientes de Naturgy.

| Opción | Para qué sirve |
|---|---|
| **Guardar las facturas de** | Viviendas cuyos PDF se guardan en este servidor. Los datos de todas se muestran siempre |
| **Cada cuánto consultar Naturgy** | Mensual (cada 30 días, la recomendada), semanal o diaria |
| **Nombre de la vivienda** | El que tú quieras, por ejemplo «Piso» o «Casa de campo». Se usa en el panel, en los avisos y en la carpeta de las facturas. Si lo dejas vacío, se usa la localidad o la calle de tu contrato |

Arriba del formulario aparece la dirección y los servicios de cada número. Úsalo para no cruzar los nombres:

```text
1. Calle Ejemplo 1 (luz, gas)
2. Calle Ejemplo 2 (luz)
```

Para cambiarlo después, pulsa **Configurar** en la integración.

### 🏠🏡 Un servidor en cada casa

No pongas Ha-Naturgy en los dos con la misma cuenta: Naturgy puede bloquear al segundo con el error «Naturgy ha bloqueado la petición. Espera una hora antes de repetir».

Deja Ha-Naturgy en uno y usa [**Ha-Naturgy Red**](https://github.com/DIAZGZA/Ha-Naturgy-Red) para enviar los datos y las facturas al otro.

## 🎴 Tarjeta

En tu panel, **Editar → Añadir tarjeta → Ha-Naturgy**. Encuentra las viviendas sola.

| Pestaña | Qué enseña |
|---|---|
| **Resumen** | Saldo, total facturado y última factura de cada contrato |
| **Cada vivienda** | Contratos con su CUPS, consumo, excedentes y tabla de facturas con sus PDF |
| **Monedero** | Saldo, abonos, descuentos por vivienda y movimientos |
| **Amortización** | Cuánto has recuperado de las placas y cuándo se pagan |

En el editor de la tarjeta solo se cambia el título. Los datos de las placas se ponen en la [integración](#amortización).

El selector de año filtra por la **fecha de emisión** de la factura. Las gráficas de energía se agrupan por mes de consumo.

## 🔔 Aviso de fin de contrato

Es una automatización que avisa una vez por contrato. Se importa con el botón del [README](README.md#-aviso-de-fin-de-contrato).

| Canal | De inicio | Preparación |
|---|---|---|
| **Home Assistant** | Siempre | Ninguna |
| 📱 **Móvil (push)** | Activado | Elige los móviles con la aplicación de Home Assistant |
| 💬 **WhatsApp** | Desactivado | Conecta la integración [WhatsApp de FaserF](https://github.com/FaserF/ha-whatsapp) y escribe los números con prefijo: `34600000000`. Varios, separados por comas |
| ✉️ **Correo** | Desactivado | Añade la integración **SMTP**, pulsa **Añadir destinatario** con la dirección y elígelo en la lista |

- **Antelación:** 2 meses. Se puede cambiar, igual que la hora.
- **Prueba:** **⋮ → Ejecutar acciones** envía un mensaje por cada canal activado.
- **Otros canales:** en **Otras acciones** puedes añadir, por ejemplo, Telegram, con las variables `{{ titulo }}` y `{{ mensaje }}`.
- **Gmail:** en SMTP necesitas una contraseña de aplicación, no la de tu cuenta.
- **Dos servidores:** créala solo en uno, o recibirás el aviso dos veces.

## 🔄 Cuándo se actualiza

Una vez al mes, o cuando pulses ⟳ en la tarjeta. Entre dos consultas manuales deben pasar 15 minutos.

| Situación | Qué hace |
|---|---|
| Quedan facturas por descargar | Sigue al día siguiente, 12 cada vez |
| Falla algún apartado | Reintenta los días siguientes. Tras 3 intentos sin avanzar, espera al mes siguiente |
| Naturgy no responde | Reintenta cada 3 horas y mantiene los últimos datos durante 7 días |
| Naturgy rechaza la contraseña | Deja de intentarlo y Home Assistant te pide la nueva |

## 📁 Facturas en PDF

Se ordenan por vivienda, año de emisión y servicio:

```text
/config/naturgy_facturas/
├── naturgy_energia.db
└── <vivienda>/
    ├── 2025/
    │   └── luz/2025-12_<factura>.pdf
    └── 2026/
        ├── gas/2026-10_<factura>.pdf
        └── luz/2026-11_<factura>.pdf
```

- Si cambias el nombre de una vivienda, sus facturas pasan a la carpeta nueva en la siguiente lectura.
- No se comprimen: el PDF ya viene comprimido y solo se ganaría cerca de un 15 %. Cada una ocupa unos 200 KB.

## 🗄️ Base de datos

`/config/naturgy_facturas/naturgy_energia.db`, en formato SQLite.

| Tabla | Contenido |
|---|---|
| `viviendas` | Nombre, dirección y contratos |
| `facturas` | Fecha, importe y desglose leído del PDF |
| `consumo` | kWh de cada mes y, si Naturgy los envía, punta, llano y valle |
| `movimientos` | Abonos y descuentos del monedero |
| `saldos` | Saldo del monedero en cada lectura |

- Lo que Naturgy deja de mostrar **se conserva** y sigue en la tarjeta.
- Si borras la integración, los PDF y la base de datos se quedan. Al añadirla de nuevo con la misma cuenta, se recupera el histórico.
- Si el archivo está dañado, no se escribe encima: la tarjeta avisa del fallo.

Ejemplo, con el total facturado por vivienda y año:

```sql
SELECT v.nombre, substr(f.fecha, 1, 4) AS anio, round(sum(f.importe), 2) AS total
FROM facturas f JOIN viviendas v ON v.id = f.vivienda AND v.cuenta = f.cuenta
GROUP BY v.nombre, anio ORDER BY v.nombre, anio;
```

> [!IMPORTANT]
> La base de datos y los PDF entran en las copias de seguridad de Home Assistant. Configúralas como se explica en [Copias de seguridad](#-copias-de-seguridad).

## 📊 Sensores

**De cada contrato** (luz y gas)

| Sensor | Contenido |
|---|---|
| Última factura | Importe. Sus atributos llevan la lista de facturas |
| Facturado este año | Suma por fecha de emisión |
| Consumo del último mes | kWh. Sus atributos llevan todos los meses |
| Fin del contrato | Fecha y, como atributo, el CUPS |

**De cada vivienda**

| Sensor | Contenido |
|---|---|
| Descontado del monedero | Total y de este año |
| Excedentes vertidos este año | kWh |
| Valoración, Compensación y Cargado en el monedero este año | € |
| Ahorro por excedentes con impuestos este año | € |
| Mantenimiento de la caldera con IVA este año | € |

Los de excedentes y caldera solo aparecen si alguna factura trae esas líneas.

**De la cuenta:** saldo del monedero; total abonado, descontado y caducado; última lectura, y el botón **Actualizar ahora**.

## 🧮 Cómo se calcula

### Excedentes

`Valoración excedentes` = `Compensación Excedentes` + `Importe a cargar en la Batería Virtual`

- La **compensación** se resta antes del impuesto eléctrico y del IVA, así que ahorra algo más de lo que pone la factura.
- El **monedero** se descuenta al final: 1 € es 1 €.
- Lo aportado se cuenta una sola vez. Gastar después el monedero no suma de nuevo.

### Amortización

Los datos se ponen en **Dispositivos y servicios → Naturgy → Configurar → Amortización de las placas**. Todos son opcionales.

| Dato | Qué poner |
|---|---|
| **Coste de la instalación** | El total pagado, con IVA y sin restar ayudas |
| **Fecha de puesta en marcha** | Sirve para calcular tu autoconsumo medio |
| **Sensor de autoconsumo** | kWh solares consumidos en casa **desde el principio**, no los de hoy |
| **Ayuda pública** | Del Estado o de tu comunidad, y si está solicitada o cobrada |
| **Deducción en la renta** | El total que te devuelve Hacienda, sumando todos los años |
| **IBI** | Cuota anual sin bonificar, porcentaje, años concedidos y primer año |

| Resultado | Cálculo |
|---|---|
| **Por recuperar** | Coste − ayuda cobrada − deducción en la renta |
| **Ahorro por excedentes** | Compensación con impuestos + lo cargado en el monedero |
| **Ahorro por autoconsumo** | kWh de tu sensor × precio medio con impuestos de las 12 últimas facturas |
| **Ahorro en el IBI** | Cuota × porcentaje, por cada año bonificado ya empezado |
| **Se amortiza hacia** | Según el ahorro de las 12 últimas facturas, tu autoconsumo medio y el IBI que falta por descontar |

Una ayuda **solicitada** se muestra como aviso y no se descuenta hasta que la marques como cobrada.

Es una estimación. Los excedentes se cuentan desde la primera factura leída, y la fecha solo aparece con 12 facturas leídas o más.

#### Bonificación del IBI

La fija cada ayuntamiento y cambia con los años: consulta la ordenanza del tuyo. Como ejemplo, la de [Zaragoza para 2026](https://www.zaragoza.es/contenidos/normativa/ordenanzas-fiscales/2026/ord-2-2026.pdf) (artículo 18):

- **50 %** de la cuota íntegra durante los **5 años** siguientes al de terminar la instalación.
- Cada año, como máximo el 20 % del coste de ejecución material de la instalación.
- Hay que pedirla, y cuenta desde el año siguiente a la solicitud por los que resten hasta los 5. Cada año de retraso es uno que se pierde.
- No se concede si la instalación era obligatoria por normativa.

Si el tope de tu ordenanza te afecta, pon el porcentaje que realmente te descuenten.

### Servicios

Es la cuota de mantenimiento de la caldera. En la factura viene sin IVA; la tarjeta la muestra con IVA.

## ⚡ Solar

Se configura en **Naturgy → Configurar → Energía solar en directo**. Todos los campos son opcionales.

| Para ver | Elige |
|---|---|
| El esquema de **Ahora** | Las potencias (W o kW) de las placas y de la red |
| Los totales de **Hoy** y las gráficas por horas | Los contadores en kWh: producido, tomado de la red y exportado |
| La **batería virtual** del periodo sin facturar | Los contadores de tomado de la red y de exportado |
| El **coche** | Potencia, contador o estado del cargador |
| La **otra vivienda** | Su potencia y su contador. Sin ellos, sale el último mes de Naturgy |
| La parte limpia de la red | Un sensor con el % de energía fósil, como el de Electricity Maps |

- **Signo de la red:** debe ser positivo al consumir. Si ves «exportando» de noche, activa **Invertir**.
- **Los contadores** deben servir para el panel de Energía. Se leen de las estadísticas de Home Assistant cada 5 minutos, y solo hay datos desde que existe el sensor.
- **La potencia** se actualiza cada 5 segundos como mucho. Si tu integración lee la nube, como FusionSolar, irá al ritmo de esa integración.
- **Vivienda con placas:** la que tiene excedentes en sus facturas.

### Batería virtual

| Dato | Cálculo |
|---|---|
| **Según tus facturas** | En cada factura, kWh exportados menos kWh consumidos. Si se consumió más, cuenta cero |
| **Se está acumulando** | Lo mismo, con tus contadores, desde el día siguiente a la última factura |
| **Acumulado en kWh** | La suma de los dos. No resta lo que ya has gastado del monedero |
| **Saldo real en Naturgy** | El del monedero, en la última lectura |
| **Se cargaría ahora** | Exportado × precio de excedentes − tomado de la red × precio del kWh, con los precios de la última factura y antes de impuestos |

**Por qué no coinciden los kWh y los euros.** Naturgy compensa en euros. Ejemplo con precios inventados: exportas 300 kWh a 0,06 € (18 €) y consumes 150 kWh a 0,15 € (22,50 €). Sobran 150 kWh, pero la factura no carga nada.

Crea tres sensores que puedes usar en tus automatizaciones: producción solar ahora, batería virtual estimada (kWh) y saldo previsto (€).

## 🔒 Seguridad

- La integración solo lee: no cambia nada en tu contrato.
- La contraseña se envía únicamente a `api.naturgy.com` y se guarda **cifrada**.
- La clave está en otro archivo del mismo servidor, porque la integración tiene que entrar sola. Evita que la contraseña quede a la vista, pero **no protege** frente a quien tenga acceso a todo el servidor o a una copia completa sin cifrar. Cifra las copias de seguridad.
- El DNI, las facturas y la base de datos no se cifran.
- Los PDF solo se abren con la sesión iniciada. Cualquier usuario de tu Home Assistant puede ver los de la tarjeta.
- La tarjeta y los avisos muestran el CUPS: tápalo si compartes una captura.

### 💾 Copias de seguridad

Mientras Home Assistant hace la copia, la integración no escribe en la base de datos. Lo que estuviera leyendo se guarda al terminar.

Cada día, y después de cada copia, comprueba la copia **automática** y avisa en **Ajustes → Reparaciones**:

| Aviso | Qué falta |
|---|---|
| **No tienen copia de seguridad** | Activarla en **Ajustes → Sistema → Copias de seguridad** |
| **No está cifrada** | Activar el cifrado, también en cada ubicación de fuera del servidor |
| **Está solo en este servidor** | Añadir otra ubicación: un disco de red o la nube |

- Solo avisa: no cambia tu configuración. Si lo tienes así a propósito, puedes ignorar el aviso.
- Guarda la clave de cifrado fuera del servidor. Sin ella no se puede restaurar.
- Las copias que hagas con otro programa no se comprueban.

**Para recuperar los datos**, restaura la copia con los ajustes de Home Assistant incluidos. Vuelven las facturas, el histórico y la contraseña, que se sigue descifrando porque su clave va en la copia.

## 🛠️ Problemas frecuentes

| Qué ves | Qué hacer |
|---|---|
| **No sale nada en el registro** | Es normal: solo se anotan avisos y errores. Busca `naturgy` |
| **«Quedan X facturas por descargar»** | Espera, o pulsa ⟳ cada 15 minutos. Hasta entonces, los totales de excedentes, mantenimiento y amortización están incompletos |
| **La hora de «Última lectura» no cambia** | Puede tardar unos minutos. Si sigue igual, busca en el registro «Sin actualizar» |
| **Una vivienda tiene los datos de la otra** | Los nombres están cruzados. Compara el CUPS y corrígelos en **Configurar** |
| **La tarjeta no aparece o no cambia tras actualizar** | Reinicia Home Assistant y recarga la página con `Ctrl + F5` |
| **«Espera 15 minutos entre consultas»** | Es un límite para que Naturgy no bloquee la cuenta |
| **«Naturgy ha bloqueado la petición»** | Espera una hora antes de repetir. Si usas la misma cuenta en dos Home Assistant, instala [Ha-Naturgy Red](https://github.com/DIAZGZA/Ha-Naturgy-Red) |

### Pedir ayuda

Abre una [incidencia](https://github.com/DIAZGZA/Ha-Naturgy/issues) y adjunta el archivo de **Naturgy Energía → ⋮ → Descargar diagnósticos**. No incluye DNI, direcciones, CUPS, contratos ni importes, pero sí la lista de integraciones personalizadas que tienes instaladas.

No publiques facturas, capturas con el CUPS ni la contraseña.
