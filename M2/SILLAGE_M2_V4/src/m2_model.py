"""M2 V4 - modèle vierge, politique V3.1/V3.2 inchangée.

Les features et le score sont une reproduction des modules historiques :
  sillage_v2/features.py + sillage_m2_v3_hybride_gt150.py +
  sillage_m2_v31_binaire_gt150.py.
Aucun label ne doit être utilisé par fit().
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

BASE_FEATURES = [
    "med_peak_concentration", "med_recent_to_peak", "med_active_fraction",
    "med_longest_active_run", "med_end_vs_start", "med_stability",
    "med_recent_vs_history",
]
DERIVED_FEATURES = [
    "med_recent_3_vs_12", "med_early_to_late", "med_peak_age_fraction",
    "med_recent_volatility",
]
FEATURE_COLUMNS = BASE_FEATURES + DERIVED_FEATURES
CLASSES = ["buzz", "tendance"]
MIN_MONTHS = 24
RANDOM_STATE = 42
POLICY_VERSION = "fixed_V3_1_weights_kmeans_silhouette"  # politique préexistante
REQUIRED_COLUMNS = ("topic_id", "country_iso2", "period_start", "value")


def normalize_input(raw: pd.DataFrame, *, reject_synthetic: bool = True) -> pd.DataFrame:
    """Accepte tout CSV ayant les 4 colonnes contractuelles et des indices 0..100.

    Les champs de provenance sont facultatifs pour la prédiction sur de nouveaux
    concepts. Aucune date, aucun pays, aucun topic n'est codé en dur.
    """
    missing = set(REQUIRED_COLUMNS) - set(raw.columns)
    if missing:
        raise ValueError(f"Colonnes obligatoires absentes : {sorted(missing)}")
    d = raw.copy()
    for col in ("topic_id", "country_iso2"):
        if d[col].isna().any() or d[col].astype(str).str.strip().eq("").any():
            raise ValueError(f"Identifiants absents ou vides : {col}")
    d["topic_id"] = d["topic_id"].astype(str).str.strip()
    d["country_iso2"] = d["country_iso2"].astype(str).str.strip().str.upper()
    if d.country_iso2.eq("WORLD").any():
        raise ValueError("La zone WORLD est un agrégat et ne doit pas être traitée comme un pays")
    d["date"] = pd.to_datetime(d["period_start"], errors="raise")
    if not d.date.dt.day.eq(1).all() or d.date.isna().any():
        raise ValueError("period_start doit être une date mensuelle, au premier jour du mois")
    d["value"] = pd.to_numeric(d["value"], errors="raise")
    if not np.isfinite(d.value.to_numpy(dtype=float)).all() or not d.value.between(0, 100).all():
        raise ValueError("value doit être numérique, fini et entre 0 et 100")
    if d.duplicated(["topic_id", "country_iso2", "date"]).any():
        raise ValueError("Doublons topic_id/country_iso2/period_start")
    if reject_synthetic and "is_synthetic" in d:
        if not d.is_synthetic.astype(str).str.strip().str.lower().eq("false").all():
            raise ValueError("Des lignes synthétiques sont présentes : refus de mélanger réel et synthétique")
    if "normalization_scope_id" in d:
        if d.groupby(["topic_id", "country_iso2"]).normalization_scope_id.nunique().gt(1).any():
            raise ValueError("normalization_scope_id varie dans une même série")
    return d


def _longest_run(mask: np.ndarray) -> int:
    best = cur = 0
    for flag in mask:
        cur = cur + 1 if bool(flag) else 0
        best = max(best, cur)
    return best


def _one_market_features(x: np.ndarray) -> dict[str, float]:
    """Reprise exacte des 7 features V2 + 4 features dérivées V3."""
    if len(x) < MIN_MONTHS:
        raise ValueError("Moins de 24 mois d'historique")
    total = float(x.sum())
    peak = max(float(x.max()), 1.0)
    early = float(np.mean(x[:min(12, len(x))]))
    recent = float(np.mean(x[-min(12, len(x)):]))
    overall = float(np.mean(x))
    q75 = float(np.percentile(x, 75))
    sigma = float(np.std(x))
    active = x >= 10.0
    prior12 = float(np.mean(x[-24:-12]))
    recent3 = float(np.mean(x[-3:]))
    return {
        "med_peak_concentration": float(np.sort(x)[-min(6, len(x)):].sum() / max(total, 1.0)),
        "med_recent_to_peak": float(recent / peak),
        "med_active_fraction": float(active.mean()),
        "med_longest_active_run": float(_longest_run(active) / len(x)),
        "med_end_vs_start": float(np.clip((recent - early) / max(early, 5.0), -2, 5)),
        "med_stability": float(1.0 / (1.0 + sigma / max(overall, 5.0))),
        "med_recent_vs_history": float(np.clip((recent - q75) / max(q75, 5.0), -2, 5)),
        "med_recent_3_vs_12": float(np.clip((recent3 - recent) / max(recent, 5.0), -2.0, 5.0)),
        "med_early_to_late": float(np.clip((recent - prior12) / max(prior12, 5.0), -2.0, 5.0)),
        "med_peak_age_fraction": float((len(x)-1-int(np.argmax(x))) / max(len(x)-1, 1)),
        "med_recent_volatility": float(np.std(x[-12:]) / max(recent, 5.0)),
    }


def extract_features(raw: pd.DataFrame, cutoff: pd.Timestamp | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Un vecteur par concept, médiane des pays aux séries consécutives >=24 mois.

    Aucun label, aucune cible future; aucune imputation silencieuse.
    """
    if cutoff is None:
        cutoff = raw.date.max()
    cutoff = pd.Timestamp(cutoff)
    prefix = raw.loc[raw.date <= cutoff]
    rows, audit = [], []
    for topic, gtopic in prefix.groupby("topic_id", sort=True):
        per_market = []
        n_obs = 0
        for country, g in gtopic.groupby("country_iso2", sort=True):
            g = g.sort_values("date")
            dates = g.date.to_numpy(dtype="datetime64[ns]")
            expected = pd.date_range(g.date.iloc[0], g.date.iloc[-1], freq="MS").to_numpy(dtype="datetime64[ns]")
            if len(g) < MIN_MONTHS or not np.array_equal(dates, expected):
                continue
            # Même calcul et agrégation que les scripts V3.1 / V3.2.
            per_market.append(_one_market_features(g.value.to_numpy(dtype=float)))
            n_obs += len(g)
        if not per_market:
            audit.append({"topic_id": topic, "cutoff": cutoff.strftime("%Y-%m"),
                          "status": "EXCLU_SERIE_INCOMPLETE", "n_countries": 0})
            continue
        medians = {c: float(np.median([m[c] for m in per_market])) for c in FEATURE_COLUMNS}
        rows.append({"topic_id": topic, "cutoff": cutoff.strftime("%Y-%m"),
                     "n_countries": len(per_market), "n_observations": n_obs, **medians})
        audit.append({"topic_id": topic, "cutoff": cutoff.strftime("%Y-%m"),
                      "status": "OK_1_PAYS" if len(per_market) == 1 else "OK",
                      "n_countries": len(per_market)})
    f = pd.DataFrame(rows)
    a = pd.DataFrame(audit)
    if not f.empty and not np.isfinite(f[FEATURE_COLUMNS].to_numpy(float)).all():
        raise ValueError("Une ou plusieurs caractéristiques ne sont pas finies")
    return f, a


def individual_score(features: pd.DataFrame) -> np.ndarray:
    clip = lambda x: np.clip(x, 0.0, 1.0)
    active = clip(features.med_active_fraction.to_numpy(float))
    near = clip(features.med_recent_to_peak.to_numpy(float))
    concentration = clip(features.med_peak_concentration.to_numpy(float))
    stability = clip(features.med_stability.to_numpy(float))
    trend = clip((features.med_recent_3_vs_12.to_numpy(float) + .50)/1.50)
    recent_support = clip((features.med_recent_vs_history.to_numpy(float) + .50)/1.50)
    return (.35*active + .27*near + .14*(1-concentration) + .10*stability
            + .08*trend + .06*recent_support)


def profile(row: pd.Series) -> str:
    active = float(row["med_active_fraction"])
    near = float(row["med_recent_to_peak"])
    recent = float(row["med_recent_vs_history"])
    concentration = float(row["med_peak_concentration"])
    recent3 = float(row["med_recent_3_vs_12"])
    if active >= .55 and near >= .45:
        return "persistance_observee"
    if recent3 >= .25 and near >= .20:
        return "acceleration_recente"
    if near < .25 and (concentration >= .15 or active < .3):
        return "pic_suivi_repli_probable"
    if active < .20 and near < .25:
        return "faible_attention"
    if recent > .20 and near >= .25:
        return "interet_recent_soutenu"
    return "profil_incertain"


@dataclass
class M2V4:
    """Objet vierge avant fit ; ne pas appeler predict avant fit."""
    scaler: StandardScaler | None = None
    kmeans: KMeans | None = None
    cluster_means: dict[int, float] | None = None
    k_diagnostic: dict | None = None

    @property
    def is_fitted(self) -> bool:
        return self.scaler is not None and self.kmeans is not None and self.cluster_means is not None

    def fit(self, train_features: pd.DataFrame) -> "M2V4":
        if self.is_fitted:
            raise RuntimeError("Modèle déjà entraîné : créer un nouvel objet M2V4")
        if "reference_label" in train_features.columns or "label" in train_features.columns:
            raise ValueError("Aucun label autorisé en entraînement non supervisé")
        if len(train_features) < 8:
            raise ValueError("Au moins 8 concepts nécessaires pour KMeans")
        x = train_features[FEATURE_COLUMNS].to_numpy(float)
        if not np.isfinite(x).all():
            raise ValueError("Données d'entraînement non finies")
        scaler = StandardScaler().fit(x)
        z = scaler.transform(x)
        candidates = []
        for k in range(2, min(7, len(x)-1)):
            km = KMeans(n_clusters=k, n_init=20, random_state=RANDOM_STATE).fit(z)
            ids = km.labels_
            if np.bincount(ids, minlength=k).min() < 2:
                continue
            candidates.append({"k": k, "silhouette": float(silhouette_score(z, ids))})
        if not candidates:
            raise ValueError("Aucun KMeans admissible avec au moins 2 concepts par cluster")
        chosen = sorted(candidates, key=lambda row: (-row["silhouette"], row["k"]))[0]
        km = KMeans(n_clusters=chosen["k"], n_init=20, random_state=RANDOM_STATE).fit(z)
        personal = individual_score(train_features)
        means = {int(c): float(personal[km.labels_ == c].mean()) for c in range(chosen["k"])}
        self.scaler = scaler
        self.kmeans = km
        self.cluster_means = means
        self.k_diagnostic = {"chosen_k": int(chosen["k"]), "candidates": candidates}
        return self

    def predict(self, features: pd.DataFrame) -> pd.DataFrame:
        if not self.is_fitted:
            raise RuntimeError("M2 V4 non entraîné : lancer train avant predict")
        if features.empty:
            raise ValueError("Aucun concept évaluable dans ce fichier")
        z = self.scaler.transform(features[FEATURE_COLUMNS].to_numpy(float))
        assigned = self.kmeans.predict(z)
        personal = individual_score(features)
        prior = np.asarray([self.cluster_means[int(k)] for k in assigned], dtype=float)
        score = .80 * personal + .20 * prior
        distances = self.kmeans.transform(z)
        assigned_dist = distances[np.arange(len(z)), assigned]
        alternative = np.partition(distances, 1, axis=1)[:, 1]
        margin = (alternative - assigned_dist) / np.maximum(alternative, 1e-9)
        out = features.copy()
        out["cluster_id"] = assigned
        out["profil_temporel"] = [profile(row) for _, row in out.iterrows()]
        out["score_orientation_non_calibre"] = np.round(score, 6)
        out["classification"] = np.where(score >= .50, "tendance", "buzz")
        out["distance_seuil_binaire"] = np.round(np.abs(score-.50), 6)
        out["cluster_margin_non_calibree"] = np.round(margin, 6)
        flagged = (np.abs(score-.50) < .10) | (margin < .08) | (out.n_countries.to_numpy(int) < 2)
        out["decision_status"] = np.where(flagged, "A_REVOIR", "HEURISTIQUE_EXPLORATOIRE")
        out["score_est_probabilite"] = False
        out["method"] = "regles_fixes_80pct_et_profil_cluster_20pct"
        return out
