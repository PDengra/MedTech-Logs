# MedTech Logs | v1.0

Electromedicina desde dentro · Capítulo 04

Prototipo local de análisis de registros técnicos con Python, SQLite y Streamlit.
No es un producto sanitario, no diagnostica averías de forma concluyente y no está validado para producción clínica. No se conecta a dispositivos médicos.

## Instalación (Windows 10/11, Python 3.11 o 3.12 recomendado)

Clona el repositorio o descarga el ZIP desde GitHub. Abre PowerShell dentro de la carpeta del proyecto.

~~~powershell
git clone https://github.com/PDengra/MedTech-Logs.git
cd MedTech-Logs
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
~~~

Si descargaste el ZIP, omite los dos primeros comandos. Si tienes Python 3.11, sustituye -3.12 por -3.11. Abre http://127.0.0.1:8501. Para detener la aplicación, pulsa Ctrl+C en la terminal.

### Linux / macOS

~~~bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run app.py
~~~

## Uso

1. Pulsa **Cargar datos de demostración** en la barra lateral.
2. Observa los indicadores, categorías y recurrencias.
3. Filtra por equipo, nivel, categoría o texto literal; cambia el umbral de recurrencia.
4. Exporta eventos o recurrencias en CSV.
5. Para importar nuevos registros, asigna un alias de equipo, selecciona uno o varios archivos y pulsa Importar archivos.

Resultado esperado con base vacía y demostración: 18 eventos, 6 errores/críticos, 6 advertencias, 6 patrones recurrentes (umbral 2). Los dos equipos son ficticios. El motor y los datos de ejemplo se han comprobado con pruebas unitarias; la interfaz requiere una instalación local de Streamlit para su validación visual y funcional.

## Formatos

Texto UTF-8 (.log, .txt) con fecha ISO, nivel y mensaje, por ejemplo:

~~~text
2026-12-01 09:02:00 [WARNING] CPU temperature high: 76 C
2026-12-01T10:03:00Z CRITICAL Power supply undervoltage detected: 10.8 V
~~~

JSON Lines (.jsonl), un objeto por línea:

~~~json
{"timestamp":"2026-12-01T10:07:00Z","level":"INFO","message":"Simulation finished"}
~~~

Niveles: DEBUG, INFO, WARNING, ERROR, CRITICAL y UNKNOWN. WARN, ERR y FATAL se normalizan. Líneas no reconocidas se conservan con nivel UNKNOWN y fecha vacía. No se infiere su gravedad. Fechas con zona se normalizan a UTC; sin zona, se conservan. Se admiten hasta 5 MiB y 50.000 líneas por archivo.

## Arquitectura

Archivos UTF-8 → parser → reglas de clasificación → SQLite → Streamlit → CSV

La categoría se asigna por la primera regla que coincide (temperatura, alimentación, comunicaciones, almacenamiento, memoria, software, sensores, otros). La recurrencia agrupa advertencias, errores y críticos por equipo, categoría y mensaje normalizado: se sustituyen números e IP por marcadores, manteniendo códigos alfanuméricos. Esto puede agrupar mensajes distintos o separar mensajes equivalentes; requiere revisión técnica. Se evita reimportar el mismo contenido SHA-256 por alias de equipo, no las líneas solapadas de archivos diferentes. No es un sistema predictivo ni de tiempo real.

## Datos y seguridad

La base local data/medtech.sqlite3 se crea automáticamente. Usa exclusivamente datos ficticios o debidamente autorizados y anonimizados; la app no anonimiza automáticamente. No subas logs de pacientes, credenciales, IP reales ni documentación interna de fabricantes. No ejecutes la aplicación en equipos clínicos ni expongas el puerto a la red. El CSV mitiga la ejecución de fórmulas al abrirlo en hojas de cálculo. La base no está cifrada. El borrado desde la app elimina las filas activas, no garantiza el borrado forense ni elimina copias o CSV exportados. No subas la carpeta data/ ni registros reales a GitHub.

## Pruebas

~~~powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
~~~

En Linux/macOS utiliza .venv/bin/python. Se comprueban formatos de texto y JSONL, rechazo de archivos inválidos, normalización, deduplicación, recurrencias de la demo, CSV y borrado. Las pruebas utilizan bases temporales. No necesitan Streamlit.

## Archivos

- app.py: interfaz Streamlit.
- medtech_logs.py: parser, reglas, almacenamiento, recurrencia y exportación.
- requirements.txt: dependencias.
- .streamlit/config.toml: configuración local.
- demo/: dos registros simulados.
- tests/test_medtech_logs.py: pruebas unitarias.
- .gitignore: exclusión de datos locales y entornos.

## Próximos pasos

Validación de interfaz en Windows, importadores configurables por formato, manejo de logs multilínea y archivos grandes, pruebas con datos sintéticos más amplios y revisión de seguridad. Antes de cualquier aplicación clínica se necesitan autorización, evaluación de riesgos y validación específica.
