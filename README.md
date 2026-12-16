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
> **Proyecto no oficial, sin relación con Naturgy.** La marca Naturgy pertenece a su propietario. Naturgy no publica esta API: puede cambiar o dejar de funcionar sin aviso.

![Tarjeta de Ha-Naturgy, con datos inventados](docs/tarjeta.png)

<details>
<summary>Más pantallas (datos inventados)</summary>

![Vivienda con sus contratos, consumo y facturas](docs/vivienda.png)
![Amortización](docs/amortizacion.png)
![Solar](docs/solar.png)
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
| ⚡ **Solar** | En directo: placas, red, batería, coche y viviendas, y la batería virtual estimada |

## 🚀 Instalación

Necesita Home Assistant 2026.10 o posterior.

> [!TIP]
> ¿Tienes **dos Home Assistant con la misma cuenta** de Naturgy? Lee antes [qué se instala en cada uno](#-qué-se-instala-en-cada-uno).

1. Pulsa **Abrir en HACS** (arriba), añade el repositorio y descárgalo.
2. Reinicia Home Assistant.
3. Pulsa **Añadir la integración**. Escribe el DNI con la letra y la contraseña de la web de Naturgy.
4. Marca qué viviendas guardan sus facturas en ese servidor y **ponles el nombre que quieras**. Arriba verás la dirección de cada número.

<details>
<summary>Instalación a mano</summary>

Copia `custom_components/naturgy_energia` en la carpeta `custom_components` de tu configuración y reinicia.
</details>

## 🎴 La tarjeta

Se carga sola con la integración: no hay que añadir recursos. En tu panel, **Editar → Añadir tarjeta → Ha-Naturgy**.

Encuentra tus viviendas sin configurar nada.

**¿Sale en media página?** En una vista de secciones, la tarjeta solo ocupa una columna. Para que use todo el ancho, pon el **tipo de vista** en **Panel (una sola tarjeta)**. En YAML:

```yaml
views:
  - type: panel
    title: Naturgy
    path: naturgy
    cards:
      - type: custom:ha-naturgy-card
```

El selector de año filtra por la **fecha de emisión** de la factura. El botón 📄 de cada fila abre el PDF guardado.

## 📈 Amortización de las placas

En **Dispositivos y servicios → Naturgy → Configurar → Amortización de las placas** indicas lo que quieras de esta lista:

- 💶 **Coste** de la instalación, fecha y sensor de autoconsumo.
- 🏛️ **Ayuda pública** del Estado o de tu comunidad: solicitada o cobrada.
- 🧾 **Deducción en la renta**.
- 🏠 **Bonificación del IBI**: cuota, porcentaje, años y primer año. Depende de cada ayuntamiento.

Las ayudas cobradas se restan del coste. El ahorro del IBI se suma cada año. [Cómo se calcula](DOCS.md#amortización).

## ⚡ Solar, en directo

La pestaña **Solar** muestra lo que pasa ahora y lo que llevas hoy: producción, consumo de cada vivienda, energía del sol y de la red, excedentes, batería y cargador del coche.

En **Dispositivos y servicios → Naturgy → Configurar → Energía solar en directo**, elige los sensores de tu inversor. Sirven los de **cualquier integración** (Huawei, FusionSolar, Shelly…). Si usas el panel de Energía de Home Assistant, ya aparecen los suyos. Rellena solo lo que tengas.

La **batería virtual** suma lo acumulado en tus facturas y lo que exportas desde la última:

- **En kWh:** lo exportado menos lo tomado de la red.
- **En euros:** como lo hace la factura. El kWh exportado vale menos que el consumido, así que puede cargar menos de lo que sugieren los kWh.

[Cómo se calcula](DOCS.md#-solar).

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

## 🏠🏡 ¿Dos Home Assistant con la misma cuenta?

> [!IMPORTANT]
> **Conecta solo uno a Naturgy, para no saturar su API.** Si los dos consultan `api.naturgy.com` con el mismo usuario y contraseña, el segundo puede recibir este error:
>
> **«Naturgy ha bloqueado la petición. Espera una hora antes de repetir»**

[**Ha-Naturgy Red**](https://github.com/DIAZGZA/Ha-Naturgy-Red) lo evita: el **servidor** lee Naturgy y envía los datos y las facturas, cifrados, al **cliente**. El cliente nunca se conecta a Naturgy ni conoce tu DNI o tu contraseña.

```text
              🏠 Servidor                                🏡 Cliente
Naturgy ◄──── Ha-Naturgy + Ha-Naturgy Red  ◄──────────── Ha-Naturgy Red
              (modo Enviar)                 cifrado      (modo Recibir)
```

### 🤔 ¿Cuándo lo necesito?

| Tu caso | ¿Ha-Naturgy Red? |
|---|---|
| Un solo Home Assistant, con una o varias viviendas | ❌ No. Basta con Ha-Naturgy |
| Dos Home Assistant con la **misma** cuenta de Naturgy | ✅ Sí, en los dos |
| Dos Home Assistant con cuentas **distintas** | ❌ No. Instala Ha-Naturgy en cada uno |

### 📦 Qué se instala en cada uno

| Repositorio | 🏠 Servidor | 🏡 Cliente | Abrir en HACS |
|---|:---:|:---:|---|
| **Ha-Naturgy** | ✅ | ❌ **No** | <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=DIAZGZA&repository=Ha-Naturgy&category=integration"><img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Abrir Ha-Naturgy en HACS"></a> |
| **Ha-Naturgy Red** | ✅ | ✅ | <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=DIAZGZA&repository=Ha-Naturgy-Red&category=integration"><img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Abrir Ha-Naturgy Red en HACS"></a> |

Los botones abren el Home Assistant que tengas guardado en [My Home Assistant](https://my.home-assistant.io). Comprueba que sea el correcto antes de descargar. Si no, en **HACS → ⋮ → Repositorios personalizados**, añade la dirección del repositorio como **Integración**.

### 1️⃣ En el servidor

1. Instala y configura **Ha-Naturgy** ([pasos](#-instalación)). En **Configurar → Viviendas**, marca **todas las viviendas**, también la del cliente: solo se envían los PDF guardados aquí.
2. Si tienes placas, rellena **Configurar → Amortización de las placas**. Solo se hace aquí.
3. Descarga **Ha-Naturgy Red** desde HACS y reinicia.
4. Añade **Naturgy Red** y elige **Enviar**.
5. Copia el **código de enlace** y la **dirección**, y pulsa **Enviar**.

<a href="https://my.home-assistant.io/redirect/config_flow_start/?domain=naturgy_red"><img src="https://my.home-assistant.io/badges/config_flow_start.svg" alt="Añadir Naturgy Red"></a>

### 2️⃣ En el cliente

1. Si tenía Ha-Naturgy, **elimina esa integración**. Sus facturas se conservan.
2. Descarga **solo Ha-Naturgy Red** desde HACS y reinicia.
3. Añade **Naturgy Red** y elige **Recibir**.
4. Elige cómo llega al servidor: **Nabu Casa**, **dominio propio** (con su puerto) o **VPN**.
5. Pega la dirección y el código, marca su vivienda y ponle nombre.
6. En tu panel, **Editar → Añadir tarjeta → Ha-Naturgy Red**.

Los datos de **amortización** y los de la pestaña **Solar** llegan solos del servidor: no hay que volver a escribirlos.

<a href="https://my.home-assistant.io/redirect/config_flow_start/?domain=naturgy_red"><img src="https://my.home-assistant.io/badges/config_flow_start.svg" alt="Añadir Naturgy Red"></a>

> [!CAUTION]
> El código de enlace da acceso a **todos** tus datos de Naturgy. No lo compartas ni lo publiques.

Conexiones, seguridad y problemas frecuentes, en la [página de Ha-Naturgy Red](https://github.com/DIAZGZA/Ha-Naturgy-Red).

## 🗄️ Dónde se guarda todo

En `/config/naturgy_facturas/`, dentro de tu servidor:

- 📁 **Facturas en PDF**, por vivienda, año de emisión y servicio.
- 🗄️ **Base de datos** con facturas, consumo y monedero. Conserva lo que Naturgy deja de mostrar.

## 🔄 Cuándo se actualiza

**Una vez al mes**, o al pulsar ⟳ en la tarjeta. Puedes cambiarlo a semanal o diario. El histórico se descarga los primeros días, 12 facturas cada vez.

## 🔒 Seguridad

- **Solo lee:** no cambia nada en tu contrato.
- **Contraseña cifrada**, que se envía únicamente a `api.naturgy.com`. La clave está en el mismo servidor: [qué protege y qué no](DOCS.md#-seguridad).
- **Facturas privadas:** los PDF solo se abren con la sesión iniciada en Home Assistant.
- **Diagnóstico sin datos personales:** no incluye DNI, direcciones, CUPS ni importes.
- La tarjeta muestra el CUPS. Tápalo si compartes una captura.

### 💾 Copias de seguridad

Las facturas y la base de datos entran en las copias de Home Assistant. Durante la copia no se escribe en la base de datos, para que se guarde entera.

Configúralas en **Ajustes → Sistema → Copias de seguridad**:

1. Activa la copia **automática**.
2. Guarda alguna **fuera del servidor**: un disco de red o la nube.
3. Déjala **cifrada**. La copia lleva tus facturas, tu DNI y la clave de la contraseña.
4. Guarda la **clave de cifrado** en otro sitio. Sin ella no podrás restaurar.

Si falta alguno de los tres primeros puntos, te avisa en **Ajustes → Reparaciones**.

## 📚 Más información

- 📘 [**Guía completa**](DOCS.md): opciones, sensores, cálculos y problemas frecuentes.
- 📝 [**Historial de cambios**](CHANGELOG.md)

## 🙏 Créditos

El acceso a la API se basa en [naturgy-cli](https://github.com/Jotis86/naturgy_cli), de Jotis86, con licencia MIT. Consulta [THIRD_PARTY.md](THIRD_PARTY.md).

## ⚖️ Licencia

[MIT](LICENSE). La marca Naturgy no está incluida: pertenece a su propietario.
