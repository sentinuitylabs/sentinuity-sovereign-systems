# Optional assistant walkthrough

Run the [quickstart](../README.md) directly first. It works without GrokBot, OpenClaw or a subscription.

To explore the code with an assistant, share this README, `quickstart.py`, `services/evidence_outbox.py` and the synthetic `QUICKSTART_RESULT.json` from your demo. Share files from the lab folder only, and check the generated results before copying them. Keep provider configuration, personal information, production logs and wallets outside the assistant workspace.

Try this prompt:

> Trace how the synthetic close reaches the outbox, how delivery recovers from a locked database, and how the incomplete fixture fails. Cite the functions and checks. Suggest one new synthetic test, show me the proposed diff and wait for review before changing a file.

Use a disposable clone for experiments. Keep the synthetic fixture, expected result and test command together when sharing a contribution.
