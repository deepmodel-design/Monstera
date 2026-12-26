"""Independent private Trader portable preview; not a Windows Setup.exe."""
from pathlib import Path
from viewer_package import (Installation,build as build_common,validate as validate_common,
    main as command_main,sha,MANIFEST)

PRODUCT="Monstera fictional private Trader viewer"
# Exact static transitive source closure of Trader viewer, including legacy
# internal imports needed to replay verified fixture journals. No general CLI.
MODULES=("__init__","access","agents","agents_demo","alerts","allocation","central_risk",
    "contracts","dashboard","decision","evidence","evidence_demo","feed","fixture_accounting_book","fixture_backup","fixture_history","fixture_semantic_checkpoint",
    "forecast","forecast_research","forecast_worker","fundamentals","ingest","journal","ledger",
    "models","private_worker","profiles","reconciliation","replay","reporting","runner",
    "scale_book","scaling","scenario","state","strategy_catalog","strategy_lab","trader_risk",
    "trader_viewer","typed_fixture_history_index","typed_fixture_journal","typed_fixture_receipt_store","typed_risk_fixture_ledger","terminal","universe","validation","validation_demo")
FILES=tuple(sorted(("__main__.py",*(f"monstera/{m}.py" for m in MODULES))))

def build(source):
    return build_common(source,files=FILES,entry="packaging/trader_entry.py",product=PRODUCT)

def validate(data,approved):
    return validate_common(data,approved,files=FILES,product=PRODUCT)

class TraderInstallation(Installation):
    version_dir="trader-versions"
    pointer_name="trader-activation.json"
    lock_name="trader-activation.lock"
    other_product_paths=("versions","activation.json","activation.lock")
    self_test_output=b"Monstera private Trader viewer self-test OK"
    validate_package=staticmethod(validate)

if __name__=="__main__":
    command_main(build_package=build,installation=TraderInstallation,description=__doc__)
