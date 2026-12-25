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

## First actual run and correction

[Run 51792625339](https://github.com/deepmodel-design/Monstera/actions/runs/51792625339)
checked out the exact proposal head and ran on Windows Server 2025
(Python 3.12.10). Eleven of twelve Lab package tests passed; the test
requiring redirected NUL input to reject a missing viewer token timed out.
This is a genuine Windows-specific defect, not a pass. NUL can behave as
an apparent TTY character device. The proposed correction checks
`GetConsoleMode` on the actual input handle before any secret prompt.
It fails closed for NUL, pipes, detached or invalid consoles; no new
console attachment or echo. The shared check applies to packaged Lab and
Trader and both fixture recovery CLIs. The follow-up run includes actual
redirected input regression tests. Only observed results may change the
remaining Windows gate.

## Second actual run and correction

[Run 51792922601](https://github.com/deepmodel-design/Monstera/actions/runs/51792922601)
passed all four console tests, all twelve Lab package tests (including the
previously failing NUL case), and all seven Trader package tests. Four of
five governed viewer tests passed; the corrupt-state test exposed a
Windows file-sharing violation during private temporary cleanup. A failed
journal constructor left its SQLite connection held in the traceback.
The follow-up closes the connection on failed initialization before
rethrowing the original database error. A new actual corrupt-file test
retains the connection/exception and proves the handle is closed and the
file can be removed. The original failure and successful subtests remain
recorded; full native browser verification still requires the next run.

## Third actual run and layout measurement correction

[Run 51793437733](https://github.com/deepmodel-design/Monstera/actions/runs/51793437733)
passed all 30 Windows focused tests (four console, two journal, twelve
Lab, seven Trader, and five governed). Both previously observed Windows
faults passed their exact regressions. The browser step confirmed EdgeDriver
159.0.4402.55 and reached actual desktop layout assertion, but failed;
browser smoke is not yet a pass. The follow-up distinguishes
`window.innerWidth` (requested viewport) from `documentElement.clientWidth`
(usable content width excluding the vertical scrollbar), compares overflow
to usable content width, and records bounded nonsecret measurements even
on failure. It does not remove any verified fixture content assertions.

## Fourth actual run: targeted Windows and browser smoke accepted

[Run 51793988826](https://github.com/deepmodel-design/Monstera/actions/runs/51793988826)
checked out head `8874354428aba1ab63d163baafdec5fdfecd650b`, exact tree
`ce38fd6fb2ffbdfec7d26090fedfaa5e6a48d9a6`, on Windows Server 2025,
Python 3.12.10, EdgeDriver 159.0.4402.55. Job 160121644749 was successful.
All **30** targeted native tests passed (4 console, 2 database cleanup,
12 Lab package, 7 Trader package, 5 governed). The actual installed viewer
rendered both requested CSS viewports with all four cards, correct 7/8
coverage, NOT_READY, unknown actual bill, no selected text leak and no
horizontal overflow:

| CSS viewport | Usable width | Scroll width | Actual rendered PNG bytes | SHA-256 |
|---:|---:|---:|---:|---|
| 1280 | 1265 | 1265 | 71,257 | `7e3630e2306601ea9036b54632e7c324f4214aaf0cd1ffd4be62f320aa4d20ee` |
| 390 | 390 | 390 | 46,775 | `2637145fb3a5ad8a146589165711f3c93eed873ed11e97958f5a1fbdbe422bc8` |

These are verified browser-generated image sizes and digests; no screenshot
was uploaded or individually reviewed. This closes automated Windows
portable lifecycle/local HTTP and actual Edge responsive smoke acceptance
for this exact fictional source implementation. It does not close native
Setup.exe, publisher signature, owner-device install, actual long-running
deployment, real data rights or performance. This document records exact
run evidence rather than inferring Windows acceptance from Linux.
