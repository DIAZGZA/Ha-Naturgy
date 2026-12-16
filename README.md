# ⚡ Ha-Naturgy

Integración **no oficial** para Home Assistant que lee tu Área de Clientes de Naturgy: facturas de luz y gas, consumo y saldo de la batería virtual (monedero), con una o varias viviendas.

> [!WARNING]
> Versión de prueba. Naturgy no publica esta API: puede cambiar o dejar de funcionar sin aviso. Este proyecto no tiene relación con Naturgy.

## 📊 Qué crea

| Dispositivo | Datos |
|---|---|
| 🏠 Cada vivienda | Última factura, total facturado este año y consumo del último mes, de luz y de gas. Descontado del monedero, este año y en total |
| ☀️ Vivienda con placas | Excedentes vertidos, su valoración, la parte compensada en la factura y la cargada en el monedero, este año |
| 🔧 Vivienda con caldera | Cuota de mantenimiento («Servicios»), separada de la energía |
| 💶 Cuenta | Saldo del monedero; total abonado, descontado y caducado; última lectura; botón **Actualizar ahora** |

Las facturas, los meses de consumo y los movimientos del monedero van como atributos, para usarlos en tablas y gráficas.

## 🚀 Instalación

### Con HACS
1. HACS → ⋮ → **Repositorios personalizados**.
2. Añade `https://github.com/DIAZGZA/Ha-Naturgy`, tipo **Integración**.
3. Descarga **Naturgy Energía** y reinicia Home Assistant.

### A mano
Copia `custom_components/naturgy_energia` en la carpeta `custom_components` de tu configuración y reinicia.

### Configuración
**Ajustes → Dispositivos y servicios → Añadir integración → Naturgy Energía**. Escribe el DNI con la letra y la contraseña de la web.

Después, marca **qué viviendas guardan sus facturas en ese servidor**.

### 🏠🏡 Un servidor en cada casa

Instálala en los dos con la misma cuenta y marca en cada uno solo su vivienda:

| Servidor | Guarda | Muestra |
|---|---|---|
| Casa 1 | Facturas de la casa 1 | Datos de las dos casas y el monedero |
| Casa 2 | Facturas de la casa 2 | Datos de las dos casas y el monedero |

```text
/config/naturgy_facturas/
└── <vivienda>/
    ├── luz/2026-11_<factura>.pdf
    └── gas/2026-10_<factura>.pdf
```

### ☀️ Cómo se leen los excedentes

El desglose sale del PDF de cada factura:

`Valoración excedentes` = `Compensación Excedentes` + `Importe a cargar en la Batería Virtual`

Lo aportado se cuenta una sola vez. Gastar después el monedero no es un ahorro nuevo: es usar lo ya aportado.

En cada lectura se leen hasta 12 facturas nuevas, así que el histórico se completa en varios días.

## 🔄 Cuándo se actualiza

Una vez al día. Si Naturgy falla, se mantienen los últimos datos durante 7 días y se reintenta cada 3 horas. Si rechaza la contraseña, Home Assistant te pide la nueva.

## 🔒 Tus datos

- La integración solo lee: no cambia nada en tu contrato.
- La contraseña se envía únicamente a `api.naturgy.com`. Home Assistant la guarda sin cifrar en su configuración, como la del resto de integraciones, y también va en las copias de seguridad.
- Las facturas en PDF se guardan en `naturgy_facturas`, dentro de la configuración. Las de viviendas sin marcar se leen en memoria y no se guardan.
- El archivo de **diagnóstico** no incluye DNI, direcciones, CUPS, contratos ni importes.

## 🙏 Créditos

El acceso a la API se basa en [naturgy-cli](https://github.com/Jotis86/naturgy_cli), con licencia MIT. Consulta [THIRD_PARTY.md](THIRD_PARTY.md).
