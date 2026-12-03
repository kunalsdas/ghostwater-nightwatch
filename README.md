# Ghostwater Nightwatch

A Kiro Crew app: Ghostwater Nightwatch

## Installation

```bash
kirocrew app install /path/to/ghostwater-nightwatch
kirocrew app enable ghostwater-nightwatch
```

## Development

Edit agents, skills, and backend code. Changes to agents and skills
take effect on next agent invocation. Backend changes require restart.

## Structure

```
ghostwater-nightwatch/
├── app.json              ← manifest
├── assets/
│   └── icon.png          ← store icon; replace this placeholder
├── agents/               ← agent definitions
│   └── sample-agent.json
├── skills/               ← skill files
│   └── sample-skill/
│       └── SKILL.md
├── backend/              ← optional backend (--backend)
│   └── server.py
├── ui/                   ← optional UI frontend (--ui)
│   ├── package.json
│   ├── vite.config.ts
│   └── src/
│       └── App.tsx
└── README.md
```
