"""The build workflow builds what the stack deploys, the way step 1 builds."""
import re

from conftest import ROOT

WF = ROOT / ".github" / "workflows"


def test_build_image_uses_oidc_and_this_repo():
    t = (WF / "build-image.yml").read_text()
    assert "id-token: write" in t and "role-to-assume: ${{ secrets.AWS_ROLE_ARN }}" in t
    assert re.search(r"(?m)^on:\n  workflow_dispatch:\n\n", t), "manual only, like step 1's"
    assert "/relational-fluency-rater/app" in t and "relational-fluency/platform" not in t
    assert 'docker build --platform linux/amd64 --build-arg BUILD_SHA="$SHA" -t "$REPO:$SHA" .' in t
    assert "SHA=${GITHUB_SHA::7}" in t and "*ImageNotFoundException*" in t


STEP1_CHECKOUT = (
    "      - uses: actions/checkout@v5\n"
    "        with:\n"
    "          repository: Cornell-AI-Ready-Workforce/relational-fluency\n"
    "          ref: main\n"
    "          path: relational-fluency\n"
    "          token: ${{ secrets.RF_PHASE1_READ }}\n")


def test_ci_runs_matrix_and_tofu_without_credentials():
    t = (WF / "ci.yml").read_text()
    assert '["3.11", "3.12", "3.13"]' in t
    assert "init -backend=false" in t
    # Step 1 (relational-fluency) is private: its read-only token is the one
    # secret CI may use, once, and only to check step 1 out for the parity tests.
    assert re.findall(r"secrets\.([A-Za-z0-9_]+)", t) == ["RF_PHASE1_READ"]
    assert STEP1_CHECKOUT in t
    # The tofu job runs with no credentials at all: no secret, no token.
    tofu = t.split("\n  tofu:\n", 1)[1]
    assert "secrets." not in tofu and "token:" not in tofu
