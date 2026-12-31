# Reporting a security problem

Carmen keeps people's contacts and dates, reads when messages were sent, and sends
messages from your own number, so security problems matter.

**Please report one privately**, not as an issue: on this repository's **Security** tab,
choose **Report a vulnerability**. Say what you found, how to reproduce it (with the demo,
`make demo`, rather than real data), and what someone could do with it. You'll get an answer,
and credit in the changelog once it's fixed if you'd like it.

Only the latest `main` is looked after: there are no older releases to patch.

How Carmen is locked down (encryption, what it reads and never reads, the approval gate,
the local web app): [docs/SECURITY.md](../docs/SECURITY.md).
