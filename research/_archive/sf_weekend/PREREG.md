# sf_weekend PREREG (written before any run, 2026-11-28)
Motivation: research/sf_losses_q4/REPORT.md — live 09-04..10-27 weekends −251k, Sundays −236k; weekend Ŝ corr −0.10.
Variants (size multiplier on live v2rs sizing @60 MW, UTC delivery day of week): sun05 (Sun ×0.5), sun0 (Sun ×0),
wkd05 (Sat+Sun ×0.5), wkd0 (Sat+Sun ×0). Exactly these 4, no others.
Harness: research/sf60_conf/conf.py (hist 550 d base ≈7.89M, live replay).
PASS (each variant): hist paired daily t ≥ 2 AND hist ex-top5 Δ > 0 AND live replay Δ ≥ 0.
Also reported (descriptive): hist base PnL weekend vs weekday per year.
