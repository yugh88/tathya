# inputs/

Not committed (see .gitignore). Drop the organiser package here with any file names; `make ingest` classifies files by content.

- `public/`: official public snapshots (`scripts/fetch_public.sh`) plus `manifest.json`
- `synthetic/`: SYNTHETIC stand-ins (CME limits). Replaced automatically when a real CME summary is present
- anything else: organiser package (RHP, anchor letter, policy extract, CME summary, samples, Read Me, Data Document)
