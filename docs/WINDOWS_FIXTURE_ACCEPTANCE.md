# Proposed standard Windows CI acceptance

The public Monstera repository can use standard GitHub-hosted Windows
runners for narrowly scoped fictional software QA without purchasing
compute. [GitHub billing and usage](https://docs.github.com/en/actions/concepts/billing-and-usage)
states standard hosted runner time is free for public repositories; avoid
larger paid runners, cache/artifact storage, deployments and external
secrets. The standard [Windows runner image](https://github.com/actions/runner-images/blob/main/images/windows/Windows2025-Readme.md)
lists installed Python and EdgeDriver. The actual runtime versions and
availability must still be observed. The proposed workflow runs only on
push to this review branch, only for the identified public repository,
and has read-only repository permissions. Git fetches the exact public
commit without an access token. No workflow from an untrusted PR is
executed using elevated credentials, no installed dependencies are
requested, and no output artifact or external data is uploaded.

- Execute the already implemented portable Lab and Trader package tests
  and private governed HTTP tests on the actual Windows runner. Verify
  explicit package digest, install, update, rollback, deactivation,
  preserved separate state, and actual read-only local HTTP.
- Run a separate browser smoke entry point against an actually installed
  governed viewer in constrained coverage mode (7/8). Launch the isolated
  real headless Microsoft Edge browser with preinstalled EdgeDriver and
  local WebDriver protocol; exercise desktop and narrow CSS viewports,
  require rendered text, all four cards, NOT_READY/coverage/unknown real
  bill, and no horizontal viewport overflow. Capture real screenshots in
  memory and log their sizes/hashes only, not the image or session token.
  This is functional/layout smoke evidence, not pixel-by-pixel visual
  review or a screenshot delivered to the owner.
- All data is constructed fictional fixture evidence, with ephemeral
  process-local token. No real balances, trade, market information,
  account or cloud deployment.

Neither a workflow file, GitHub-hosted runner label, nor local Python
syntax check proves Windows acceptance. Require the observed workflow
head/tree, job status and actual output before claiming passing results.
Native signed self-contained `Monstera-Setup.exe`, physical Windows
owner-device acceptance, real external deployment and production data/
keys remain separate acceptance gates. If the workflow cannot be
committed or run under the available repository permissions, report that
specific blocker rather than bypassing it or assuming success.
