# Historial de cambios

## 0.5.1 · 16/12/2026

- **Corregido:** si el cargador da su estado como un número, la pestaña Solar ya no dice «Conectado» sin saberlo.

## 0.5.0 · 16/12/2026

- **Nuevo:** pestaña **Solar** con la producción, la red, la batería, el cargador del coche y el consumo de las viviendas, en directo y por horas.
- **Nuevo:** los sensores se eligen en **Configurar → Energía solar en directo**, de cualquier integración. Si usas el panel de Energía, ya aparecen los suyos.
- **Nuevo:** batería virtual estimada en kWh y en euros, con tus facturas y lo que exportas desde la última.
- **Nuevo:** tres sensores: producción solar ahora, batería virtual estimada y saldo previsto.

## 0.4.3 · 16/12/2026

- **Corregido:** en el móvil o con la tarjeta estrecha, la pestaña **Amortización** quedaba escondida. Ahora las pestañas que no caben pasan a otra línea.
- **Documentación:** cómo mostrar la tarjeta en todo el ancho de la página.

## 0.4.2 · 16/12/2026

- **Nuevo:** licencia MIT.
- **Nuevo:** comprobaciones automáticas de HACS y de Home Assistant.
- **Cambio:** la integración indica su país (España) y su categoría (energía).

## 0.4.1 · 16/12/2026

- **Cambio:** icono y logotipo propios, en lugar de los de Naturgy.

## 0.4.0 · 16/12/2026

- **Nuevo:** los datos de las placas se ponen al configurar la integración, en **Configurar → Amortización de las placas**.
- **Nuevo:** la amortización descuenta la ayuda pública cobrada y la deducción en la renta, y suma cada año la bonificación del IBI.
- **Nuevo:** una ayuda solicitada y sin cobrar se muestra, pero no se descuenta todavía.
- **Cambio:** la tarjeta ya no pide el coste en su editor. Si lo tenías puesto ahí, sigue valiendo hasta que rellenes la pantalla nueva.

## 0.3.3 · 16/12/2026

- **Nuevo:** aviso en **Reparaciones** si las copias de seguridad automáticas están apagadas, sin cifrar o solo en el propio servidor.
- **Nuevo:** la base de datos no se modifica mientras se hace una copia de seguridad, para que se copie entera.
- **Nuevo:** HACS muestra el número de versión y las novedades, en vez de un código como `1b75598`.
- **Nuevo:** aviso de fin de contrato por móvil, WhatsApp y correo, cada uno con su interruptor y con mensaje de prueba.

> El aviso de fin de contrato es un plano y se actualiza aparte: **Ajustes → Automatizaciones y escenas → Planos → ⋮ → Volver a importar**.

## 0.3.2 · 16/12/2026

- **Nuevo:** al poner los nombres se ve la dirección y los servicios de cada vivienda, para no cruzarlos.
- **Nuevo:** al cambiar el nombre de una vivienda, sus PDF pasan a la carpeta nueva sin descargarse otra vez.

## 0.3.1 · 16/12/2026

- **Nuevo:** la tarjeta avisa de cuántas facturas quedan por descargar.
- **Nuevo:** consumo por periodos (punta, llano y valle) en la base de datos, si Naturgy lo envía.
- **Corregido:** al actualizar desde la 0.2.0, las facturas que faltaban no se descargaban hasta el mes siguiente.
- **Corregido:** las anulaciones del monedero se sumaban como un gasto más. Ahora se restan.

## 0.3.0 · 16/12/2026

- **Nuevo:** la contraseña se guarda cifrada. La de las cuentas ya configuradas se cifra sola al actualizar.
- **Nuevo:** base de datos con el histórico. Lo que Naturgy deja de mostrar se conserva.
- **Cambio:** consulta Naturgy una vez al mes en vez de una al día. Se puede elegir mensual, semanal o diaria.
- **Corregido:** una factura que no se podía descargar impedía leer las siguientes.

> Las copias de seguridad hechas con la 0.2.0 o anterior llevan la contraseña sin cifrar.

## 0.2.0 · 16/12/2026

- **Nuevo:** tarjeta para el panel, con resumen, viviendas, monedero y amortización.
- **Nuevo:** CUPS y fecha de fin de cada contrato.
- **Nuevo:** automatización que avisa dos meses antes del fin de contrato.
- **Nuevo:** nombre a elegir para cada vivienda.
- **Cambio:** las facturas se guardan en carpetas por año de emisión.

## 0.1.0 · 16/12/2026

- Primera versión: facturas en PDF, consumo, excedentes y monedero de una o varias viviendas.
