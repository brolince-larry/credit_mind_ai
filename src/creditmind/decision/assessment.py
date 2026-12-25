"""Put the model score and policy checks side by side for a loan officer."""
import hashlib
from dataclasses import asdict
from pathlib import Path

from creditmind.policy.engine import PASS, Policy, check_model_risk, run_checks
from creditmind.scoring.service import ScoringService


# the one place that says which trained model is in use
DEFAULT_MODEL = Path(__file__).resolve().parents[3] / "models" / "candidates" / "no_gender_no_social_monotonic"
MODEL_FILES = ("model.pkl", "feature_schema.json", "calibrator.json", "cleaning_medians.json")


def fingerprint(*paths: Path) -> str:
    digest = hashlib.sha256()
    for path in paths:
        digest.update(Path(path).read_bytes())
    return digest.hexdigest()


def model_version(bundle_dir: Path) -> str:
    """Folder name plus a fingerprint of the files that decide a score."""
    bundle_dir = Path(bundle_dir)
    return f"{bundle_dir.name}@{fingerprint(*(bundle_dir / name for name in MODEL_FILES))[:12]}"


class AssessmentService:

    def __init__(self, scoring: ScoringService, policy: Policy,
                 model_version: str = "unversioned", policy_sha256: str = "unversioned"):
        self.scoring = scoring
        self.policy = policy
        self.model_version = model_version
        self.policy_sha256 = policy_sha256

    @classmethod
    def load(cls, bundle_dir: Path, policy_path: Path) -> "AssessmentService":
        bundle_dir = Path(bundle_dir)
        return cls(ScoringService.load_bundle(bundle_dir), Policy.load(policy_path),
                   model_version(bundle_dir), fingerprint(policy_path))

    def assess(self, application: dict) -> dict:
        checks = run_checks(application, self.policy)
        warnings = []
        if self.policy.example:
            warnings.append("Policy limits are examples, not an approved lending policy.")

        explanation = None
        try:
            score = self.scoring.score(application)
            warnings += score.pop("warnings")
            explanation = self.scoring.explain(application)
        except ValueError as error:
            score = None
            warnings.append(f"No model score: {error}")

        checks.append(check_model_risk(score and score["probability_of_default"], self.policy))
        if any(c.check == "credit_information" and c.status != PASS for c in checks):
            warnings.append("Model score is unreliable: too few external credit scores.")
        needs_review = score is None or any(c.status != PASS for c in checks)
        return {
            "application_id": application.get("SK_ID_CURR"),
            "model": score,
            "explanation": explanation,
            "model_version": self.model_version,
            "policy_version": self.policy.version,
            "policy_sha256": self.policy_sha256,
            "checks": [asdict(c) for c in checks],
            "warnings": warnings,
            # never "approve" or "reject": the loan officer decides
            "status": "needs_review" if needs_review else "no_policy_issues",
        }
