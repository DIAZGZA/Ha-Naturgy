# Historial de cambios

## Aviso de fin de contrato · 16/12/2026

Cambia solo el plano (*blueprint*), no la integración. Para recibirlo: **Ajustes → Automatizaciones y escenas → Planos → ⋮ → Volver a importar**.

- 📱 Aviso en el móvil, 💬 por WhatsApp y ✉️ por correo, cada uno con su interruptor.
- Mensaje de prueba con **⋮ → Ejecutar acciones**.
- Si un canal falla, los demás avisan igual.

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
