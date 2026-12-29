import csv
import json
from pathlib import Path

from noyaku.build_rdf import write_dataset
from noyaku.tables import METADATA_FILE, check_tables
from tests.test_build_rdf import BASE, source_dir

EGGPLANT = "200100000000010000"
VEGETABLES = "200000000000000000"


def tables_of(tmp_path: Path) -> Path:
    out = tmp_path / "csv"
    write_dataset(source_dir(tmp_path), tmp_path / "rdf", BASE, tables=out)
    return out


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_each_class_becomes_a_table_with_one_row_per_item(tmp_path: Path) -> None:
    out = tables_of(tmp_path)
    crops = {row["crop_code"]: row for row in read(out / "crop_names.csv")}
    assert crops[EGGPLANT]["name"] == "なす"
    assert crops[EGGPLANT]["broader_crop_code"] == VEGETABLES
    assert crops[VEGETABLES]["kind"] == "base-group"
    assert crops[VEGETABLES]["kind_label"] == "作物群"
    assert [row["registration_number"] for row in read(out / "pesticides.csv")] == ["100"]
    assert read(out / "pesticides.csv")[0]["registered_on"] == "1948-10-20"
    applications = read(out / "applications.csv")
    assert len(applications) == 2
    by_crop = {row["crop_code"]: row for row in applications}
    assert by_crop[EGGPLANT]["pre_harvest_days"] == "7"
    assert by_crop[EGGPLANT]["pest_code"] == "00010001"
    assert by_crop[VEGETABLES]["pre_harvest_days"] == ""
    assert by_crop[EGGPLANT]["application_id"].startswith("a-")


def test_judgments_say_the_verdict_in_words_and_in_codes(tmp_path: Path) -> None:
    rows = read(tables_of(tmp_path) / "judgments.csv")
    by_name = {(row["target_crop_name"], row["registered_crop_name"]): row for row in rows}
    through_group = by_name[("なす", "野菜類")]
    assert through_group["verdict"] == "対象"
    assert through_group["covers"] == "true"
    assert through_group["basis"] == "group"
    assert through_group["basis_label"] == "この作物を含む作物群"
    assert through_group["level"] == "1"
    assert through_group["needs_label_check"] == "false"
    assert through_group["qa_items"] == "principle"


def test_pairs_tell_whether_the_crop_is_found_by_its_own_name(tmp_path: Path) -> None:
    rows = read(tables_of(tmp_path) / "crop_pesticides.csv")
    assert rows == [
        {
            "crop_code": EGGPLANT,
            "crop_name": "なす",
            "registration_number": "100",
            "pesticide_name": "しけん乳剤",
            "covered": "true",
            "found_by": "own_name",
            "found_by_label": "作物の名前の行がある",
            "rows": "2",
            "rows_followed": "1",
            "rows_followed_per_pest": "1",
        }
    ]


def test_links_table_lists_every_outside_link(tmp_path: Path) -> None:
    rows = read(tables_of(tmp_path) / "links.csv")
    assert rows == [
        {
            "crop_code": EGGPLANT,
            "relation": "skos:closeMatch",
            "target": "http://cavoc.org/cvo/ns/3/C1",
            "target_dataset": "農作物語彙体系(CVO)",
        }
    ]


def test_metadata_maps_columns_to_the_rdf_and_the_tables_follow_it(tmp_path: Path) -> None:
    out = tables_of(tmp_path)
    described = json.loads((out / METADATA_FILE).read_text(encoding="utf-8"))
    assert described["@context"][0] == "http://www.w3.org/ns/csvw"
    tables = {table["url"]: table["tableSchema"] for table in described["tables"]}
    assert set(tables) == {
        "crop_names.csv",
        "pests.csv",
        "pesticides.csv",
        "judgments.csv",
        "applications.csv",
        "links.csv",
        "crop_pesticides.csv",
    }
    judgments = tables["judgments.csv"]
    assert judgments["aboutUrl"] == BASE + "crop/{target_crop_code}#reach-{registered_crop_code}"
    assert judgments["primaryKey"] == ["target_crop_code", "registered_crop_code"]
    columns = {column["name"]: column for column in judgments["columns"]}
    assert columns["covers"]["propertyUrl"] == BASE + "vocab#covers"
    assert columns["covers"]["datatype"] == "boolean"
    assert columns["target_crop_code"]["valueUrl"] == BASE + "crop/{target_crop_code}"
    assert columns["basis"]["valueUrl"] == BASE + "vocab#basis-{basis}"
    assert columns["verdict"]["suppressOutput"] is True
    assert columns["type"]["valueUrl"] == BASE + "vocab#Reach"
    # 外部キーとして宣言するのは、必ず値が入る列だけ。空欄のある列は valueUrl で指す先を示す。
    assert tables["applications.csv"]["foreignKeys"] == [
        {
            "columnReference": "registration_number",
            "reference": {"resource": "pesticides.csv", "columnReference": "registration_number"},
        }
    ]
    assert "foreignKeys" not in tables["crop_names.csv"]
    assert check_tables(out) == []


def test_check_finds_a_missing_row_behind_a_column_that_may_be_empty(tmp_path: Path) -> None:
    out = tables_of(tmp_path)
    path = out / "applications.csv"
    path.write_text(path.read_text(encoding="utf-8").replace(EGGPLANT, "9" * 18), encoding="utf-8")
    assert any("参照先がない" in problem for problem in check_tables(out))


def test_writing_tables_twice_gives_identical_bytes(tmp_path: Path) -> None:
    source = source_dir(tmp_path)
    first, second = tmp_path / "a", tmp_path / "b"
    write_dataset(source, tmp_path / "r1", BASE, tables=first)
    write_dataset(source, tmp_path / "r2", BASE, tables=second)
    for path in sorted(first.iterdir()):
        assert path.read_bytes() == (second / path.name).read_bytes(), path.name


def test_pairs_count_the_rows_to_follow_under_both_ways_of_comparing(tmp_path: Path) -> None:
    [row] = read(tables_of(tmp_path) / "crop_pesticides.csv")
    # なすの行と野菜類の行があり、病害虫・雑草は同じ。どちらの比べ方でも、なすの行だけに従う
    assert row["rows"] == "2"
    assert row["rows_followed"] == "1"
    assert row["rows_followed_per_pest"] == "1"


def test_check_reads_each_value_of_a_column_that_holds_several(tmp_path: Path) -> None:
    out = tables_of(tmp_path)
    described = json.loads((out / METADATA_FILE).read_text(encoding="utf-8"))
    several = [
        (table["url"], column["name"])
        for table in described["tables"]
        for column in table["tableSchema"]["columns"]
        if column.get("separator") and column.get("valueUrl")
    ]
    assert ("crop_names.csv", "excluded_crop_codes") in several
    assert check_tables(out) == []
