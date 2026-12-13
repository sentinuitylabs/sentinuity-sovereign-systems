# SL104 architecture — public offline preview and private integration

```mermaid
flowchart TD
  A[Choose operating mode] --> B[Select available components]
  B --> C[Review observation-only permissions and zero spend]
  C --> D[Choose duration]
  D --> E[Simulate lifecycle in virtual time]
  E --> F[Schedule scout events or yield]
  F --> G[Stop or reach duration]
  G --> H[Preview report and hash manifest]
```

This diagram describes the runnable public model. On the private HP, analogous steps call existing guarded services and the market observation launcher, then the separate supervisor is intended to finalise the report. Those operational adapters are **not** in this public preview. See [release notes](SL104_RELEASE_NOTES.md) for the verification boundary. The public model cannot make a real observation, place a simulated or real order, operate an agent, or confer approval. All events are explicitly synthetic.
