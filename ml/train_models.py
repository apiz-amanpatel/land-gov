"""Train the decision-support models on public PARIVESH records (ODbL 1.0).

Data:  git clone https://github.com/planemad/india-environmental-approvals
Run:   python ml/train_models.py <clone>/csv backend/app/ml_models
Only fields known when a proposal is filed are used. Fields whose fill rate depends
on the outcome (Category, Project Category, its code, Organization Legal Status,
form type) are excluded on purpose.
"""
import glob, json, sys
from datetime import date
import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.decomposition import TruncatedSVD
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression, SGDClassifier
from sklearn.metrics import (accuracy_score, average_precision_score, brier_score_loss,
                             f1_score, roc_auc_score)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OrdinalEncoder

SEED = 42
NUM = ["log_land", "log_cost", "log_forest", "month"]
CAT = ["authority", "sector", "state_code", "proposal_type", "shape", "violation", "litigation"]
TEXT = "text"


def outcome(s: str) -> str:
    s = s.lower()
    if not s or any(k in s for k in ("delist", "removed", "withdraw", "pulled back")):
        return "unknown"
    if "reject" in s or "returned in present form" in s:
        return "rejected"
    if s in ("granted", "ec_granted") or any(k in s for k in (
            "ec granted", "tor granted", "standard tor", "stage-ii accorded",
            "final diversion order", "crz granted", "approval granted", "wildlife granted")):
        return "granted"
    return "open"


def load(folder: str) -> pd.DataFrame:
    frames = [pd.read_csv(f, dtype=str, keep_default_na=False).assign(state_code=f.rsplit("_", 1)[1][:-4])
              for f in sorted(glob.glob(f"{folder}/Projects_*.csv"))]
    raw = pd.concat(frames, ignore_index=True).drop_duplicates("ID")
    num = lambda c: pd.to_numeric(raw[c], errors="coerce").clip(lower=0).fillna(0)
    parts = raw["Proposal Number"].str.split("/")
    df = pd.DataFrame({
        "id": raw["ID"], "state_code": raw["state_code"],
        "district": raw["District"].str.strip().str.title(),
        "authority": parts.str[0].fillna(""), "sector": parts.str[2].fillna(""),
        "proposal_type": raw["Proposal Type"].replace("Expanstion", "Expansion"),
        "shape": raw["Shape of Project"], "violation": raw["Violation Involved"],
        "litigation": raw["Litigation Pending"],
        "land_ha": num("Project Land Requirement (Hectares)"), "cost_lakhs": num("Total Cost (Lakhs)"),
        "forest_ha": num("Existing Forest Land") + num("Additional Forest Land"),
        "text": raw["Project Description"].str.slice(0, 300),
        "app": pd.to_datetime(raw["Application Date"].str[:10], errors="coerce"),
        "decided": pd.to_datetime(raw["Grant Date"].str[:10], errors="coerce"),
        "outcome": raw["Last Visible Status"].map(outcome),
    })
    df.loc[~df.authority.isin(["SIA", "IA", "FP"]), "authority"] = "OTHER"
    df.loc[df.authority == "FP", "sector"] = "FOREST"
    top = df.sector.value_counts().head(30).index
    df.loc[~df.sector.isin(top), "sector"] = "OTHER"
    df["log_land"], df["log_cost"] = np.log1p(df.land_ha), np.log1p(df.cost_lakhs)
    df["log_forest"], df["month"] = np.log1p(df.forest_ha), df.app.dt.month
    df["days"] = (df.decided - df.app).dt.days
    return df[df.app.notna()].reset_index(drop=True)


def classifier() -> Pipeline:
    text = Pipeline([("tfidf", TfidfVectorizer(max_features=4000, min_df=5, ngram_range=(1, 2))),
                     ("svd", TruncatedSVD(32, random_state=SEED))])
    pre = ColumnTransformer([
        ("num", "passthrough", NUM),
        ("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1), CAT),
        ("txt", text, TEXT)])
    return Pipeline([("pre", pre), ("gb", HistGradientBoostingClassifier(
        max_iter=250, learning_rate=0.06, max_leaf_nodes=31, min_samples_leaf=80,
        l2_regularization=1.0, random_state=SEED))])


def scores(y, p) -> dict:
    return {"n": int(len(y)), "positive_rate": round(float(np.mean(y)), 4),
            "auc": round(float(roc_auc_score(y, p)), 4) if 0 < np.mean(y) < 1 else None,
            "brier": round(float(brier_score_loss(y, p)), 4),
            "mean_predicted": round(float(np.mean(p)), 4)}


def group_baseline(train, y, test) -> np.ndarray:
    """Smoothed historical rate for the same sector and state."""
    t = train.assign(y=y)
    g = t.groupby(["sector", "state_code"]).y.agg(["sum", "count"])
    rate = ((g["sum"] + 20 * t.y.mean()) / (g["count"] + 20)).to_dict()
    return np.array([rate.get(k, t.y.mean()) for k in zip(test.sector, test.state_code)])


def evaluate(train, ytr, test, yte, negative_is_rare=False) -> tuple[Pipeline, dict]:
    model = classifier().fit(train, ytr)
    p, base = model.predict_proba(test)[:, 1], group_baseline(train, ytr, test)
    card = {"train_rows": len(train), "test": scores(yte, p), "baseline_sector_state": scores(yte, base),
            "train_period": [str(train.app.min().date()), str(train.app.max().date())],
            "test_period": [str(test.app.min().date()), str(test.app.max().date())]}
    mp = (test.state_code == "23").to_numpy()
    ind = mp & (test.district == "Indore").to_numpy()
    for name, mask in (("madhya_pradesh", mp), ("indore", ind)):
        if mask.sum() >= 30:
            card[name] = scores(yte[mask], p[mask])
    if negative_is_rare:
        card["rare_class_average_precision"] = round(float(average_precision_score(yte, p)), 4)
        card["rare_class_prevalence"] = round(float(np.mean(yte)), 4)
    edges = np.quantile(p, np.linspace(0, 1, 6))
    idx = np.clip(np.searchsorted(edges, p, side="right") - 1, 0, 4)
    card["calibration"] = [{"predicted": round(float(p[idx == i].mean()), 3),
                            "observed": round(float(yte[idx == i].mean()), 3), "n": int((idx == i).sum())}
                           for i in range(5) if (idx == i).any()]
    card["beats_baseline"] = bool(card["test"]["auc"] > card["baseline_sector_state"]["auc"] + 0.01)
    return model, card


def main(folder: str, out: str) -> None:
    df = load(folder)
    snapshot = df.app.max()
    cards: dict = {"data": {"source": "PARIVESH via github.com/planemad/india-environmental-approvals",
                            "licence": "ODbL 1.0", "rows": len(df), "snapshot": str(snapshot.date()),
                            "outcomes": df.outcome.value_counts().to_dict(),
                            "trained_on": str(date.today())}}
    known = df[(df.outcome != "unknown") & (df.authority != "OTHER")]

    for horizon in (180, 365):
        gap = pd.Timedelta(days=horizon)
        cohort = known[known.app <= snapshot - gap].sort_values("app")
        cut = cohort.app.quantile(0.75)
        test = cohort[cohort.app > cut]
        train = cohort[cohort.app <= cut - gap]   # purge: labels were observable before the test period
        if len(train) < 5000:                     # short history: fall back to a plain time split
            train, purged = cohort[cohort.app <= cut], False
        else:
            purged = True
        label = lambda d: ((d.outcome == "granted") & d.days.between(0, horizon)).astype(int).to_numpy()
        model, card = evaluate(train, label(train), test, label(test))
        card["purged_split"] = purged
        # sensitivity: what if delisted records counted as "not granted"?
        every = df[(df.authority != "OTHER") & (df.app > cut) & (df.app <= snapshot - gap)]
        card["auc_if_delisted_counted_as_not_granted"] = round(float(
            roc_auc_score(label(every), model.predict_proba(every)[:, 1])), 4)
        cards[f"grant_within_{horizon}"] = card

    decided = known[known.outcome.isin(["granted", "rejected"])].sort_values("app")
    k = int(len(decided) * 0.8)
    train, test = decided.iloc[:k], decided.iloc[k:]
    y = lambda d: (d.outcome == "rejected").astype(int).to_numpy()
    model, cards["rejection_risk"] = evaluate(train, y(train), test, y(test), negative_is_rare=True)
    joblib.dump(model, f"{out}/rejection.joblib", compress=3)

    # sector auto-tagging from the description
    d = df[(df.authority != "FP") & (df.sector != "OTHER") & (df.text.str.len() > 3)].sort_values("app")
    k = int(len(d) * 0.8)
    tagger = Pipeline([("tfidf", TfidfVectorizer(max_features=20000, min_df=3, ngram_range=(1, 2))),
                       ("lr", SGDClassifier(loss="log_loss", alpha=1e-5, random_state=SEED))])
    tagger.fit(d.text.iloc[:k], d.sector.iloc[:k])
    pred = tagger.predict(d.text.iloc[k:])
    major = d.sector.iloc[:k].mode()[0]
    cards["sector_tagger"] = {"train_rows": k, "test_rows": len(d) - k,
                              "accuracy": round(float(accuracy_score(d.sector.iloc[k:], pred)), 4),
                              "macro_f1": round(float(f1_score(d.sector.iloc[k:], pred, average="macro")), 4),
                              "majority_class_accuracy": round(float((d.sector.iloc[k:] == major).mean()), 4)}
    joblib.dump(tagger, f"{out}/sector_tagger.joblib", compress=3)

    # the historical rate beat the ML model for approval time, so it is what gets served
    rates: dict = {}
    for horizon in (180, 365):
        c = known[known.app <= snapshot - pd.Timedelta(days=horizon)]
        hit = ((c.outcome == "granted") & c.days.between(0, horizon)).astype(int)
        for keys, g in hit.groupby([c.state_code, c.sector]):
            rates.setdefault("|".join(keys), {})[str(horizon)] = [round(float(g.mean()), 4), int(len(g))]
        rates.setdefault("all", {})[str(horizon)] = [round(float(hit.mean()), 4), int(len(hit))]
    with open(f"{out}/approval_rates.json", "w") as f:
        json.dump(rates, f)
    cards["serving"] = {"approval_time": "historical rate by state and sector (beat the ML model)",
                        "rejection_risk": "gradient boosting", "sector": "text classifier"}

    with open(f"{out}/model_cards.json", "w") as f:
        json.dump(cards, f, indent=1)
    print(json.dumps(cards, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
