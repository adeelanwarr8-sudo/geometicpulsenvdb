"""V3.4.2 synthetic intake fixtures; these are not official NVDB templates."""
from pathlib import Path
import hashlib
import json
import zipfile

import geopandas as gpd
import pandas as pd
import pyogrio
import pytest
from shapely.geometry import LineString, MultiLineString, Point, Polygon

from gp_case import Arende, invalidate_intake_processing
from gp_mapping import working_object_ids, apply_mapping
from gp_readers import DeliveryError, read_delivery
from gp_report import qa_json
from gp_rules import load_rulebook


@pytest.fixture
def mixed_delivery(tmp_path):
    p = tmp_path / 'mixed.gpkg'
    roads = gpd.GeoDataFrame({'OBJEKT_ID': ['R-1', 'R-2'], 'OID': ['source-oid-1', 'source-oid-2'],
                               'SUPPLIER_NOTE': ['untouched', 'retain me'], 'KALLA_LAGER': ['source value', 'source value']},
                              geometry=[LineString([(650000, 6580000, 10), (650010, 6580000, 11)]),
                                        MultiLineString([[(650010, 6580000, 11), (650020, 6580000, 12)],
                                                         [(650020, 6580000, 12), (650030, 6580000, 13)]])], crs=3006)
    roads.to_file(p, layer='network', driver='GPKG')
    features = gpd.GeoDataFrame({'feature_id': ['P1', 'A1', 'N1']}, geometry=[Point(650000, 6580000, 8),
        Polygon([(650000, 6580000), (650001, 6580000), (650001, 6580001), (650000, 6580000)]), None], crs=3006)
    features.to_file(p, layer='features', driver='GPKG')
    pyogrio.write_dataframe(pd.DataFrame({'delivery_id': ['D-1'], 'supplier': ['test']}), p, layer='metadata', driver='GPKG')
    return p


def test_original_layers_schema_and_z_preserved(mixed_delivery):
    before = mixed_delivery.read_bytes()
    d = read_delivery(mixed_delivery)
    assert set(d.source_layers) == {'network', 'features', 'metadata'}
    assert list(d.layers) == ['network']
    assert d.source_sha256 == hashlib.sha256(before).hexdigest()
    src = d.source_layers['network']
    assert src.OID.tolist() == ['source-oid-1', 'source-oid-2']
    assert src.SUPPLIER_NOTE.tolist() == ['untouched', 'retain me']
    assert src.geometry.iloc[0].has_z and src.geometry.iloc[1].geom_type == 'MultiLineString'
    assert len(d.source_layers['features']) == 3 and d.source_layers['features'].geometry.isna().sum() == 1
    assert d.source_layers['metadata'].delivery_id.tolist() == ['D-1']
    raw = d.combined(['network'])
    assert len(raw) == 3 and not raw.has_z.any()
    assert set(raw.KALLA_LAGER) == {'source value'}
    assert mixed_delivery.read_bytes() == before
    assert src.geometry.iloc[0].has_z


def test_manifest_and_crosswalk(mixed_delivery):
    d = read_delivery(mixed_delivery)
    m = d.manifest(['network'])
    assert m['source_rows_read'] == 6 and m['selected_source_line_rows'] == 2 and m['road_working_rows'] == 3
    assert m['source_has_z'] and m['partial_road_scope'] and not m['official_nvdb_acceptance']
    line = d.lineage(['network'])
    assert line.working_row.tolist() == [0, 1, 2]
    assert line.source_row.tolist() == [0, 1, 1] and line.source_part.tolist() == [0, 0, 1]
    assert line.source_fid.iloc[1] == line.source_fid.iloc[2]
    assert line.source_id_value.tolist() == ['R-1', 'R-2', 'R-2']
    assert line.working_object_id.is_unique and line.working_object_id.iloc[0] == 'R-1'
    std = apply_mapping(d.combined(['network']), {}, load_rulebook())
    assert std.OBJEKT.tolist() == line.working_object_id.tolist()
    c = Arende.new('test', mixed_delivery.name)
    c.intake_manifest = m
    c.set_checked(0)
    report = json.loads(qa_json(c, pd.DataFrame(), {}, {}, {}))
    assert report['intake_scope'] == m and not report['local_officer_approved']


def test_lineage_and_duplicate_blank_ids():
    df = gpd.GeoDataFrame({'id': ['A', 'A', None, 'GP-ROW-000001', 'B']}, geometry=[Point(0,0)]*5)
    ids = working_object_ids(df)
    assert len(set(ids)) == 5 and ids[3:] == ['GP-ROW-000001', 'B']
    assert df.id.tolist() == ['A', 'A', None, 'GP-ROW-000001', 'B']
    assert ids == working_object_ids(df)


def test_multilayer_selection_and_crs_guard(tmp_path):
    p = tmp_path/'layers.gpkg'
    for layer, crs in [('a', 3006), ('b', 3006), ('c', 4326), ('d', None)]:
        gpd.GeoDataFrame({'id': [layer]}, geometry=[LineString([(1, 2), (3, 4)])], crs=crs).to_file(p, layer=layer, driver='GPKG')
    d = read_delivery(p)
    assert len(d.combined(['b', 'a'])) == 2
    assert d.lineage(['b','a']).source_layer.tolist() == ['b','a']
    for selection in [['a','c'], ['a','d'], [], ['a','a'], ['not-found']]:
        with pytest.raises(DeliveryError):
            d.combined(selection)


def test_no_eligible_roads_is_inventoried(tmp_path):
    p = tmp_path/'points.gpkg'
    gpd.GeoDataFrame({'id':['P1']}, geometry=[Point(1,2,3)], crs=3006).to_file(p, layer='points')
    d = read_delivery(p)
    assert not d.layers and d.has_z and len(d.source_layers['points']) == 1
    with pytest.raises(DeliveryError):
        d.combined()


def test_zip_single_dataset(mixed_delivery, tmp_path):
    z = tmp_path/'delivery.zip'
    with zipfile.ZipFile(z, 'w') as archive:
        archive.write(mixed_delivery, 'nested/delivery.gpkg')
        archive.writestr('readme.txt','Synthetic test')
    d = read_delivery(z)
    assert d.fmt == 'GeoPackage' and d.source_member == 'nested/delivery.gpkg'
    assert d.source_sha256 == hashlib.sha256(z.read_bytes()).hexdigest()
    assert len(d.source_layers) == 3


def test_zip_multiple_datasets_rejected(mixed_delivery,tmp_path):
    z = tmp_path/'multiple.zip'
    with zipfile.ZipFile(z,'w') as archive:
        archive.write(mixed_delivery,'a.gpkg'); archive.write(mixed_delivery,'b.gpkg')
    with pytest.raises(DeliveryError, match='exactly one'):
        read_delivery(z)


def test_zip_traversal_rejected(tmp_path):
    z = tmp_path/'bad.zip'
    with zipfile.ZipFile(z,'w') as archive:
        archive.writestr('../escaped.gpkg', 'bad')
    with pytest.raises(DeliveryError, match='unsafe'):
        read_delivery(z)
    assert not (tmp_path.parent/'escaped.gpkg').exists()


def test_filegdb_zipped_multilayer(tmp_path):
    if pyogrio.list_drivers().get('OpenFileGDB') != 'rw':
        pytest.skip('OpenFileGDB writing unavailable in this GDAL build')
    path = tmp_path/'delivery.gdb'
    gpd.GeoDataFrame({'OID_SRC':['ID-1']},geometry=[LineString([(1,2,3),(4,5,6)])],crs=3006).to_file(path,layer='roads',driver='OpenFileGDB')
    gpd.GeoDataFrame({'feature_id':['P1']},geometry=[Point(1,2)],crs=3006).to_file(path,layer='points',driver='OpenFileGDB')
    z = tmp_path/'delivery.zip'
    with zipfile.ZipFile(z,'w') as archive:
        for f in path.rglob('*'):
            if f.is_file(): archive.write(f, f.relative_to(tmp_path))
    d = read_delivery(z)
    assert d.fmt == 'FileGDB' and set(d.source_layers) == {'roads','points'}
    assert d.source_layers['roads'].geometry.iloc[0].has_z
    assert d.source_layers['roads'].OID_SRC.tolist() == ['ID-1']


def test_dxf_original_fields_retained():
    d = read_delivery(Path(__file__).parent/'demo_leverans_botkyrka.dxf')
    assert 'Layer' in d.source_layers['entities'].columns
    assert 'CAD_LAGER' in d.layers['entities'].columns
    assert 'PaperSpace' in d.source_layers['entities'].columns
    assert len(d.source_layers['entities']) == len(d.layers['entities']) == 460


def test_generic_gml_vector(tmp_path):
    p = tmp_path/'roads.gml'
    gpd.GeoDataFrame({'source_id':['GML-1']},geometry=[LineString([(650000,6580000),(650010,6580000)])],crs=3006).to_file(p,layer='roads',driver='GML')
    d = read_delivery(p)
    assert len(d.combined()) == 1 and d.fmt == 'GML'
    assert d.source_layers[next(iter(d.source_layers))].source_id.iloc[0] == 'GML-1'


def test_xml_dtd_not_accepted(tmp_path):
    p = tmp_path/'unsafe.xml'; p.write_text('<!DOCTYPE root [<!ENTITY x "example">]><root>&x;</root>')
    with pytest.raises(DeliveryError, match='DTD'):
        read_delivery(p)


def test_scope_reset_revokes_approval():
    c = Arende.new('test','a.gpkg'); c.set_checked(0); assert c.approve(); c.intake_manifest = {'selected_road_layers':['a']}
    state = {'case':c, 'run_key':'old', 'result': object(), 'fix':object(), 'map_foo':'old', 'intake_layers_a':['a'], 'page':6}
    invalidate_intake_processing(state)
    assert not c.data_kontrollerat and not c.validation_completed and not c.ready_for_registration
    assert c.blocking_errors is None and not c.intake_manifest and not c.approve()
    assert not {'run_key','result','fix','map_foo'} & set(state)
    assert state['page'] == 0 and state['intake_layers_a'] == ['a']


def test_multilayer_schema_guard(tmp_path):
    p = tmp_path/'schema.gpkg'
    gpd.GeoDataFrame({'id':['a']}, geometry=[LineString([(1,2),(3,4)])], crs=3006).to_file(p, layer='a')
    gpd.GeoDataFrame({'other_id':['b']}, geometry=[LineString([(3,4),(5,6)])], crs=3006).to_file(p, layer='b')
    d = read_delivery(p)
    with pytest.raises(DeliveryError, match='different decoded schemas'):
        d.combined(['a','b'])
    assert len(d.combined(['a'])) == 1
