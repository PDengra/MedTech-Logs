"""Interfaz Streamlit de MedTech Logs. Ejecutar localmente."""
from pathlib import Path

import pandas as pd
import streamlit as st

from medtech_logs import (ISSUES, LEVELS, clear_db, ingest, init_db,
                          read_events, recurrence, safe_csv)

ROOT = Path(__file__).resolve().parent
DB = ROOT / 'data' / 'medtech.sqlite3'
DEMO = ROOT / 'demo'

st.set_page_config(page_title='MedTech Logs', page_icon='🛠️', layout='wide')
init_db(DB)
st.title('MedTech Logs')
st.caption('ELECTROMEDICINA DESDE DENTRO · Capítulo 04 · v1.0')
st.info('Prototipo local de laboratorio. Usa únicamente registros ficticios o '
        'debidamente autorizados y anonimizados. No realiza diagnósticos clínicos '
        'ni certifica el estado de seguridad de un equipo.')

with st.sidebar:
    st.header('Importación')
    equipment = st.text_input('Alias del equipo', 'LAB-01', max_chars=80)
    uploads = st.file_uploader('Registros UTF-8', type=['log', 'txt', 'jsonl'],
                               accept_multiple_files=True)
    if st.button('Importar archivos', disabled=not uploads):
        for upload in uploads:
            try:
                count = ingest(DB, equipment, upload.name, upload.getvalue())
                if count:
                    st.success(f'{upload.name}: {count} líneas importadas.')
                else:
                    st.info(f'{upload.name}: ya importado para ese equipo.')
            except ValueError as exc:
                st.error(f'{upload.name}: {exc}')
    if st.button('Cargar datos de demostración'):
        total = sum(ingest(DB, f.stem, f.name, f.read_bytes())
                    for f in sorted(DEMO.glob('*.log')))
        st.success(f'Demostración: {total} eventos nuevos.')
    st.divider()
    st.caption('Base local persistente: data/medtech.sqlite3')
    confirm = st.checkbox('Confirmo el borrado de todos los registros')
    if st.button('Vaciar base de datos', disabled=not confirm):
        clear_db(DB)
        st.success('Registros eliminados de la base activa.')

rows = read_events(DB)
if not rows:
    st.warning('No hay registros. Carga la demostración para empezar.')
    st.stop()

df = pd.DataFrame(rows)
st.subheader('Filtros')
a, b, c = st.columns(3)
equipment_filter = a.multiselect('Equipos', sorted(df.equipment.unique()))
level_filter = b.multiselect('Severidad', list(LEVELS))
category_filter = c.multiselect('Categorías', sorted(df.category.unique()))
query = st.text_input('Buscar texto literal en mensajes')
if equipment_filter:
    df = df[df.equipment.isin(equipment_filter)]
if level_filter:
    df = df[df.level.isin(level_filter)]
if category_filter:
    df = df[df.category.isin(category_filter)]
if query:
    df = df[df.message.str.contains(query, case=False, regex=False, na=False)]
filtered = df.to_dict('records')
threshold = st.slider('Mínimo de repeticiones por incidencia', 2, 20, 2)
repeated = recurrence(filtered, threshold)

st.subheader('Resumen de los registros filtrados')
k1, k2, k3, k4 = st.columns(4)
k1.metric('Eventos', len(df))
k2.metric('Errores / críticos', int(df.level.isin(['ERROR', 'CRITICAL']).sum()))
k3.metric('Advertencias', int((df.level == 'WARNING').sum()))
k4.metric('Patrones recurrentes', len(repeated))

if df.empty:
    st.info('No hay resultados con los filtros seleccionados.')
    st.stop()
left, right = st.columns(2)
with left:
    st.markdown('**Eventos por severidad**')
    st.bar_chart(df.level.value_counts().reindex(LEVELS, fill_value=0))
with right:
    st.markdown('**Incidencias por categoría**')
    counts = df[df.level.isin(ISSUES)].category.value_counts()
    if counts.empty:
        st.caption('Sin advertencias, errores ni eventos críticos.')
    else:
        st.bar_chart(counts)

st.subheader('Incidencias recurrentes')
st.caption('Agrupación heurística de mensajes similares por equipo. '
           'No demuestra una causa física ni una avería confirmada.')
if repeated:
    st.dataframe(pd.DataFrame(repeated), hide_index=True, use_container_width=True)
    st.download_button('Exportar recurrencias (CSV)', safe_csv(repeated),
                       file_name='recurrencias.csv', mime='text/csv')
else:
    st.info('No se han encontrado patrones con el umbral seleccionado.')

st.subheader('Detalle y trazabilidad')
st.caption('UNKNOWN: nivel no reconocido. Fecha vacía: sin fecha ISO válida. '
           'Las fechas con zona se normalizan a UTC; sin zona, se conservan.')
st.dataframe(df.drop(columns=['signature']), hide_index=True, use_container_width=True)
st.download_button('Exportar eventos filtrados (CSV)', safe_csv(filtered),
                   file_name='eventos.csv', mime='text/csv')
