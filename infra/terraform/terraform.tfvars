# Deployed release. Committed on purpose, as in relational-fluency: the running
# version is then visible in git history, and a plain `tofu apply` cannot fall
# back to something else.
#
# THE PIN IS THE TRUTH OR IT IS A ROLLBACK. The `deployed:` line below names
# the ECS task-definition revision this tag was checked against, and
# tests/test_terraform.py requires it. Change the tag and say what you verified.
#
# To release a build (docs/OPERATIONS.md, "Releasing a build"):
#   1. the build-image workflow on main (or docker build --platform linux/amd64
#      --build-arg BUILD_SHA=$SHA -t $REPO:$SHA . && docker push $REPO:$SHA)
#   2. by PR: set container_image below to $REPO:$SHA and update `deployed:`
#   3. after it merges: tools/deploy.sh from an up-to-date main (it plans; it
#      never applies)
#   4. tofu -chdir=infra/terraform apply tfplan.bin, then check /health "build"
#
# deployed: production carries c1b02b5 (#41) with RATE_COHORTS=unattributed.
#   Checked 2026-12-08: https://rater.ai-ready-workforce.ai.cornell.edu/health
#   answers "build":"c1b02b5", active_sessions 0.
#   This commit pins ba03ad7 (main with #43: CloudResearch crowd raters at
#   /crowd; #44: identity.py re-copied from step 1 7c2361f, CS1 not rated).
#   The pin alone: CLOUDRESEARCH_COMPLETION_CODE stays empty, so /crowd
#   answers 404 and makes nobody until a later settings commit sets
#   cloudresearch_completion_code.
container_image = "540586745717.dkr.ecr.us-east-1.amazonaws.com/relational-fluency-rater/app:ba03ad7"

# Retention: rater_data_retention_days defaults to 0 = no expiration rule. It is
# the PI's decision; to expire records, set a positive number here, in a commit:
#
#   rater_data_retention_days = ...

# Which step 1 cohorts raters are given. TESTING VALUE: "unattributed" is the
# runs that arrived on a participant link without a valid participant id (42
# recordings on 2026-11-12, 30 of them webcam video with every voice). The
# "internal" test runs have only the participant's microphone, so they cannot
# show the video player or the characters' voices. Approved by Jennie for
# testing the site on 2026-11-12. Set it back to "study" (or delete the line)
# before real raters are created.
rate_cohorts = "unattributed"
