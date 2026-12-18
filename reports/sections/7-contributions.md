# 7. Contributions and AI Use

## Walid Elnozahy

Model lead. I set up the repo and `make data` (#5), the schema and load script (#15), the cleaning, occupancy measure, baseline model and host-resampled finding (#21, #23), and made load, clean and features run on any snapshot (#30). For Milestone 4 I built the improved model, the folds split by host, the locked `model.joblib`, `metrics.json`, the out-of-fold predictions and the residual plot (#35, #36), and wrote §4 (#41).

**AI use:** Claude Code to help write and review the code and report text. I ran every script, checked each number against the pipeline output, and reviewed every change before it was committed.

## Max Goldmuntz

Led the September 19, 2026 held-out evaluation and Section 5 (`5-september.md`) write-up, contributed to report assembly (`make report`) and website generation (`make site` / `docs/`), helped coordinate the `make all` and `v1.0-final` release workflow, and presented the opening slides (and backup coverage). Used AI coding and writing assistants to draft and refine report text, scripts, and presentation notes, with all outputs reviewed and verified against the pipeline and data.

## Ziang Chen

Data lead. I wrote the research question (#6) and, for the audit, the validation checks and quality counts in `validate.py`, `quality.py` and `reports/audit.md` (#17). I drew the EDA plots and notes in `reports/eda/` (#22). For Milestone 4 I compared the September files with June check by check, `data_changes.py` (#34); built the month-by-month season plot with host-resampled intervals, `seasons.py` (#37); and found where the model fails, `failure_modes.py` (#38). I wrote §2, §3 and §6.

**AI use:** ChatGPT to clarify the research question (Milestone 1). Claude Code to help write and review the Milestone 4 code. I ran every script, tested the September check by hand, and reviewed every change before it was committed.
