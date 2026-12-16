# Releasing

A release (tag and GitHub release, pre-release included) is published only with the owner's approval, given in the
owner's own message (D34). Before it is published:

1. CI (`build-and-test`) is green on the commit: every distro with the pinned and the latest torch.
2. The release check is green on the same commit: Actions, `release-check`, Run workflow, `ref` = the commit (a
   short or full hash, a branch or a tag; the workflow resolves it to the full hash and prints it). It runs the tests on the newest torch release on Humble, Jazzy and Lyrical (the jobs of `torch-canary`).
   It publishes nothing. It also runs by itself on every pushed `v*` tag, as a record.
3. The release notes say what changed and quote only numbers that are in the logs.

If the release check fails while CI is green, a new torch release breaks the package: fix it first, as in D33, rather
than pinning torch for users.

The weekly `torch-canary` run (Mondays) gives the same warning between releases; it does not block merges.
