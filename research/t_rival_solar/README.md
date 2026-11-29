# t_rival_solar: MCM reconstruction and the solar-bias regime (research only)
Scripts: load.py (data), recon.py (block books), sig.py and prov.py (MCM signal hunt), solar.py (Q2 plus pre-registered C1–C3). Outputs: out_*.txt.
- MCM is a day-direction trader: near-full short on 03-07 and 03-12, near-full long on 03-15. The block fit [-180,-180,+133,-178] (R2 0.49, n 11) is an average and not the real book. No gate-legal feature reproduces its sign: the best is sdev at corr 0.62 on 11 days, which is not significant.
- C2 (lag-2 3-day solar bias, -12 MW/GW, profile-weighted, ±60): R2x3 +589 t1.6, R3 +855 t1.9, new60 +286, ex5 +314, combined z 2.43. Placebo z -0.25. Linear proxy only; no curve re-clear was run.
- C1 (b7) and C3 (clear-sky saturation) are KILL.
