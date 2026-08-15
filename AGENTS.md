# TrackHarbor Agent Rules

## Git commits

- Do NOT echo full commit messages in terminal output. Run git commit quietly or redirect stderr so the long `-m` message is not displayed back to the user.
- Prefer concise commit messages.
- Do NOT mention Devin, devin.ai, or any co-author trailer in commit messages or docs.

## Verification

- Run `npx tsc --noEmit` from `web/` after frontend changes.
- Run `graphify update .` after code changes (if graphify-out exists).
- Report Sentrux gate results for structural changes.

## Servers

- Backend: single uvicorn process on 0.0.0.0:8000 (check for duplicates before starting).
- Frontend: Vite dev server on 0.0.0.0:5173.
- LAN IP: 192.150.2.47

## Git config

- User: jaisonlewis
- Remote: <https://github.com/jaisonlewis/trackharbor.git>
- design/, docs/, and protocols/ directories ARE allowed in the repo.
