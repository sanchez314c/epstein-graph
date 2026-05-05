# Deployment

## Local Development

```bash
make all    # Starts backend + frontend + workers + Qdrant
```

Services run on localhost. No external access.

## Production (Cloudflare Tunnel)

The app runs on bare metal and is exposed publicly via a Cloudflare tunnel.

### Services (systemd)

Unit files in `systemd/`:

| Service | Command | Port |
|---------|---------|------|
| epstein-backend | uvicorn backend.main:app | 59917 |
| epstein-frontend | next start | 40926 |
| epstein-workers | python backend/workers/scheduler.py | - |

```bash
sudo cp systemd/*.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable epstein-backend epstein-frontend epstein-workers
sudo systemctl start epstein-backend epstein-frontend epstein-workers
```

### Cloudflare Tunnel

Add ingress rules to `/etc/cloudflared/config.yml`:

```yaml
- hostname: archive.jasonpaulmichaels.co
  service: http://localhost:40926
- hostname: archive-api.jasonpaulmichaels.co
  service: http://localhost:59917
```

Then:
```bash
sudo systemctl restart cloudflared
cloudflared tunnel route dns <tunnel-id> archive.jasonpaulmichaels.co
cloudflared tunnel route dns <tunnel-id> archive-api.jasonpaulmichaels.co
```

### Frontend Build

```bash
cd web && npm run build && npm run start
```

For production, `next start` serves the optimized build. The systemd unit file handles this.

### Environment

Production uses `.env.production` with:
- Real database credentials
- Production API URL (`https://archive-api.jasonpaulmichaels.co`)
- `NEXT_PUBLIC_API_URL` pointing to the public API domain

### Static Mirror (Disaster Recovery)

If the tunnel goes down, a static export stays alive on GitHub Pages and/or Cloudflare R2:

```bash
make mirror    # next export + push to gh-pages branch
```

Static mirror has full graph/timeline/map functionality. Live AI features (Ask, Hypothesize) are unavailable in static mode.

## Health Checks

```bash
make status              # Port occupancy + DB rows + Qdrant health + recent logs
curl localhost:59917/api/health   # Backend health (DB + Qdrant)
curl localhost:41146/readyz       # Qdrant readiness
```
