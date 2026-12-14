import geopandas as gpd
from shapely.geometry import Point, Polygon, LineString
from gp_profiles import VALIDATION_PROFILES, DEFAULT_VALIDATION_PROFILE, reset_profile_state
from gp_general import check_general
from gp_case import Arende


def test_profiles():
    assert DEFAULT_VALIDATION_PROFILE == 'general'
    assert not VALIDATION_PROFILES['general']['reference_required']
    assert VALIDATION_PROFILES['nvdb']['reference_required']


def test_switch_clears_approval_and_results():
    state = dict(ui_language='English',ui_country='SE',ui_validation_profile='general',case=object(),result=object(),general_case=object(),src='demo',page=4)
    reset_profile_state(state)
    assert state == dict(ui_language='English',ui_country='SE',ui_validation_profile='general')


def test_general_no_reference_preserves_frame():
    g = gpd.GeoDataFrame({'name':['a','b'],'geometry':[Point(1,2,3),LineString([(0,0),(1,1)])]},crs=3006)
    before = g.copy()
    assert check_general(g).blocking_errors == 0
    assert g.equals(before) and g.geometry.iloc[0].has_z


def test_general_findings():
    g = gpd.GeoDataFrame(geometry=[None,Point(),Polygon([(0,0),(1,1),(1,0),(0,1),(0,0)])])
    assert {f['rule_id'] for f in check_general(g).findings} == {'GEN-001','GEN-002','GEN-003','GEN-004'}


def test_empty():
    assert check_general(gpd.GeoDataFrame(geometry=[],crs=3006)).blocking_errors == 1


def test_approval_lifecycle():
    c=Arende.new('supplier','test')
    c.set_checked(1); assert not c.approve()
    c.set_checked(0); assert not c.data_kontrollerat and c.approve()
    c.set_checked(0); assert not c.data_kontrollerat


def test_general_vector_ingestion_roundtrip(tmp_path):
    from gp_general import list_general_layers, read_general_layer
    from shapely.geometry import MultiLineString
    path = tmp_path / 'fixture.gpkg'
    original = gpd.GeoDataFrame({'source_id':['P1','L1','A1','N1'], 'geometry':[
        Point(1,2,3),MultiLineString([[(0,0),(1,1)],[(2,2),(3,3)]]),
        Polygon([(0,0),(1,0),(1,1),(0,0)]),None]},crs=3006)
    original.to_file(path,layer='mixed',driver='GPKG')
    data=path.read_bytes()
    assert list_general_layers(data,path.name)==['mixed']
    loaded=read_general_layer(data,path.name,'mixed')
    assert loaded.source_id.tolist()==original.source_id.tolist()
    assert loaded.geometry.iloc[0].has_z
    assert loaded.geometry.iloc[1].geom_type=='MultiLineString'
    assert loaded.geometry.iloc[2].geom_type=='Polygon'
    assert loaded.crs==original.crs
    assert check_general(loaded).findings==[{'rule_id':'GEN-002','row':3,'severity':'error'}]
