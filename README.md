<p align="center">
  <img src="custom_components/naturgy_energia/brand/logo@2x.png" alt="Ha-Naturgy" width="520">
</p>

<h1 align="center">⚡ Ha-Naturgy</h1>

<p align="center">
  Tus facturas de luz y gas, tu consumo y tu batería virtual de Naturgy, en Home Assistant.<br>
  Para una o varias viviendas, con las facturas guardadas en tu propio servidor.
</p>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=DIAZGZA&repository=Ha-Naturgy&category=integration"><img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Abrir en HACS"></a>
  <a href="https://my.home-assistant.io/redirect/config_flow_start/?domain=naturgy_energia"><img src="https://my.home-assistant.io/badges/config_flow_start.svg" alt="Añadir la integración"></a>
</p>

> [!WARNING]
> **Proyecto no oficial, sin relación con Naturgy.** El nombre y el logotipo pertenecen a su propietario. Naturgy no publica esta API: puede cambiar o dejar de funcionar sin aviso.

![Tarjeta de Ha-Naturgy, con datos inventados](docs/tarjeta.png)

<details>
<summary>Más pantallas (datos inventados)</summary>

![Vivienda con sus contratos, consumo y facturas](docs/vivienda.png)
![Amortización](docs/amortizacion.png)
</details>

## 📊 Qué muestra

| | Datos |
|---|---|
| 🏠 **Cada vivienda** | Facturas, consumo mensual de luz y gas, y lo pagado con el monedero |
| 📄 **Cada contrato** | CUPS y fecha de fin, con aviso cuando quedan 60 días o menos |
| ☀️ **Con placas** | Excedentes vertidos, su valoración, la parte compensada y la cargada en el monedero |
| 🔧 **Con caldera** | Cuota de mantenimiento («Servicios»), separada de la energía |
| 🐷 **Monedero** | Saldo, total abonado, descontado y caducado, y movimientos |
| 📈 **Amortización** | Cuánto has recuperado de la instalación y cuándo se paga |

## 🚀 Instalación

Necesita Home Assistant 2026.10 o posterior.

1. Pulsa **Abrir en HACS** (arriba), añade el repositorio y descárgalo.
2. Reinicia Home Assistant.
3. Pulsa **Añadir la integración**. Escribe el DNI con la letra y la contraseña de la web de Naturgy.
4. Marca qué viviendas guardan sus facturas en ese servidor y ponles un nombre corto.

<details>
<summary>Instalación a mano</summary>

Copia `custom_components/naturgy_energia` en la carpeta `custom_components` de tu configuración y reinicia.
</details>

## 🎴 La tarjeta

Se carga sola con la integración: no hay que añadir recursos. En tu panel, **Editar → Añadir tarjeta → Ha-Naturgy**.

Encuentra tus viviendas sin configurar nada. Para ver la amortización, edítala y rellena:

```yaml
type: custom:ha-naturgy-card
coste: 6500                # € de la instalación, sin las ayudas
fecha_inicio: "2025-07-01" # puesta en marcha
autoconsumo: sensor.xxx    # kWh solares consumidos en casa desde el inicio
```

El selector de año filtra por la **fecha de emisión** de la factura. El botón 📄 de cada fila abre el PDF guardado.

## 🔔 Aviso de fin de contrato

Avisa **dos meses antes** de que termine cada contrato, una sola vez. Vigila solo todos tus contratos.

Siempre sale en Home Assistant y, además, en los canales que actives con su interruptor:

| Canal | Qué necesita |
|---|---|
| 📱 **Móvil (push)** | La aplicación de Home Assistant en el teléfono |
| 💬 **WhatsApp** | La integración [WhatsApp de FaserF](https://github.com/FaserF/ha-whatsapp) conectada |
| ✉️ **Correo** | La integración **SMTP** de Home Assistant, con la dirección añadida como destinatario |

<a href="https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FDIAZGZA%2FHa-Naturgy%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fha_naturgy%2Faviso_fin_contrato.yaml"><img src="https://my.home-assistant.io/badges/blueprint_import.svg" alt="Importar la automatización"></a>

1. Pulsa el botón e importa el plano (*blueprint*).
2. Pulsa **Crear automatización**, activa los canales que quieras y guarda.
3. Para probarla, elige **⋮ → Ejecutar acciones**: llega un mensaje de prueba por cada canal.

Si ya la tenías, actualízala en **Ajustes → Automatizaciones y escenas → Planos → ⋮ → Volver a importar**.

Si tienes dos servidores con la misma cuenta, créala solo en uno para no recibir el aviso dos veces.

## 📁 Dónde se guardan las facturas

Por vivienda, año de emisión y servicio:

```text
/config/naturgy_facturas/
└── <vivienda>/
    ├── 2025/
    │   └── luz/2025-12_<factura>.pdf
    └── 2026/
        ├── gas/2026-10_<factura>.pdf
        └── luz/2026-11_<factura>.pdf
```

En cada lectura se descargan hasta 12 facturas. Si hay más, sigue un día después hasta completar el histórico. Si cambias el nombre de una vivienda en **Configurar**, sus facturas pasan a la carpeta nueva en la siguiente lectura.

### 🏠🏡 Un servidor en cada casa

Instálala en los dos con la misma cuenta y marca en cada uno solo su vivienda. Cada servidor guarda sus facturas, y los dos muestran los datos de ambas casas y del monedero.

## 🗄️ Base de datos

Todo lo leído se guarda en `/config/naturgy_facturas/naturgy_energia.db` (SQLite): facturas con su desglose, consumo mensual, viviendas, movimientos y saldo del monedero.

- Lo que Naturgy deja de mostrar **se conserva** y sigue en la tarjeta.
- Si borras la integración, los PDF y la base de datos se quedan. Al añadirla de nuevo con la misma cuenta, se recupera el histórico.
- Está dentro de `/config`, así que entra en las copias de seguridad de Home Assistant. **Actívalas**: son lo que te protege si falla el disco.

## ☀️ Cómo se cuentan los excedentes

`Valoración excedentes` = `Compensación Excedentes` + `Importe a cargar en la Batería Virtual`

- La **compensación** se resta antes del impuesto eléctrico y del IVA, así que ahorra algo más de lo que pone la factura. La amortización lo tiene en cuenta.
- El **monedero** se descuenta al final: 1 € es 1 €.
- Lo aportado se cuenta una sola vez. Gastar después el monedero no suma de nuevo.

## 🔄 Cuándo se actualiza

**Una vez al mes** (cada 30 días), o cuando pulses el botón de la tarjeta. En **Configurar** puedes cambiarlo a semanal o diario.

- Si quedan facturas por descargar o falla algún dato, lo intenta también los días siguientes. Tras 3 intentos sin avanzar, espera al mes siguiente.
- Si Naturgy no responde, reintenta cada 3 horas y mantiene los últimos datos durante 7 días.
- Si rechaza la contraseña, Home Assistant te pide la nueva.

## 🔒 Tus datos

- La integración solo lee: no cambia nada en tu contrato.
- La contraseña se envía únicamente a `api.naturgy.com` y se guarda **cifrada**.
- La clave para descifrarla está en otro archivo del mismo servidor, porque la integración tiene que entrar sola. Evita que la contraseña quede a la vista, pero no protege frente a quien tenga acceso a todo el servidor o a una copia completa sin cifrar. Activa el cifrado de las copias de seguridad.
- Si actualizas desde la 0.2, las copias de seguridad antiguas aún llevan la contraseña sin cifrar.
- El DNI, las facturas y la base de datos no se cifran.
- El CUPS y la fecha de fin de contrato se ven en la tarjeta: tenlo en cuenta si compartes una captura.
- Los PDF solo se abren con la sesión iniciada. Cualquier usuario de tu Home Assistant puede ver los de la tarjeta.
- El archivo de **diagnóstico** no incluye DNI, direcciones, CUPS, contratos ni importes.

## 🙏 Créditos

El acceso a la API se basa en [naturgy-cli](https://github.com/Jotis86/naturgy_cli), de Jotis86, con licencia MIT. Consulta [THIRD_PARTY.md](THIRD_PARTY.md).
