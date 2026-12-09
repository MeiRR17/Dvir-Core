"""Fail-closed admission policy. No provider calls or credential access.

This is a pure policy primitive, not an agent runtime or proof of billing.
An eventual trusted local controller must populate evidence from official
interfaces and account-side verification, never from model-generated input.
"""
from dataclasses import dataclass
from typing import Optional
import unittest

MODELS = {
    "claude": frozenset({"opus"}),
    "codex": frozenset({"gpt-6.2-astra", "gpt-6-astra"}),
}
AUTH = {"claude": "claude.ai", "codex": "chatgpt"}
MAX_TELEMETRY_AGE_SECONDS = 60

@dataclass(frozen=True)
class Evidence:
    provider: str
    requested_model: str
    auth_method: str
    account_billing_verified: bool = False
    overage_disabled: bool = False
    auto_reload_disabled: bool = False
    api_credentials_absent: bool = False
    ordinary_usage_allowed: Optional[bool] = None
    credits_present: Optional[bool] = None
    quota_exhausted: Optional[bool] = None
    telemetry_age_seconds: Optional[float] = None
    model_entitlement_verified: bool = False

def denial_reasons(e: Evidence, *, entitlement_probe: bool = False):
    reasons = []
    if e.provider not in MODELS or e.requested_model not in MODELS.get(e.provider, ()):
        reasons.append("MODEL_NOT_ALLOWLISTED")
    if e.auth_method != AUTH.get(e.provider) or e.provider not in AUTH:
        reasons.append("SUBSCRIPTION_AUTH_REQUIRED")
    for name in ("account_billing_verified", "overage_disabled",
                 "auto_reload_disabled", "api_credentials_absent"):
        if getattr(e, name) is not True:
            reasons.append(name.upper() + "_REQUIRED")
    if e.ordinary_usage_allowed is not True:
        reasons.append("ORDINARY_USAGE_NOT_CONFIRMED")
    if e.credits_present is not False:
        reasons.append("CREDITS_PRESENT_OR_UNKNOWN")
    if e.quota_exhausted is not False:
        reasons.append("QUOTA_EXHAUSTED_OR_UNKNOWN")
    age = e.telemetry_age_seconds
    if not isinstance(age, (int, float)) or isinstance(age, bool) or not 0 <= age <= MAX_TELEMETRY_AGE_SECONDS:
        reasons.append("TELEMETRY_STALE_OR_UNKNOWN")
    if not entitlement_probe and e.model_entitlement_verified is not True:
        reasons.append("MODEL_ENTITLEMENT_UNVERIFIED")
    return tuple(reasons)

def verify_result_model(requested_model, observed_model, approved_exact_id=None):
    """Never trust an alias or a catalog entry as proof of the actual model.
    For Claude's opus alias, the trusted controller must resolve and approve
    an exact Opus ID before execution and validate provider-reported results.
    """
    if requested_model == "opus":
        return bool(approved_exact_id and approved_exact_id.startswith("claude-opus-")
                    and observed_model == approved_exact_id)
    return requested_model in MODELS["codex"] and observed_model == requested_model

class PolicyTests(unittest.TestCase):
    def valid(self, **changes):
        values = dict(provider="codex", requested_model="gpt-6.2-astra",
                      auth_method="chatgpt", account_billing_verified=True,
                      overage_disabled=True, auto_reload_disabled=True,
                      api_credentials_absent=True, ordinary_usage_allowed=True,
                      credits_present=False, quota_exhausted=False,
                      telemetry_age_seconds=5, model_entitlement_verified=True)
        values.update(changes)
        return Evidence(**values)

    def test_happy_path(self):
        self.assertEqual(denial_reasons(self.valid()), ())

    def test_missing_evidence(self):
        self.assertTrue(denial_reasons(Evidence("codex","gpt-6.2-astra","chatgpt")))

    def test_unsafe_changes(self):
        for change in (dict(auth_method="api"), dict(account_billing_verified=False),
                       dict(overage_disabled=False), dict(auto_reload_disabled=False),
                       dict(api_credentials_absent=False), dict(ordinary_usage_allowed=False),
                       dict(credits_present=True), dict(credits_present=None),
                       dict(quota_exhausted=True), dict(quota_exhausted=None),
                       dict(telemetry_age_seconds=None), dict(telemetry_age_seconds=61),
                       dict(telemetry_age_seconds=float("nan")), dict(telemetry_age_seconds=-1),
                       dict(requested_model="gpt-6.2-sol"), dict(provider="unknown")):
            with self.subTest(change=change):
                self.assertTrue(denial_reasons(self.valid(**change)))

    def test_entitlement_probe_requires_all_other_gates(self):
        e = self.valid(model_entitlement_verified=False)
        self.assertTrue(denial_reasons(e))
        self.assertEqual(denial_reasons(e, entitlement_probe=True), ())
        self.assertTrue(denial_reasons(self.valid(model_entitlement_verified=False,
                         auto_reload_disabled=False), entitlement_probe=True))

    def test_exact_model(self):
        self.assertTrue(verify_result_model("gpt-6.2-astra","gpt-6.2-astra"))
        self.assertFalse(verify_result_model("gpt-6.2-astra","gpt-6.2-sol"))
        self.assertFalse(verify_result_model("opus","claude-opus-example"))
        self.assertTrue(verify_result_model("opus","claude-opus-example","claude-opus-example"))
        self.assertFalse(verify_result_model("opus","claude-sonnet-example","claude-opus-example"))

if __name__ == "__main__":
    unittest.main()
