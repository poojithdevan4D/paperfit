# paperfit/rank.py — learn what this lab cares about from its own decisions.
#
# Approach follows ASReview (Van de Schoot et al.), which reports up to ~95%
# screening-burden reduction on systematic reviews using TF-IDF + Naive Bayes.
# No LLM, no API, runs in milliseconds on a laptop — which is what keeps this
# tool free.
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Ranked:
    paper_id: str
    title: str
    probability: float
    basis: str


class RelevanceRanker:
    """Active learning over screening decisions.

    Train on (text, kept?) pairs from the ledger; score unseen papers by the
    probability the lab would keep them. Retrain after every new decision.
    """

    MIN_EXAMPLES = 6          # below this, the model is noise
    MIN_PER_CLASS = 2

    def __init__(self):
        self.model = None
        self.vec = None
        self.n_train = 0

    def fit(self, texts: list[str], kept: list[bool]) -> bool:
        """Returns False when there is not enough signal to be worth using."""
        if len(texts) < self.MIN_EXAMPLES:
            return False
        if sum(kept) < self.MIN_PER_CLASS or (len(kept) - sum(kept)) < self.MIN_PER_CLASS:
            return False
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.naive_bayes import MultinomialNB

        self.vec = TfidfVectorizer(max_features=20000, ngram_range=(1, 2),
                                   stop_words="english", sublinear_tf=True)
        X = self.vec.fit_transform(texts)
        self.model = MultinomialNB(alpha=0.1)
        self.model.fit(X, [int(k) for k in kept])
        self.n_train = len(texts)
        return True

    def rank(self, items: list[tuple[str, str, str]]) -> list[Ranked]:
        """items: (paper_id, title, text) -> sorted most-relevant first."""
        if self.model is None:
            # Untrained: preserve input order rather than inventing a ranking.
            return [Ranked(i, t, 0.5, "untrained - no decisions yet")
                    for i, t, _ in items]
        X = self.vec.transform([txt for _, _, txt in items])
        probs = self.model.predict_proba(X)[:, 1]
        out = [Ranked(i, t, float(p), f"learned from {self.n_train} decisions")
               for (i, t, _), p in zip(items, probs)]
        return sorted(out, key=lambda r: -r.probability)

    def informative_terms(self, n: int = 12) -> list[tuple[str, float]]:
        """What the model thinks 'relevant' looks like — keeps it auditable."""
        if self.model is None:
            return []
        import numpy as np
        names = self.vec.get_feature_names_out()
        delta = self.model.feature_log_prob_[1] - self.model.feature_log_prob_[0]
        idx = np.argsort(delta)[-n:][::-1]
        return [(names[i], float(delta[i])) for i in idx]
