"""End-to-end pipeline: ingest -> validate -> transform -> load -> features -> train.

    python -m incidentiq.pipeline              # everything
    python -m incidentiq.pipeline --skip-train # data only
"""

from __future__ import annotations

import argparse
import logging
import sys
import time

from incidentiq import config
from incidentiq.db import load
from incidentiq.features import build_features
from incidentiq.ingestion import ingest
from incidentiq.preprocessing import transform
from incidentiq.reporting import build_reports, export_dashboard
from incidentiq.validation import schema

log = logging.getLogger("incidentiq.pipeline")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-train", action="store_true")
    parser.add_argument("--skip-db", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    t0 = time.perf_counter()

    events = ingest.run()
    report = schema.run(events)
    if not report.schema_valid:
        log.error("Schema validation failed - see reports/data_quality.md")
        return 1
    tables = transform.run(events)
    if not args.skip_db:
        load.run(tables)
    build_features.run(events, tables["fact_incidents"])

    if not args.skip_train:
        from incidentiq.models import ablation, train_resolution, train_sla

        train_sla.run()
        train_resolution.run()
        ablation.run()
        build_reports.run()
        export_dashboard.run()

    log.info("Pipeline finished in %.1fs (db=%s)", time.perf_counter() - t0,
             config.DATABASE_URL.split("://")[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
