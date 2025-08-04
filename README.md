# Python Mini Load Balancer (Round Robin)

Ports:
- Load balancer: **9000**
- Backends: **9001**, **9002**, **9003**

## Quickstart

In one terminal, start the three backend servers:

```bash
python backends.py
```

In another terminal, start the load balancer:

```bash
python load_balancer.py
```

Then visit: http://localhost:9000/

Refresh a few times; you should see requests rotate across **Server A**, **Server B**, and **Server C** (different background colors).

## Files
- `backends.py` — spins up three `http.server` instances serving `backends/server*/index.html`.
- `load_balancer.py` — simple reverse proxy with round-robin and basic health-check.
- `backends/server*/index.html` — static pages with server name + background.