# Setting up a server

A complete example: the RustDesk server, a download page and phone alerts, on one Linux machine with Docker. The names under `example.com` are placeholders.

## 1. Addresses and ports

Point two DNS names at the machine, for example `support.example.com` and `alerts.example.com`. If they go through Cloudflare, use *DNS only*: the proxy does not carry RustDesk's ports.

| Port | Used for |
|---|---|
| 80, 443 TCP | Download page, requests and alerts |
| 21115 TCP | Connection type test |
| 21116 TCP **and** UDP | IDs and connecting |
| 21117 TCP | Relay |

Leave 21118 and 21119 closed: they are only for RustDesk's web client.

## 2. Start it

```bash
cp .env.example .env && chmod 600 .env
mkdir -p data && sudo chown 1000:1000 data && chmod 700 data
```

Fill in `.env`; put any text in `APP_FILENAME` for now. The DNS names must already work, because `hbbs` drops a relay address it cannot look up when it starts. Then:

```bash
docker compose up -d
```

Already running a web server on ports 80 and 443? Leave out the `web` service and copy the rules from `Caddyfile` into yours. Make sure your proxy replaces `X-Forwarded-For` instead of passing on what the visitor sent.

## 3. Name the app

Print the **public** key, then use it to make the file name:

```bash
docker compose cp hbbs:/root/id_ed25519.pub - | tar -xO
```

```bash
python3 make-filename.py support.example.com 'PUBLIC_KEY='
```

Put the result in `APP_FILENAME`, copy the built app to `site/app.exe`, and run `docker compose up -d` again. Visitors to `/download` get the app under that name.

## 4. Phone alerts

Install the [ntfy](https://ntfy.sh) app and add a subscription with your `NTFY_TOPIC`, using `https://alerts.example.com` as the server. `https://support.example.com/requests` lists the last 30 days of requests, and only opens from the addresses in `OWNER_IPS`.

If an iPhone shows messages only when you refresh, delete the ntfy app, install it again, allow notifications and subscribe again.

## Looking after it

- **Back up the `rustdesk_data` volume** and store the copy safely. It holds the private key; without it, every copy of the app you have handed out stops working.
- **Update** with `docker compose pull && docker compose up -d`. Restarting `hbbr` ends support sessions that use the relay.
- **After changing DNS names**, run `docker compose restart hbbs`.
