# Transit Reliability Lab

[Open the dashboard](https://transit-reliability-lab-ahxkd8ck4c3wrux6owgwrd.streamlit.app/)

Can historical train reports help predict how reported delay changes
roughly ten minutes later?

I started this project because I ride SEPTA’s Paoli/Thorndale line.
It combines data collection, quality checks, machine learning,
time-based evaluation, and an interactive dashboard.

The target is later **reported delay**, not verified station arrivals.

## What the results show

The median-change model improved on persistence during development,
but did not outperform it overall on the reserved historical test dates
or the small collected live-data sample.

Persistence predicts that the current reported delay stays unchanged.

| Evaluation | Eligible examples | Persistence MAE | Model MAE |
|---|---:|---:|---:|
| Historical walk-forward development | 92,474 | 3.0084 min | 2.6952 min |
| Historical final test: December 6–7, 2025 | 9,388 | 2.7502 min | 2.7921 min |
| Collected live snapshots: November 26, 2026 | 58 | 1.7586 min | 1.9828 min |
| Collected live snapshots: December 17, 2026 | 142 | 1.0845 min | 1.2958 min |
| Collected live snapshots: December 19, 2026 | 28 | 0.7500 min | 0.7500 min |

Lower MAE is better. These evaluations use different dates, sampling
conditions, and fitted-model histories. Historical outcomes are stored
updates 8–12 minutes later; live outcomes use a 10–12-minute snapshot
target. Scores across these rows are not directly comparable.

Automatic model predictions for live trains remain disabled.

The December 17 and December 19 live reports are committed for review under
[docs/live_evaluations](docs/live_evaluations). They combine all saved local
snapshots for each Eastern calendar date and may contain multiple collection
windows. They are additional observational evidence, not independent test
sets or proof that the model generalizes.

## Historical experiments

The reviewed 2025 regional-rail archive contains 3,505,561 stored reports.
That is the archive size, not the number of training examples or
independent journeys.

Development compared persistence, recent-trend extrapolation,
median-change regression, and a decision tree using 12 expanding
walk-forward folds. Each fold trained only on earlier dates.

The median-change model achieved a 10.41% development MAE reduction
versus persistence. Excluding November 24 from scoring reduced that
improvement to 3.71%; that date remained in later folds’ training history.

![Daily development errors](docs/figures/model_comparison.png)

For the final test, one median-change model trained on 146,820 eligible
examples from November 17–December 5, 2025. It then scored December 6–7
without retraining between days.

Of 12,728 numeric test anchors, 9,388 were eligible and 3,340 lacked a
nearby qualifying update. The model helped on December 7 but was about
1.52% worse overall than persistence.

The protocol was committed before final-test scoring. These dates are
now evaluated; future changes informed by their results need new
evaluation data.

- [Final-test protocol](docs/FINAL_TEST_PLAN.md)
- [Final-test results](docs/HISTORICAL_FINAL_TEST_RESULTS.json)
- [Walk-forward results](docs/WALK_FORWARD_RESULTS.json)
- [Historical data review](docs/HISTORICAL_DATA_REVIEW.md)
- [Project journal](docs/PROJECT_JOURNAL.md)

## What the dashboard does

- Compares historical development and final-test performance.
- Shows selected train-report timelines and unusual reporting patterns.
- Demonstrates predictions from a saved model without retraining.
- Displays evaluation results from locally collected snapshots.
- Fetches current Paoli/Thorndale reports on request.

The manual prediction demo uses the existing December 1–4 model.
It is separate from the model fitted for the historical final test.
Current-report displays show observations, not automatic model forecasts.

## Run locally

Development and CI use Python 3.14.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-analysis.txt
.venv/bin/python -m streamlit run dashboard.py
```

The dashboard uses committed reports and the saved demo model.
It does not require the full historical archive.

Run tests:

```bash
.venv/bin/python -m unittest discover -s tests -q
```

## Collect and inspect data

```bash
.venv/bin/python collect_snapshot.py
.venv/bin/python collect_session.py --count 31 --interval 60
.venv/bin/python inspect_snapshots.py 9517
```

Collection waits 60 seconds after each completed attempt.
Keep the computer awake and the terminal open.

Raw snapshots are saved under `data/raw/`, which is excluded from Git.
Dashboard fetches are held in session memory rather than saved to this
collection archive.

## Reproduce evaluations

Historical analysis requires the reviewed archive at
`data/raw/historical-review/2025.parquet`.
Follow the [reproducible data setup guide](docs/DATA_SETUP.md) for fresh-clone
instructions, pinned provenance, checksum verification, and live-data limits.

```bash
.venv/bin/python setup_data.py --download
```

This reuses a valid existing archive and refuses to overwrite a mismatched
file. For an offline check only, omit `--download`. Data setup does not train
or score models. The following experiment commands are separate: they fit
models and can rewrite derived results.

```bash
.venv/bin/python walk_forward.py
.venv/bin/python tree_model.py
.venv/bin/python final_test.py
```

Re-running the final test reproduces an already examined result;
it does not create another untouched test.

Live evaluation requires locally collected snapshots:

```bash
.venv/bin/python evaluate_live_session.py --date 2026-11-26
```

Generated reports are saved under `data/processed/`.
Selected reviewed reports are committed under `docs/` for the dashboard.

To audit every saved local live-collection date and evaluate each date
separately without retraining or changing committed reports:

```bash
.venv/bin/python audit_live_coverage.py
```

The report includes snapshot/report counts, gaps over 180 seconds, continuous
windows, eligible examples, exclusions, and persistence/model MAE by date.
It is local and ignored by Git; it cannot reconstruct live snapshots on a
fresh clone.

## Limitations

- The historical archive omits unchanged reports, making eligible
  examples a selective sample.
- Historical route linkage is unresolved; historical results cover
  regional rail, not a verified Paoli/Thorndale subset.
- Collection time is not the source observation timestamp.
- Special or unknown status codes are not numeric delays.
- Overlapping examples are not independent train journeys.
- Two historical weekend test dates and one small live collection date
  provide limited evidence.
- Reported delays do not establish actual station arrival times.

## Data sources

- [SEPTA TrainView](https://www3.septa.org/api/TrainView/index.php)
- [Historical archive by William Entriken](https://huggingface.co/datasets/fulldecent/septa-regionalrail-otp),
  licensed CC BY 4.0. See the data review for attribution and transformations.

Independent student project; not affiliated with SEPTA.

## Collection job with automatic evaluation

On macOS or Linux, run a collection session followed by evaluation
of the local dates for which snapshots were successfully saved:

```bash
.venv/bin/python run_collection_job.py --count 31 --interval 60
```

Check configuration without making requests or writing files:

```bash
.venv/bin/python run_collection_job.py --dry-run
```

The job records collection successes, failures, and evaluation exit
codes under `data/processed/collection_jobs/`. These logs remain local
and are excluded from Git.

An operating-system file lock prevents overlapping instances of this
job. It does not prevent separately running `collect_session.py` or
`collect_snapshot.py`; avoid running those simultaneously.

Evaluation uses all saved snapshots for each affected collection date,
not just the latest session. Short sessions may have no eligible
outcomes. Failed collection attempts and insufficient follow-up do not
become successful predictions.

The job does not retrain the model, publish results, or install a
schedule. The computer must remain awake and connected during collection.

For the macOS 7 AM / 11 AM / 3 PM / 7 PM LaunchAgent, follow the
[setup, verification, and disabling guide](docs/MACOS_SCHEDULING.md).
Start with its dry-run registration test before activating real collection.
