"""Check the published M2.4 design index without accessing local financial data."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]
DESIGN = ROOT / "docs/architecture/data-ingestion"
AUDIT = ROOT / "docs/quality/data-ingestion-m24/BASELINE-AUDIT.md"
FILES = [DESIGN / (name + ".md") for name in (
    "REQUIREMENTS", "ARCHITECTURE", "PROVIDER-DESIGN", "DATA-LIFECYCLE",
    "STORAGE-DESIGN", "DEVELOPMENT-PLAN")] + [AUDIT]


def test_design_links_resolve():
    for file in FILES:
        text = file.read_text(encoding="utf-8")
        for link in re.findall(r"\[[^\]]+\]\(([^)]+)\)", text):
            if "://" in link or link.startswith("#"):
                continue
            assert (file.parent / link.split("#", 1)[0]).exists(), (file.name, link)


def test_stages_record_delivery_boundaries():
    plan = (DESIGN / "DEVELOPMENT-PLAN.md").read_text(encoding="utf-8")
    for stage in range(1, 7):
        section = plan.split(f"## M2.4.{stage} ", 1)[1].split("\n## ", 1)[0]
        for item in ("范围", "代码", "数据库", "API", "测试", "验收"):
            assert item in section
