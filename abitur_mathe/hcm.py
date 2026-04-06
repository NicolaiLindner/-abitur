"""
Hierarchisches Kompositionsmodell (HCM): Skill-Split (Core/Transfer) + Themen-Budgets.
Mock-Daten orientieren sich an ANA/GEO/STO und typischen BE-Strukturen; Backtest 2024/2025.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

CATEGORIES = ["ANA", "GEO", "STO"]

TAGS: dict[str, dict[str, list[str]]] = {
    "ANA": {
        "Core": [
            "Integralrechnung",
            "Differentialrechnung",
            "Umkehrfunktion",
            "Asymptoten/Polstellen",
        ],
        "Transfer": ["Argumentation/Beweis", "Modellierung/Interpretation"],
    },
    "GEO": {
        "Core": ["Vektorgeometrie/Ebenen/Kugel"],
        "Transfer": ["Argumentation/Beweis", "Modellierung/Interpretation"],
    },
    "STO": {
        "Core": [
            "Binomialverteilung/Bernoulli",
            "Hypothesentest",
            "Baumdiagramm/Vierfeldertafel",
        ],
        "Transfer": ["Argumentation/Beweis", "Modellierung/Interpretation"],
    },
}

BUDGETS: dict[str, int] = {"ANA": 60, "GEO": 30, "STO": 30}


def build_mock_dataframe(seed: int | None = 42) -> pd.DataFrame:
    if seed is not None:
        np.random.seed(seed)
    mock_rows: list[dict] = []
    for y in range(2010, 2026):
        for cat in CATEGORIES:
            transfer_ratio = float(np.clip(np.random.normal(0.35, 0.15), 0.1, 0.7))
            if y == 2024 and cat == "GEO":
                transfer_ratio = 0.8
            if y == 2023 and cat == "STO":
                transfer_ratio = 0.7

            budget = BUDGETS[cat]
            transfer_budget = int(budget * transfer_ratio)
            core_budget = budget - transfer_budget

            core_shares = np.random.dirichlet(np.ones(len(TAGS[cat]["Core"])))
            for i, t in enumerate(TAGS[cat]["Core"]):
                pts = int(core_budget * core_shares[i])
                mock_rows.append(
                    {"year": y, "category": cat, "skill": "Core", "topic": t, "points": pts}
                )

            trans_shares = np.random.dirichlet(np.ones(len(TAGS[cat]["Transfer"])))
            for i, t in enumerate(TAGS[cat]["Transfer"]):
                pts = int(transfer_budget * trans_shares[i])
                mock_rows.append(
                    {"year": y, "category": cat, "skill": "Transfer", "topic": t, "points": pts}
                )

    return pd.DataFrame(mock_rows)


def hare_niemeyer(weights: np.ndarray, budget: int) -> np.ndarray:
    """Verteilt ein Budget exakt nach Gewichten (Hare-Niemeyer / Quotenverfahren)."""
    w = np.asarray(weights, dtype=float)
    if w.size == 0:
        return np.array([], dtype=int)
    if np.sum(w) == 0:
        w = np.ones_like(w)
    scaled = (w / np.sum(w)) * budget
    rounded = np.floor(scaled).astype(int)
    diff = int(budget - int(np.sum(rounded)))
    if diff > 0:
        order = np.argsort(scaled - rounded)
        for idx in order[-diff:]:
            rounded[idx] += 1
    return rounded


def predict_hcm(train_df: pd.DataFrame, _target_year: int) -> pd.DataFrame:
    # _target_year: für spätere Erweiterungen (z. B. jahresspezifischer Trend)
    predictions: list[dict] = []

    for cat in CATEGORIES:
        budget = BUDGETS[cat]
        cat_df = train_df[train_df["category"] == cat]
        if cat_df.empty:
            continue

        yearly_skill = cat_df.groupby(["year", "skill"])["points"].sum().unstack(fill_value=0)
        for col in ("Core", "Transfer"):
            if col not in yearly_skill.columns:
                yearly_skill[col] = 0

        yearly_skill["transfer_ratio"] = yearly_skill["Transfer"] / budget
        hist_ratios = yearly_skill["transfer_ratio"].values[-3:]
        if len(hist_ratios) >= 3:
            pred_transfer_ratio = float(np.average(hist_ratios, weights=[0.2, 0.3, 0.5]))
        elif len(hist_ratios) > 0:
            pred_transfer_ratio = float(np.mean(hist_ratios))
        else:
            pred_transfer_ratio = 0.35

        pred_transfer_budget = int(np.round(budget * pred_transfer_ratio))
        pred_core_budget = budget - pred_transfer_budget

        for skill, skill_budget in (("Core", pred_core_budget), ("Transfer", pred_transfer_budget)):
            skill_df = cat_df[cat_df["skill"] == skill]
            yearly_topics = skill_df.groupby(["year", "topic"])["points"].sum().unstack(fill_value=0)
            topic_names = TAGS[cat][skill]
            topic_weights: list[float] = []

            for t in topic_names:
                if t in yearly_topics.columns:
                    hist_pts = yearly_topics[t].values[-3:]
                    if len(hist_pts) >= 3:
                        weight = float(np.average(hist_pts, weights=[0.2, 0.3, 0.5]))
                    elif len(hist_pts) > 0:
                        weight = float(np.mean(hist_pts))
                    else:
                        weight = 0.1
                else:
                    weight = 0.1
                topic_weights.append(weight)

            final_pts = hare_niemeyer(np.array(topic_weights), skill_budget)
            for i, t in enumerate(topic_names):
                predictions.append(
                    {
                        "Kategorie": cat,
                        "Kompetenz": skill,
                        "Thema": t,
                        "Prognose_BE": int(final_pts[i]),
                    }
                )

    return pd.DataFrame(predictions)


def run_backtest(
    df: pd.DataFrame | None = None,
    target_years: tuple[int, ...] = (2024, 2025),
) -> pd.DataFrame:
    if df is None:
        df = build_mock_dataframe()

    print("=" * 65)
    print(" HCM BACKTESTING (Hierarchical Compositional Model)")
    print("=" * 65)

    results_summary: list[dict] = []

    for target_year in target_years:
        train_df = df[df["year"] < target_year]
        actual_df = df[df["year"] == target_year]

        pred_df = predict_hcm(train_df, target_year)

        merged = pd.merge(
            actual_df[["category", "skill", "topic", "points"]],
            pred_df,
            left_on=["category", "skill", "topic"],
            right_on=["Kategorie", "Kompetenz", "Thema"],
            how="outer",
        ).fillna(0)

        merged["Abweichung"] = (merged["points"] - merged["Prognose_BE"]).abs()

        print(f"\n--- KLAUSUR {target_year} ---")
        top_errors = merged.sort_values("Abweichung", ascending=False).head(4)
        print("Größte Abweichungen:")
        for _, r in top_errors.iterrows():
            print(
                f"  -> {r['Kategorie']} {r['Thema']} ({r['Kompetenz']}): "
                f"Echte {int(r['points'])} BE vs. HCM {int(r['Prognose_BE'])} BE "
                f"(Fehler: {int(r['Abweichung'])})"
            )

        core_mask = merged["skill"] == "Core"
        trans_mask = merged["skill"] == "Transfer"
        mae_core = float(merged.loc[core_mask, "Abweichung"].mean()) if core_mask.any() else 0.0
        mae_transfer = (
            float(merged.loc[trans_mask, "Abweichung"].mean()) if trans_mask.any() else 0.0
        )
        mae_total = float(merged["Abweichung"].mean())

        print(f"\nMAE Core (Rechnen):     {mae_core:.1f} Punkte")
        print(f"MAE Transfer (Beweise): {mae_transfer:.1f} Punkte")
        print(f"MAE Gesamt:             {mae_total:.1f} Punkte")

        results_summary.append(
            {
                "Jahr": target_year,
                "MAE_Core": mae_core,
                "MAE_Transfer": mae_transfer,
                "MAE_Total": mae_total,
            }
        )

    print("\n" + "=" * 65)
    print(" ZUSAMMENFASSUNG")
    print("=" * 65)
    summary_df = pd.DataFrame(results_summary)
    print(summary_df.to_string(index=False))
    return summary_df


def main() -> int:
    run_backtest()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
