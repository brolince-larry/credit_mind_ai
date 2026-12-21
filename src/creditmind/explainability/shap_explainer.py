"""SHAP explainability utilities for CreditMind AI."""

import shap
import pandas as pd


class CreditRiskExplainer:

    def __init__(self, model, feature_names):
        self.model = model
        self.feature_names = feature_names
        self.explainer = shap.TreeExplainer(model)

    def calculate_shap_values(self, X):
        """Calculate feature contributions."""
        return self.explainer.shap_values(X)

    def get_feature_importance(self, X):
        """Rank features by average absolute SHAP value."""

        shap_values = self.calculate_shap_values(X)

        if isinstance(shap_values, list):
            shap_values = shap_values[-1]

        importance = pd.DataFrame({
            "feature": self.feature_names,
            "importance": abs(shap_values).mean(axis=0)
        })

        return importance.sort_values(
            by="importance",
            ascending=False
        )

    def explain_prediction(self, X):
        """Explain individual customer predictions."""

        shap_values = self.calculate_shap_values(X)

        if isinstance(shap_values, list):
            shap_values = shap_values[-1]

        return shap_values