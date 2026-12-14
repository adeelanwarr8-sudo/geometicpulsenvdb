"""Initial General GIS workbench route. Later phases add full processing capabilities."""
from __future__ import annotations
import hashlib
import json
import pandas as pd
import streamlit as st
from gp_case import Arende
from gp_general import RULES, check_general, list_general_layers, read_general_layer


def render_general(lang, case_slot, nav_slot):
    T = lambda sv, en: sv if lang == 'sv' else en
    ss = st.session_state
    names = [T('Datamängd','Dataset'), T('Koordinater','Coordinates'), T('Attribut','Attributes'),
             T('Kontroll','Checks'), T('Rätta','Fix'), T('Förändringar','Changes'), T('Besked','Message')]
    st.caption(T('Allmän GIS-validering · V3.4.1 · grundläggande kontroller', 'General GIS Validation · V3.4.1 · initial structural checks'))
    st.info(T('Oberoende av NVDB. Ingen extern referens krävs. Fullständig import, topologi, korrigering och export utvecklas i senare faser.',
              'Independent of NVDB. No external reference is required. Full ingestion, topology, correction and export are scheduled for later phases.'))
    up = st.file_uploader(T('Ladda upp datamängd','Upload dataset'), type=['gpkg','geojson','json'], key='general_upload')
    if up is None:
        for k in ('general_frame','general_case','general_result','general_identity','general_page','general_layers','general_file_id'):
            ss.pop(k,None)
        with case_slot:
            st.caption(T('AKTIVT ÄRENDE','ACTIVE CASE')); st.write(T('Ingen leverans vald','No delivery selected'))
        with nav_slot:
            st.caption(T('ARBETSFLÖDE','WORKFLOW'))
            for i,n in enumerate(names): st.button(n, key=f'general_empty_{i}', disabled=True, width='stretch')
        return
    data = up.getvalue()
    fid = hashlib.sha256(data + up.name.encode()).hexdigest()
    try:
        if ss.get('general_file_id') != fid:
            for k in ('general_frame','general_case','general_result','general_identity','general_layer'):
                ss.pop(k,None)
            ss.general_layers = list_general_layers(data, up.name)
            ss.general_file_id = fid
            ss.general_page = 0
        if not ss.general_layers:
            st.error(T('Inga vektorlager hittades','No vector layers found')); return
        layer = st.selectbox(T('Lager','Layer'), ss.general_layers, key='general_layer')
        identity = (fid, layer)
        if ss.get('general_identity') != identity:
            frame = read_general_layer(data, up.name, layer)
            result = check_general(frame)
            case = Arende.new('', up.name)
            case.set_checked(result.blocking_errors)
            ss.update(general_frame=frame, general_result=result, general_case=case,
                      general_identity=identity, general_page=0)
    except Exception as exc:
        for k in ('general_frame','general_case','general_result','general_identity'):
            ss.pop(k,None)
        st.error(T('Kunde inte läsa lagret','Could not read layer') + f': {exc}')
        return
    frame, result, case = ss.general_frame, ss.general_result, ss.general_case
    page = ss.get('general_page',0)
    with case_slot:
        st.caption(T('AKTIVT ÄRENDE','ACTIVE CASE')); st.write(case.arende_id); st.caption(up.name)
    with nav_slot:
        st.caption(T('ARBETSFLÖDE','WORKFLOW'))
        for i,n in enumerate(names):
            st.button(f'{i+1} · {n}', key=f'general_step_{i}', type='primary' if i==page else 'secondary',
                      width='stretch', on_click=lambda j=i: ss.update(general_page=j))
    st.subheader(f'{page+1} · {names[page]}')
    if page == 0:
        st.metric(T('Objekt','Features'),len(frame))
        st.write(frame.geom_type.value_counts(dropna=False).rename(T('Antal','Count')))
        st.caption(T('Originalattribut och geometrier behålls i minnet.','Original attributes and geometries are retained in memory.'))
    elif page == 1:
        st.write(str(frame.crs) if frame.crs else T('Koordinatsystem saknas','No declared CRS'))
        st.caption(T('Ingen automatisk CRS-tolkning eller transformation i denna profil ännu.','No automatic CRS inference or transformation in this profile yet.'))
    elif page == 2:
        attrs = frame.drop(columns=[frame.geometry.name])
        st.dataframe(pd.DataFrame({T('Fält','Field'): attrs.columns, T('Typ','Type'): attrs.dtypes.astype(str).values, T('Nullvärden','Null values'): attrs.isna().sum().values}), hide_index=True)
        st.dataframe(attrs.head(300), hide_index=True)
    elif page == 3:
        st.metric(T('Blockerande fynd','Blocking findings'),result.blocking_errors)
        rows = [dict(x, description=RULES[x['rule_id']][0 if lang=='sv' else 1]) for x in result.findings]
        if rows: st.dataframe(pd.DataFrame(rows).rename(columns={'rule_id':T('Regel','Rule'),'row':T('Rad (0-baserad)','Row (0-based)'),'severity':T('Nivå','Severity'),'description':T('Beskrivning','Description')}).replace({'error':T('fel','error')}), hide_index=True)
        else: st.success(T('Inga fel i de genomförda grundkontrollerna.','No errors in the structural checks performed.'))
        st.caption(T('Topologi och attributregler ingår inte ännu.','Topology and attribute rules are not yet included.'))
    elif page == 4:
        st.info(T('Automatisk och manuell korrigering är inte aktiverad i denna profil ännu.','Automatic and manual correction are not yet enabled in this profile.'))
    elif page == 5:
        st.info(T('Ingen referensjämförelse har körts.','No reference comparison has been run.'))
    elif page == 6:
        st.write(T('Grundkontroller genomförda','Structural checks completed'))
        st.write(T('Lokalt godkännande av grundkontroller','Local approval of structural checks') + ': ' + (T('Ja','Yes') if case.data_kontrollerat else T('Nej','No')))
        st.button(T('Godkänn grundkontroller lokalt','Approve structural checks locally'), disabled=not case.ready_for_registration or case.data_kontrollerat,
                  on_click=case.approve, key='general_approve')
        st.caption(T('Ingen extern acceptans eller leveransberedskap fastställs.','No external acceptance or delivery readiness is established.'))
        report = {'validation_profile':'general','rulebook':'general-gis-0.1','dataset':up.name,'layer':layer,'sha256':hashlib.sha256(data).hexdigest(),
                  'features':len(frame),'crs':str(frame.crs) if frame.crs else None,'checks':list(RULES),
                  'findings':result.findings,'blocking_errors':result.blocking_errors,'local_structural_approval':case.data_kontrollerat,
                  'external_acceptance':None,'delivery_readiness':None}
        st.download_button(T('Ladda ner kontrollrapport','Download check report'),json.dumps(report,ensure_ascii=False,indent=2),
                           file_name='general_gis_qa.json',mime='application/json',on_click='ignore')
