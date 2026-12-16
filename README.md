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
4. Marca qué viviendas guardan sus facturas en ese servidor y **ponles el nombre que quieras**. Arriba verás la dirección de cada número.

<details>
<summary>Instalación a mano</summary>

Copia `custom_components/naturgy_energia` en la carpeta `custom_components` de tu configuración y reinicia.
</details>

## 🎴 La tarjeta

Se carga sola con la integración: no hay que añadir recursos. En tu panel, **Editar → Añadir tarjeta → Ha-Naturgy**.

Encuentra tus viviendas sin configurar nada.

El selector de año filtra por la **fecha de emisión** de la factura. El botón 📄 de cada fila abre el PDF guardado.

## 📈 Amortización de las placas

En **Dispositivos y servicios → Naturgy → Configurar → Amortización de las placas** indicas lo que quieras de esta lista:

- 💶 **Coste** de la instalación, fecha y sensor de autoconsumo.
- 🏛️ **Ayuda pública** del Estado o de tu comunidad: solicitada o cobrada.
- 🧾 **Deducción en la renta**.
- 🏠 **Bonificación del IBI**: cuota, porcentaje, años y primer año. Depende de cada ayuntamiento.

Las ayudas cobradas se restan del coste. El ahorro del IBI se suma cada año. [Cómo se calcula](DOCS.md#amortización).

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

Instala Ha-Naturgy **solo en uno**. Si los dos se conectan con el mismo usuario, Naturgy puede bloquear al segundo: «Naturgy ha bloqueado la petición. Espera una hora antes de repetir».

Con [**Ha-Naturgy Red**](https://github.com/DIAZGZA/Ha-Naturgy-Red), el que tiene Ha-Naturgy envía los datos y las facturas al otro.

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
