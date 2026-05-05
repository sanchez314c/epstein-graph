# systemd Service Files

## Install

Copy unit files to the systemd user directory and enable:

```bash
# User-level services (no sudo needed)
mkdir -p ~/.config/systemd/user/
cp systemd/epstein-*.service ~/.config/systemd/user/
systemctl --user daemon-reload

# Enable auto-start on login
systemctl --user enable epstein-backend epstein-frontend epstein-workers

# Start now
systemctl --user start epstein-backend
systemctl --user start epstein-frontend
systemctl --user start epstein-workers
```

## Manage

```bash
systemctl --user status epstein-backend
systemctl --user restart epstein-backend
journalctl --user -u epstein-backend -f
```

## Uninstall

```bash
systemctl --user disable --now epstein-backend epstein-frontend epstein-workers
rm ~/.config/systemd/user/epstein-*.service
systemctl --user daemon-reload
```

## Notes

- `WorkingDirectory` and `EnvironmentFile` use absolute paths. Update if project moves.
- Postgres is system-managed (not part of this project's services).
- Qdrant runs via `docker compose` (use `make qdrant-up` / `make qdrant-down`), not systemd.
