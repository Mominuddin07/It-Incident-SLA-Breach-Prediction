# Data

Not committed. `python -m incidentiq.pipeline` downloads the dataset automatically into
`data/raw/incident_event_log.csv`. To download it by hand:

```bash
curl -L -o incident.zip "https://archive.ics.uci.edu/static/public/498/incident+management+process+enriched+event+log.zip"
unzip incident.zip -d data/raw
```

**Source:** Amaral, C., Fantinato, M., & Peres, S. (2018). *Incident management process
enriched event log* [Dataset]. UCI Machine Learning Repository.
https://doi.org/10.24432/C57S4H. License: CC BY 4.0.

- `raw/`: original CSV (141,712 rows × 36 columns, 46 MB)
- `processed/`: parquet outputs of each pipeline stage
- `incidentiq.db`: local SQLite database (when `DATABASE_URL` is unset)
