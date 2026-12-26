from pathlib import Path

from pyshacl import validate
from rdflib import RDF, Graph, Literal

from noyaku.build_rdf import SHAPES_FILE, write_dataset
from noyaku.rdf import Uris, application_id, build_shapes
from tests.test_build_rdf import BASE, COLUMNS, ROWS, read_all, source_dir

U = Uris(BASE)
V = U.vocab


def conforms(data: Graph) -> bool:
    result, _, _ = validate(data, shacl_graph=build_shapes(U))
    return result


def written(tmp_path: Path) -> Graph:
    out = tmp_path / "rdf"
    write_dataset(source_dir(tmp_path), out, BASE)
    assert (out / SHAPES_FILE).exists()
    data = read_all(out)
    for triple in build_shapes(U):
        data.remove(triple)
    return data


def test_written_dataset_conforms(tmp_path: Path) -> None:
    assert conforms(written(tmp_path))


def test_application_without_product_is_rejected(tmp_path: Path) -> None:
    data = written(tmp_path)
    node = U.application(application_id(dict(zip(COLUMNS, ROWS[0], strict=True))))
    assert (node, RDF.type, V.Application) in data
    data.remove((node, V.product, None))
    assert not conforms(data)


def test_zero_days_before_harvest_is_rejected(tmp_path: Path) -> None:
    data = written(tmp_path)
    node = U.application(application_id(dict(zip(COLUMNS, ROWS[0], strict=True))))
    data.set((node, V.preHarvestDays, Literal(0)))
    assert not conforms(data)


def test_reach_pointing_outside_the_crop_items_is_rejected(tmp_path: Path) -> None:
    data = written(tmp_path)
    reach = next(data.subjects(RDF.type, V.Reach))
    data.set((reach, V.targetCrop, U.product("100")))
    assert not conforms(data)
