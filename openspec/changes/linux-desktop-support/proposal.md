## Why

El [issue #9](https://github.com/ipeidro-source/youtube-smart-downloader/issues/9) plantea soporte oficial Linux y macOS. Se propone concretar primero Ubuntu 24.04 LTS de escritorio y posponer la descarga exclusiva de audio y macOS. El objetivo es que un usuario pueda arrancar desde una instalación limpia, preparar las herramientas necesarias y completar el mismo flujo de adquisición que en Windows.

## What Changes

- Incorporar Ubuntu 24.04 LTS de escritorio x86-64 como primer objetivo Linux, sujeto a aprobación y validación nativa.
- Mostrar herramientas ausentes, incompatibles o utilizables, ofrecer mantenimiento consentido según su procedencia y permitir comprobación posterior sin reiniciar cuando las rutas se puedan resolver.
- Adaptar preferencias, caché, interacción de escritorio, cancelación y distribución a Ubuntu, compartiendo el flujo existente.
- Añadir evidencia de Linux al control de CI y producir un artefacto Ubuntu independiente.

## Capabilities

### New Capabilities

Ninguna. La distribución y el arranque se incorporan a la interfaz de escritorio existente.

### Modified Capabilities

- `desktop-interface` incorpora Ubuntu, sus rutas de preferencias y el arranque desde una distribución verificable.
- `tool-management` extiende resolución, compatibilidad y mantenimiento a Ubuntu.
- `download-execution` explicita la terminación de descendientes durante cancelación.
- `output-management` define el resultado si el destino no permite publicación segura.

## Impact

Afecta a GUI, detección y mantenimiento de herramientas, invocación externa, persistencia, build y CI. Los deltas dejan vigentes los contratos de adquisición, selección de pistas, contenedores, fuentes, fragmentos y formatos. El diseño documenta la auditoría, la secuencia de PR y las decisiones pendientes.

## Out of Scope

Implementación macOS, otras distribuciones y arquitecturas, WSLg como plataforma oficialmente validada, descarga exclusiva de audio, transcodificación general y publicación de releases durante esta propuesta. Se propone concretar Linux en un issue hijo de #9 y abrir el Change de macOS tras revisar la experiencia Linux. El issue padre conserva el seguimiento multiplataforma.

## Constraints

Mantener Python 3.11+, CustomTkinter/Tkinter, yt-dlp, FFmpeg/ffprobe, Deno, setuptools/pip, PyInstaller y CI existentes. Preservar el comportamiento de Windows, incluido winget, su ejecutable, su ZIP y sus gates. Los paquetes del sistema solo cambian mediante consentimiento explícito y autenticación del sistema, con una operación acotada. Mantener el WSL de referencia sin FFmpeg/ffprobe ni Deno de sistema durante el diseño.

## Acceptance Criteria

- En Ubuntu nativo limpio, el artefacto arranca como usuario normal e informa individualmente de las herramientas ausentes. Rechazar la instalación mantiene la ventana disponible, el arranque de descargas bloqueado y el sistema intacto.
- Una instalación confirmada y verificada permite volver a comprobar la disponibilidad. Una operación interrumpida o con verificación fallida conserva la versión funcional anterior si existe. El producto usa las mismas rutas verificadas en la comprobación, el motor y sus invocaciones indirectas.
- En Ubuntu se puede configurar e importar fuentes, seleccionar pistas, ejecutar y cancelar una adquisición representativa, recuperar trabajo compatible, validar y publicar el resultado sin sobrescribir, y volver a abrir la aplicación conservando preferencias.
- Windows conserva sus escenarios funcionales y checks del ejecutable. El artefacto Linux pasa sus controles sin modificar el contrato de publicación de Windows.

## Tests

Ejecutar validaciones locales de calidad y OpenSpec, pruebas unitarias, integración sintética, checks de GUI y artefacto Ubuntu y la matriz Windows existente. La aceptación de escritorio requiere Ubuntu nativo con sesión gráfica, además de las pruebas automatizadas. Véase [diseño](design.md).

## Definition of Done

Aprobar previamente el alcance, las fuentes y licencias de herramientas, el mecanismo de mantenimiento y el formato de distribución. Obtener resultados de CI requeridos, evidencia nativa registrada y revisión humana. Actualizar documentación distribuida y consolidar solo los deltas implementados y aceptados conforme a las gates del proyecto.
