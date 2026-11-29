# s_copy_leaders — pre-registration (written before any result, 2026-11-29)
Inferred book: for delivery day D, fit rival daily PnL y_d on 5 block spread sums X_db (blocks 00-05,06-07,08-15,16-19,20-23)
over days D-21..D-2 (20 days), ridge λ = 0.1·mean(diag XᵀX), bounds |q_b| ≤ 180 (lsq_linear on augmented system).
Leg: dq_h = clip(q_live + f·q̂_b(h), ±180) − q_live, f = 0.25. Configs:
- CP_EQF: rival = Els Quantre Fantàstics
- CP_G2: rival = 2Good2BeTrue
- CP_TOP3: mean of q̂ of EQF, 2Good2BeTrue, Meow
Scored as increment over the live net: curve re-clear summer 2027 (k 0.02/0.028), linear proxy K 0.0195/0.03 on R3a (2026-12..2027-09) and 2028-02..04-25.
Placebo: team PnL series circularly shifted by k days (19 shifts, 5..59 step 3) before fitting.
(2) rank game: 150-day bootstrap (block 5 d) of (us+inc − eqf + Δeqf), start gap 0. (3) hurt-them arithmetic from inferred EQF book.
