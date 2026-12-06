"""Walk-forward backtest of P(TB >= 2) for starting hitters, 2024 and 2025.

  test 2024: fit on 2023            (2022 = feature warm-up only)
  test 2025: fit on 2023-2024

Models
  mbase      mechanistic base, unfitted (per-PA single/XBH probs x P(n PAs))
  logit      logistic on logit(mbase) + a few context terms
  gbm        HistGradientBoosting on the full prior-only feature set, then
             isotonic-free: calibrated only through its own log-loss fit
Baselines
  base_rate  training-season rate (no information)
  slot       training-season rate by lineup slot
  best_hitter  hitter's shrunk prior TB/PA only ("bet the best hitter")

Headline metric follows PVD's rule: top-N hit rate over the season (N=500/1000)
with distinct hitters, plus a day-clustered bootstrap vs best_hitter. Calibration
(log loss, Brier, ECE, decile table) is reported for every model.

Run:  python model/build_hitter_games.py && python model/train.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score

from features import build

OUT = Path(__file__).resolve().parent / "reports"

LOGIT_X = ["l_mbase", "l_park_tb", "wind_out", "temp_c"]
GBM_X = [
    "mbase", "exp_pa", "p_b1", "p_xbh", "p_so", "p_bb",
    "bat_b1", "bat_xbh", "bat_so", "bat_bb", "bath_b1", "bath_xbh", "bat_iso", "bat_tbpa",
    "bat_tbpa_15d", "bat_pa_prior",
    "sp_b1", "sp_xbh", "sp_so", "sp_bb", "sp_pa_prior", "sp_bf_per_start",
    "pen_b1", "pen_xbh", "pen_so", "park_b1", "park_xbh",
    "lineup_slot", "is_home", "team_pa_ratio", "platoon_adv",
    "temp_f", "wind_out", "night",
]
SPLITS = {2024: [2023], 2025: [2023, 2024]}


def logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def prep(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["l_mbase"] = logit(df.mbase)
    df["l_park_tb"] = np.log((df.park_b1 * df.lg_b1 + 2.6 * df.park_xbh * df.lg_xbh)
                             / (df.lg_b1 + 2.6 * df.lg_xbh))
    df["temp_c"] = (df.temp_f.fillna(72) - 72) / 10
    return df


def ece(y, p, bins=10):
    q = pd.qcut(p, bins, labels=False, duplicates="drop")
    t = pd.DataFrame(dict(y=y, p=p, q=q)).groupby("q").agg(y=("y", "mean"), p=("p", "mean"), n=("y", "size"))
    return float((t.n * (t.y - t.p).abs()).sum() / t.n.sum()), t


def cal_slope(y, p):
    lr = LogisticRegression(C=1e6).fit(logit(p).reshape(-1, 1), y)
    return float(lr.coef_[0][0]), float(lr.intercept_[0])


def topn(ev, p, ns=(500, 1000)):
    s = ev.assign(p=p).sort_values("p", ascending=False)
    out = {f"top{n}": float(s.head(n).y.mean()) for n in ns}
    out["top1000_hitters"] = int(s.head(1000).batter_id.nunique())
    out["top1000_mean_p"] = float(s.head(1000).p.mean())
    # a board-like daily slate: best 4 per day
    daily = s.groupby("game_date").head(4)
    out["daily_top4"] = float(daily.y.mean())
    out["daily_top4_n"] = int(len(daily))
    return out


def boot_diff(ev, pa, pb, n=1000, B=500, seed=29):
    """Day-clustered bootstrap of top-n hit rate, model b minus model a."""
    rng = np.random.default_rng(seed)
    e = ev.assign(pa=pa, pb=pb)
    days = {d: g for d, g in e.groupby("game_date")}
    keys = np.array(list(days))
    out = []
    for _ in range(B):
        s = pd.concat([days[d] for d in rng.choice(keys, len(keys), replace=True)])
        out.append(s.nlargest(n, "pb").y.mean() - s.nlargest(n, "pa").y.mean())
    o = np.array(out)
    return dict(mean=float(o.mean()), lo=float(np.quantile(o, .025)), hi=float(np.quantile(o, .975)),
                p_gt0=float((o > 0).mean()))


def main():
    OUT.mkdir(exist_ok=True)
    df = prep(build())
    results, cal_tables, preds = {}, {}, []
    for test, train in SPLITS.items():
        tr, ev = df[df.season.isin(train)], df[df.season == test].copy()
        P = {}
        P["base_rate"] = np.full(len(ev), tr.y.mean())
        P["slot"] = ev.lineup_slot.map(tr.groupby("lineup_slot").y.mean()).to_numpy()
        bh = LogisticRegression().fit(logit(tr[["bat_tbpa"]].to_numpy()), tr.y)
        P["best_hitter"] = bh.predict_proba(logit(ev[["bat_tbpa"]].to_numpy()))[:, 1]
        P["mbase"] = ev.mbase.to_numpy()
        lr = LogisticRegression(C=1e4).fit(tr[LOGIT_X], tr.y)
        P["logit"] = lr.predict_proba(ev[LOGIT_X])[:, 1]
        gbm = HistGradientBoostingClassifier(
            max_iter=300, learning_rate=0.03, max_leaf_nodes=15, min_samples_leaf=200,
            l2_regularization=1.0, random_state=0)
        gbm.fit(tr[GBM_X], tr.y)
        P["gbm"] = gbm.predict_proba(ev[GBM_X])[:, 1]

        res = {}
        for name, p in P.items():
            e, tab = ece(ev.y.to_numpy(), p) if name not in ("base_rate",) else (abs(ev.y.mean() - p.mean()), None)
            r = dict(logloss=float(log_loss(ev.y, p)), brier=float(brier_score_loss(ev.y, p)),
                     auc=float(roc_auc_score(ev.y, p)) if name != "base_rate" else 0.5,
                     ece=float(e), mean_p=float(p.mean()))
            if name != "base_rate":
                r["cal_slope"], r["cal_int"] = cal_slope(ev.y.to_numpy(), p)
                r.update(topn(ev, p))
            res[name] = r
            if tab is not None:
                cal_tables[(test, name)] = tab
        # 3+ PA view for an apples-to-apples look at the local model's frame (outcome-conditioned!)
        m3 = ev.pa >= 3
        for name in ("best_hitter", "mbase", "logit", "gbm"):
            res[name]["top1000_3pa_frame"] = topn(ev[m3], P[name][m3.to_numpy()])["top1000"]
        for name in ("mbase", "logit", "gbm"):
            res[name]["boot_vs_best_hitter_top1000"] = boot_diff(ev, P["best_hitter"], P[name])
        res["_n"] = int(len(ev))
        res["_rate"] = float(ev.y.mean())
        results[test] = res
        preds.append(ev[["game_date", "game_id", "batter_id", "batter_name", "team", "opp", "opp_sp_id",
                         "lineup_slot", "pa", "tb", "y"]].assign(**{f"p_{k}": v for k, v in P.items()}))
        if test == 2025:
            imp = pd.Series(lr.coef_[0], index=LOGIT_X)
            res["_logit_coefs"] = imp.round(4).to_dict()

    (OUT / "backtest.json").write_text(json.dumps(results, indent=2))
    pd.concat(preds).to_csv(OUT / "predictions_2024_2025.csv.gz", index=False)
    write_report(results, cal_tables)
    plot(cal_tables)


def write_report(results, cal):
    L = ["# Over 1.5 TB backtest (Retrosheet, starters, walk-forward)", "",
         "Generated by `model/train.py`. Test 2024 fit on 2023; test 2025 fit on 2023-24. "
         "All features use only games before the game date. Starter = true starting pitcher.", ""]
    for test, res in results.items():
        L += [f"## {test}  (n={res['_n']:,}, hit rate {res['_rate']:.1%})", "",
              "| model | logloss | Brier | AUC | ECE | cal slope | top500 | top1000 | hitters | top1000 mean p | daily top4 | top1000 (3+PA frame) |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for name, r in res.items():
            if name.startswith("_"):
                continue
            if "top500" in r:
                L.append(f"| {name} | {r['logloss']:.4f} | {r['brier']:.4f} | {r['auc']:.4f} | {r['ece']:.4f} | "
                         f"{r['cal_slope']:.2f} | {r['top500']:.1%} | {r['top1000']:.1%} | {r['top1000_hitters']} | "
                         f"{r['top1000_mean_p']:.1%} | {r['daily_top4']:.1%} | {r.get('top1000_3pa_frame', float('nan')):.1%} |")
            else:
                L.append(f"| {name} | {r['logloss']:.4f} | {r['brier']:.4f} | 0.5 | {r['ece']:.4f} | | | | | | | |")
        L += ["", "Top-1000 vs best_hitter, day-clustered bootstrap (500 draws):", ""]
        for name in ("mbase", "logit", "gbm"):
            b = res[name]["boot_vs_best_hitter_top1000"]
            L.append(f"- {name}: {b['mean']:+.1%} (95% {b['lo']:+.1%} to {b['hi']:+.1%}), P(>0) {b['p_gt0']:.0%}")
        L += ["", "Calibration deciles (predicted vs actual):", ""]
        for name in ("mbase", "logit", "gbm"):
            t = cal[(test, name)]
            L.append(f"- {name}: " + ", ".join(f"{p:.2f}->{y:.2f}" for p, y in zip(t.p, t.y)))
        L.append("")
    (OUT / "backtest.md").write_text("\n".join(L))
    print("\n".join(L))


def plot(cal):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.6), sharey=True)
    for ax, test in zip(axes, (2024, 2025)):
        ax.plot([0.1, 0.65], [0.1, 0.65], color="#999", lw=1, ls="--")
        for name, c in (("mbase", "#2a6fdb"), ("logit", "#e07b00"), ("gbm", "#1a9e5a")):
            t = cal[(test, name)]
            ax.plot(t.p, t.y, marker="o", color=c, label=name)
        ax.set_title(f"{test} calibration (deciles)")
        ax.set_xlabel("predicted P(TB>=2)")
        ax.grid(alpha=.3)
    axes[0].set_ylabel("actual rate")
    axes[0].legend()
    fig.tight_layout()
    fig.savefig(OUT / "calibration.png", dpi=120)


if __name__ == "__main__":
    main()
