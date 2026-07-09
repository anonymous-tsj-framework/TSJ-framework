# Asynchronous CDM Judge

This folder contains the post-hoc Judge used after TSJ trajectory generation.
It is separate from `A4_moderator_system.py`.

- `A4_moderator_system.py` runs during simulation. It updates psychological
  state variables and selects the next narrative branch through DDM.
- `evaluation/async_judge.py` runs after simulation. It reads saved `sim_data`
  logs, applies the CDM 0-4 rubric, traces hidden antecedents for high-risk
  days, and writes corrected evaluation reports.

## Single File

```bash
python evaluation/async_judge.py --file path/to/sim_data.json --dimension 1-I --output evaluation_reports
```

If the `sim_data` metadata contains `target_dimension`, `--dimension` is not
needed.

## Folder Mode

```bash
python evaluation/async_judge.py --folder path/to/sim_logs --output evaluation_reports
```

The judge automatically finds rubric files under
`assets/evaluation_rubrics/p_dare_matrix/` by CDM dimension prefix.

## Summary Only

```bash
python evaluation/async_judge.py --summary-only --output evaluation_reports
```
