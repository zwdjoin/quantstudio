"""Read-only local evidence report. Output must be a new private external file."""
import argparse
from pathlib import Path
from pfrt.datasets.experimental_real import ExperimentalStore
from pfrt.datasets.evidence_registry import load_local_evidence
from pfrt.datasets.validation_evidence import assess_standardization
from pfrt.datasets.adjustment_research import save_research_report


def main():
    p = argparse.ArgumentParser()
    for name in ("store", "bundle", "trust-policy", "evidence-root", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--version", required=True)
    p.add_argument("--symbol")
    a = p.parse_args()
    evidence, sources, research = load_local_evidence(a.bundle, a.trust_policy, a.evidence_root)
    manifest = ExperimentalStore(a.store).manifest(a.version)
    report = assess_standardization(manifest, symbol=a.symbol, registry=evidence, sources=sources, research=research)
    save_research_report(a.output, report)
    print("Private evidence report created")


if __name__ == "__main__":
    main()
