import json
from zipfile import ZipFile

from scripts.acceptance.map_local_tdx_security_candidates import (
    read_sse_funds,
    read_sse_fund_taxonomy,
    read_sse_indexes,
    read_szse_history_evidence,
    read_szse_fund_category,
    read_szse_funds,
)


def _write_xlsx(path, headers, rows):
    def cells(row_num, values):
        content = []
        for index, value in enumerate(values):
            if value == "":
                continue
            col = chr(ord("A") + index)
            content.append(
                f'<c r="{col}{row_num}" t="inlineStr"><is><t>{value}</t></is></c>'
            )
        return f'<row r="{row_num}">{"".join(content)}</row>'

    sheet_rows = cells(1, headers) + "".join(cells(i + 2, row) for i, row in enumerate(rows))
    with ZipFile(path, "w") as archive:
        archive.writestr(
            "xl/workbook.xml",
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="Master" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )
        archive.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>',
        )
        archive.writestr(
            "xl/worksheets/sheet1.xml",
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            f'<sheetData>{sheet_rows}</sheetData></worksheet>',
        )


def test_sse_fund_and_index_sources_keep_explicit_types_and_ignore_non_numeric_index_codes(tmp_path):
    funds = tmp_path / "funds.jsonp"
    funds.write_text(
        "cb(" + json.dumps({"result": [
            {"FUND_CODE": "510001", "CATEGORY": "F112", "FUND_ABBR": "ETF样本", "LISTING_DATE": "2005-01-01"},
            {"FUND_CODE": "501001", "CATEGORY": "F213", "FUND_ABBR": "LOF样本", "LISTING_DATE": "2015-09-25"},
            {"FUND_CODE": "bad", "CATEGORY": "F112", "FUND_ABBR": "坏代码"},
        ]}) + ")",
        encoding="utf-8",
    )
    indexes = tmp_path / "indexes.jsonp"
    indexes.write_text(
        "cb(" + json.dumps({"result": [
            {"indexCode": "000001", "indexName": "指数样本"},
            {"indexCode": "H00001", "indexName": "非数字扩展指数"},
        ]}) + ")",
        encoding="utf-8",
    )
    fund_rows = read_sse_funds(funds, {"F112": "ETF", "F213": "FUND"})
    index_rows = read_sse_indexes(indexes)
    assert [(row.code, row.instrument_type) for row in fund_rows] == [
        ("510001", "ETF"), ("501001", "FUND")
    ]
    assert [(row.code, row.instrument_type) for row in index_rows] == [("000001", "INDEX")]


def test_szse_all_fund_and_category_tables_parse_without_guessing_unknown_type(tmp_path):
    all_funds = tmp_path / "all.xlsx"
    _write_xlsx(all_funds, ["基金代码", "基金简称", "基金类别", "上市日期"], [
        ["159001", "ETF样本", "ETF", "2005-01-01"],
        ["160001", "LOF样本", "LOF", "2008-03-01"],
        ["180001", "REIT样本", "不动产基金", "2021-06-21"],
        ["189001", "未知样本", "未知类别", ""],
    ])
    etfs = tmp_path / "etfs.xlsx"
    _write_xlsx(etfs, ["证券代码", "证券简称"], [["159001", "ETF样本"]])
    rows = read_szse_funds(all_funds)
    category_rows = read_szse_fund_category(etfs, "证券代码", "证券简称", "ETF", "SZSE_ETF")
    assert [row.instrument_type for row in rows] == ["ETF", "FUND", "REIT", "UNKNOWN"]
    assert rows[0].listed_date == "2005-01-01"
    assert [(row.code, row.name) for row in category_rows] == [("159001", "ETF样本")]


def test_sse_fund_category_tree_resolves_nested_categories_from_official_parent_rows(tmp_path):
    nodes = {
        "F000": [{"CATEGORY_CODE": "F100", "CATEGORY_PARENT_CODE": "F000", "CATEGORY_NAME": "ETF"},
                 {"CATEGORY_CODE": "F200", "CATEGORY_PARENT_CODE": "F000", "CATEGORY_NAME": "上证LOF"},
                 {"CATEGORY_CODE": "F400", "CATEGORY_PARENT_CODE": "F000", "CATEGORY_NAME": "实时申赎货币市场基金"}],
        "F100": [{"CATEGORY_CODE": "F110", "CATEGORY_PARENT_CODE": "F100", "CATEGORY_NAME": "股票ETF"}],
        "F110": [{"CATEGORY_CODE": "F112", "CATEGORY_PARENT_CODE": "F110", "CATEGORY_NAME": "行业ETF"}],
        "F200": [{"CATEGORY_CODE": "F213", "CATEGORY_PARENT_CODE": "F200", "CATEGORY_NAME": "普通LOF"}],
        "F400": [],
    }
    for parent, result in nodes.items():
        (tmp_path / f"sse-fund-categories-{parent}.jsonp").write_text(
            "cb(" + json.dumps({"result": result}) + ")", encoding="utf-8"
        )
    top, category_types, count = read_sse_fund_taxonomy(tmp_path)
    assert top["F100"] == "ETF"
    assert category_types["F112"] == "ETF"
    assert category_types["F213"] == "FUND"
    assert category_types["F400"] == "FUND"
    assert count == 3


def test_szse_history_exports_are_reported_without_promoting_issuer_names_to_aliases(tmp_path):
    _write_xlsx(tmp_path / "szse-name-change-history.xlsx",
                ["变更日期", "证券代码", "证券简称", "变更前全称", "变更后全称"],
                [["2024-05-01", "000001", "平安银行", "旧全称", "新全称"]])
    _write_xlsx(tmp_path / "szse-suspension-delisting.xlsx",
                ["证券代码", "证券简称", "上市日期", "暂停上市日期"], [])
    result = read_szse_history_evidence(tmp_path)
    assert result["szse_name_change_export"]["valid_code_date_rows"] == 1
    assert result["szse_name_change_export"]["date_range"] == ["2024-05-01", "2024-05-01"]
    assert "does not establish security short-name aliases" in result["szse_name_change_export"]["identity_limit"]
    assert result["szse_suspension_delisting_export"]["rows"] == 0
    assert "does not prove" in result["szse_suspension_delisting_export"]["interpretation"]
