# Refit vs the ACTUAL live Ŝ (logged v2rb_shat), same proxy PnL — do not deploy
Live rows from get_round_data lack ~50 model inputs (forecaster runs l1/l9/l17, gas/coal/CO2, revisions, outage notices),
so the live model cannot simply be retrained; the tested refit is a reduced model. Against the logged live Ŝ (171 days):
- w1 − live: all −21k (t −0.05), ex-top5 −506k; <Jul −167k; Jul+ +145k (t 0.56), ex-top5 −259k
- reduced base − live: all −201k (t −0.56)
- Jul+ hourly sign hit: live 0.481, w1 0.481 — retraining does not fix the coin-flip.
Script: vs_live.py (needs /tmp/sfvm/v2rb_shat.jsonl, /tmp/sfrefit).
