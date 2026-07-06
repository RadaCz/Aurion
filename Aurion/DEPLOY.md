# Aurion — Deploy na VPS (krok za krokem)

> **Kanonický guide je [`deploy/linux/README_PUBLIC_DEPLOY.md`](deploy/linux/README_PUBLIC_DEPLOY.md)**
> (Caddy reverse proxy, systemd v `deploy/linux/systemd/`, porty Game 18098 / Studio 18080).
> Tohle je česká nginx-based varianta quick-startu. **Nezapomeň na hardened posturu** (4 secrets
> v kroku 3) a na ověření exposure gate (krok 7) — bez nich teče admin/ops/debug povrch ven.

## Prerekvizity
- VPS: Ubuntu 22.04, min 2 GB RAM (Hetzner CX21 = €4/měsíc, DigitalOcean $6)
- Doména nasměrovaná na IP serveru (A záznam)
- Python 3.11+ na serveru

---

## 1. Server setup

```bash
# Přihlásit se jako root, pak vytvořit uživatele
adduser aurion
usermod -aG sudo aurion
su - aurion

# Instalace závislostí
sudo apt update && sudo apt install -y python3.11 python3.11-venv python3-pip nginx certbot python3-certbot-nginx git

# Stripe Python SDK (pro reálné platby)
pip install stripe --break-system-packages
```

---

## 2. Deploy kódu

```bash
# Na serveru
sudo mkdir -p /opt/aurion /var/aurion/data /var/aurion/studio_data
sudo chown -R aurion:aurion /opt/aurion /var/aurion

# Zkopírovat projekt (z Windows přes SCP nebo git)
# Varianta A — git:
cd /opt/aurion
git clone <your_repo_url> .

# Varianta B — SCP z Windows (kanonický strom):
# scp -r "D:\A.U.R.I.O.N\Aurion_601\AurionZ_v36\Aurion" aurion@YOUR_IP:/opt/aurion/

# Virtualenv
cd /opt/aurion
python3.11 -m venv venv
venv/bin/pip install -r requirements.txt 2>/dev/null || true
venv/bin/pip install stripe anthropic  # nové závislosti
```

---

## 3. Environment soubor

```bash
cp deploy/.env.production .env
nano .env
chmod 600 .env
```

**Hardened public postura — POVINNÉ všechny čtyři** (jinak teče admin/ops/debug ven;
ověřuje exposure gate v kroku 7):

```ini
AURION_PUBLIC_MODE=1          # zapne public režim
AURION_DEV_MODE=0             # NIKDY 1 na public hostu (jinak /api/game/dev/* vč. world-wipe)
AURION_OPS_API_KEY=<random>   # gate /api/ops/*    — python -c "import secrets;print(secrets.token_hex(32))"
AURION_ADMIN_TOKEN=<random>   # gate /api/game/admin/*
```

Plus dle potřeby `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` (platby) a `ANTHROPIC_API_KEY`
(AI generace ve Studiu — `pip install anthropic`).

---

## 4. Systemd services

```bash
sudo cp deploy/aurion-game.service /etc/systemd/system/
sudo cp deploy/aurion-studio.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable aurion-game aurion-studio
sudo systemctl start aurion-game aurion-studio

# Ověřit:
sudo systemctl status aurion-game
sudo systemctl status aurion-studio
```

---

## 5. nginx + SSL

```bash
# Zkopírovat nginx config
sudo cp deploy/nginx.conf /etc/nginx/sites-available/aurion
# Upravit yourdomain.com na skutečnou doménu:
sudo nano /etc/nginx/sites-available/aurion

sudo ln -s /etc/nginx/sites-available/aurion /etc/nginx/sites-enabled/
sudo nginx -t

# Zatím bez SSL (pro certbot):
# Odkomentovat ssl_* řádky, nastavit listen 80 only, pak:
sudo systemctl reload nginx

# Získat SSL certifikát:
sudo certbot --nginx -d yourdomain.com -d www.yourdomain.com

# Po certbotu vrátit nginx config na HTTPS verzi a reload:
sudo nginx -t && sudo systemctl reload nginx
```

---

## 6. Stripe webhook setup

1. Jdi na https://dashboard.stripe.com/webhooks
2. Klikni **Add endpoint**
3. URL: `https://yourdomain.com/stripe/webhook`
4. Events: zaškrtni `payment_intent.succeeded`
5. Zkopíruj **Signing secret** → vlož jako `STRIPE_WEBHOOK_SECRET` do `.env`
6. Restartuj Studio: `sudo systemctl restart aurion-studio`

---

## 7. Ověření po deploymentu (NEPŘESKAKUJ)

**a) Bezpečnost public povrchu** — admin/ops/debug/destruktivní routy MUSÍ být zavřené:

```bash
python -m tools.public_surface_exposure_gate_v1 --base https://yourdomain.com
# očekávej: AURION_NO_DEBUG_EXPOSURE_PASS  (FAIL = chybí secret z kroku 3 → oprav .env, restart, znovu)
```

**b) Single-domain truth smoke** — Portal/Game/Studio/order:

```bash
python -m tools.aurion_online_smoke_v2 --base https://yourdomain.com
# očekávej: AURION_ONLINE_TRUTH_PASS
```

**c) Ruční health:**

```bash
curl https://yourdomain.com/api/health        # Game
curl https://yourdomain.com/studio/health      # Studio  (POZOR: /studio/health, ne /studio/api/health)
curl https://yourdomain.com/studio/catalog     # katalog produktů
```

---

## 8. Logy

```bash
# Game logy
sudo journalctl -u aurion-game -f

# Studio logy
sudo journalctl -u aurion-studio -f
```

---

## Cena provozu

| Položka | Cena/měsíc |
|---------|-----------|
| Hetzner CX21 VPS | €4 |
| Doména | €1 |
| SSL (Let's Encrypt) | zdarma |
| Stripe poplatky | 1.4% + 25¢ za transakci (EU) |
| **Celkem** | **~€5 + Stripe fees** |

---

## Rollback

```bash
sudo systemctl stop aurion-game aurion-studio
cd /opt/aurion && git checkout <previous_commit>
sudo systemctl start aurion-game aurion-studio
```
