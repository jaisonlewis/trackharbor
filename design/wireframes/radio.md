# Radio Wireframe

```text
┌──────────────────────────────────────────┐
│  Library Radio                             │
│  ┌──────────────────────────────┐ [Play]   │
│  │ sad 90s rock                  │          │
│  └──────────────────────────────┘          │
│  [My Mix][Party][Sad][Relax][Focus]…        │
│                                            │
│  ┌─ Now Playing Station ──────────────┐   │
│  │ "sad 90s rock"                      │   │
│  │ Matched: 1990s + guitar-driven +    │   │
│  │ melancholic. Host scope: This Home. │   │
│  │                                     │   │
│  │ [Like][Less like this][More artist]│   │
│  │ [More style][Don't use this track] │   │
│  │                                     │   │
│  │ Why this station? ▾                 │   │
│  └─────────────────────────────────────┘   │
└──────────────────────────────────────────┘
```

Notes:
- The query field and mood chips write to the same underlying station request — clicking a chip overwrites the text field.
- Feedback buttons are non-blocking; clicking one shows a small "Noted — tuning your station" confirmation, no dialog.
- "Why this station?" is collapsed by default — explainability is available, not forced on the listener.
