# thermal_nuc_delay: is a returning NUC outage's post-gate extension predictable at the gate?

Result: no usable signal (FINDINGS.md `nuc-delay-predictability`, KILL of the gated-delay-flag route). Overall AUC 0.587 (95% event-bootstrap 0.462-0.719), archive-H2 0.549, live 0.593; 94 rows, 43 distinct events.

`sf_harness/problems/notice_delay_audit.py` builds one row per (NUC event, delivery day) from the archive `thermal_notices` and the retrospective 2025+ pulls (`thermal_live_attrib`); `sf_harness/strategies/notice_delay_model.py` is a walk-forward ridge logistic. `submit.py` sends the dev job with a job-scoped registry. Run `20261129T010516Z_dev_notice_delay_model_a5c005`.
