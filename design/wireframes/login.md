# Login Wireframe

```text
┌─────────────────────────────────────────┐
│                                          │
│               TrackHarbor                │
│         Connect to a Music Home           │
│                                          │
│      Server URL                          │
│      ┌────────────────────────────┐      │
│      │ http://192.168.1.100:8000  │      │
│      └────────────────────────────┘      │
│                                          │
│      Pairing Code                        │
│      ┌────────────────────────────┐      │
│      │ ABC-123-XYZ                │      │
│      └────────────────────────────┘      │
│                                          │
│      ┌────────────────────────────┐      │
│      │          Connect            │      │
│      └────────────────────────────┘      │
│                                          │
│  ┌─ Server info (after connect) ─────┐   │
│  │ Name          Home Server          │   │
│  │ Server ID     th-home-a5564a55…    │   │
│  │ API Version   0.1.0                │   │
│  │ [library][radio][lyrics][ripping]  │   │
│  │ [federation]                        │   │
│  │ ┌───────────────────────────────┐  │   │
│  │ │           Continue              │  │   │
│  │ └───────────────────────────────┘  │   │
│  └────────────────────────────────────┘   │
└─────────────────────────────────────────┘
```

Notes:
- Single column, centered, max-width ~380px regardless of skin.
- Capability tags use the accent-outline tag style; they are informational, not toggleable here.
- "Continue" enters the app at Home.
