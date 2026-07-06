# n8n lokální most — návod (N8N_LOCAL_RUNBOOK)

Tento návod propojí Aurion Studio s tvým **existujícím lokálním n8n** v Dockeru
(http://localhost:5678). Zatím **nic neposíláme e-mailem** — první reálný
výsledek je uložený "intake" záznam v n8n plus připravený návrh e-mailu.

Nepotřebuješ VPS, Gmail ani cloud.

## 0. Co poběží

- n8n v Dockeru (už ho máš, kontejner `n8n`, port 5678, data v svazku
  `n8n_data` — přežijí restart).
- Aurion Studio Pilot lokálně (samostatný proces).
- Mezi nimi jeden podepsaný webhook.

## 1. Spusť Docker Desktop

Otevři **Docker Desktop** a počkej, až je „Engine running". Ověř v terminálu:

    docker ps

Měl bys vidět řádek s kontejnerem `n8n` a portem `5678`.

## 2. Spusť n8n (pokud neběží)

Pokud kontejner neběží:

    docker start n8n

Ověř zdraví:

    curl http://127.0.0.1:5678/healthz      # {"status":"ok"}

## 3. Dej n8n přístup k tajnému klíči (JEDNORÁZOVĚ)

Aurion podepisuje každý webhook HMAC-SHA256 klíčem. n8n musí znát **stejný
klíč**, aby podpis ověřilo. V tvém n8n je čtení `$env` v uzlech ve výchozím
stavu zakázané, proto ho jednou povol a klíč přidej.

> Pozor: tímto se n8n kontejner **znovu vytvoří**. Data zůstanou (jsou ve
> svazku `n8n_data`). Vyber si silný klíč a **nikam ho necommituj**.

Zjisti aktuální parametry kontejneru a spusť ho znovu se dvěma proměnnými
navíc (image a svazek nech stejné):

    docker rm -f n8n
    docker run -d --name n8n --restart unless-stopped -p 127.0.0.1:5678:5678 ^
      -v n8n_data:/home/node/.n8n ^
      -v n8n_aurion_data:/aurion-data ^
      -e N8N_BLOCK_ENV_ACCESS_IN_NODE=false ^
      -e N8N_RESTRICT_FILE_ACCESS_TO=/aurion-data ^
      -e AURION_STUDIO_WEBHOOK_SECRET=TVUJ-SILNY-KLIC ^
      docker.n8n.io/n8nio/n8n

(Ve `cmd.exe` použij `^` na konci řádků, v PowerShellu `` ` ``.)

Co jednotlivé volby znamenají:
- `-p 127.0.0.1:5678:5678` — n8n poslouchá jen na tvém počítači, ne v LAN.
- `-v n8n_aurion_data:/aurion-data` — trvalý svazek pro obchodní záznamy
  (`/aurion-data/records/`) a e-mailové drafty (`/aurion-data/drafts/`);
  přežije restart i znovuvytvoření kontejneru.
- `N8N_RESTRICT_FILE_ACCESS_TO=/aurion-data` — workflow smí zapisovat POUZE
  do tohoto svazku (bezpečnostní default n8n zůstává jinak zachovaný).
- Pozor v Git Bash: před `docker run` dej `MSYS_NO_PATHCONV=1`, jinak se
  `/aurion-data` v proměnné rozbije na windowsovou cestu.

Alternativa bez znovuvytvoření: vytvoř si v n8n **API klíč**
(Settings → n8n API → Create) a předej ho importeru přes proměnnou
`AURION_N8N_API_KEY` — importer pak klíč uloží jako n8n credential. (Tato
cesta je volitelná; výše uvedená proměnná je jednodušší.)

## 4. Naimportuj a aktivuj workflow

Z kořene repa:

    python -m tools.n8n_import_workflow_v1 --container n8n --activate

Vypíše produkční URL webhooku:

    http://127.0.0.1:5678/webhook/aurion-client-intake-v1

Import je idempotentní (opakování jen aktualizuje týž workflow, nic nemaže).
Workflow „**Aurion — Client Intake Delivery V1**" uvidíš v n8n v seznamu
workflows a po aktivaci je zelený (Active).

## 5. Nastav Aurion (jen proměnné, necommituj)

    set AURION_STUDIO_WEBHOOK_URL=http://127.0.0.1:5678/webhook/aurion-client-intake-v1
    set AURION_STUDIO_WEBHOOK_SECRET=TVUJ-SILNY-KLIC

## 6. Spusť Aurion Studio Pilot

    set AURION_PILOT_CUSTOMER=novum
    set AURION_PILOT_CUSTOMER_PW=silne-heslo-zakaznika
    set AURION_PILOT_ADMIN=operator
    set AURION_PILOT_ADMIN_PW=silne-heslo-operatora
    AURION_STUDIO_PILOT.cmd

Vypíše adresy:
- zákazník:  http://127.0.0.1:8080/ui/customer.html
- operátor:  http://127.0.0.1:8080/ui/operator.html

## 7. Vytvoř, schval a odešli objednávku

1. Zákazník (customer.html): přihlas se, vyber **Client Intake Agent**,
   odešli objednávku, vyplň strukturovaný intake, klikni **Run agent**.
2. Operátor (operator.html): přihlas se, otevři objednávku, přečti review
   packet, zaškrtni potvrzení a klikni **Approve**.
3. Zákazník: zaplať (dev platba) a klikni **Dispatch automation**.

## 8. Kde je obchodní záznam a draft e-mailu

Workflow po ověření podpisu uloží DVA soubory do trvalého svazku
`n8n_aurion_data` (jeden pár na `action_id`, opakování nic nepřidá):

    docker exec n8n ls /aurion-data/records/   # normalizovaná poptávka
    docker exec n8n ls /aurion-data/drafts/    # návrh e-mailu (artifact)

Záznam (`records/<action_id>.json`): `action_id`, `order_id`, `owner_id`,
`business_name`, `recurring_task`, `frequency`, `required_inputs`,
`desired_output`, `risk_level`, `approval_status`, `received_sequence`,
`approval_binding`, `delivery_status`.

Draft (`drafts/<action_id>.json`): příjemce je placeholder
`REPLACE_WITH_CLIENT_EMAIL_BEFORE_SENDING`, subject, tělo z
`client_reply_draft`, `source_action_id` a značka
`human_must_review_and_send_manually`. **Žádný e-mail se neodesílá** —
skutečný Gmail draft přijde až po připojení Gmail OAuth (viz níže).

Průběh běhů vidíš i v n8n **Executions** → „Aurion — Client Intake
Delivery V1".

Opakovaný dispatch téže objednávky vrátí `duplicate: true` a **nevytvoří druhý
soubor** (dedup podle `action_id` přežije i restart kontejneru).

### Gmail OAuth (volitelný pozdější krok)

Dokud Gmail credential v n8n neexistuje, drafty se ukládají jako soubory
(`draft_mode = artifact_pending_gmail_oauth`) a nic se neposílá. Až budeš
chtít skutečné Gmail Drafts: v n8n **Credentials → Add → Gmail OAuth2**,
projdi Google OAuth consent, a potom workflow rozšíříme o Gmail node
(operace „Draft: Create" — nikdy „Send"). Žádné credentials se necommitují.

## 9. Bezpečné zastavení

- Aurion Pilot: `Ctrl+C` v jeho okně.
- n8n: `docker stop n8n` (data zůstanou).

## 10. Co přežije restart

- n8n workflow a jeho aktivace (svazek `n8n_data`).
- obchodní záznamy a drafty (svazek `n8n_aurion_data`).
- dedup historie `action_id` (workflow static data v n8n DB).
- Aurion objednávky, approvaly a outbox akce (persistentní pilot workdir mimo
  repo, viz launcher). Doručená akce se po restartu **znovu nedoručí**.

## Sdílený secret (jeden soubor pro obě strany)

Secret je uložen mimo repo v
`../_aurion_work_root/secrets/studio_n8n_webhook_secret.txt` (přístup omezen na
tvůj Windows účet). Stejný soubor čte:
- n8n (přes proměnnou kontejneru `AURION_STUDIO_WEBHOOK_SECRET`, viz krok 3),
- Aurion pilot (loader `studio.integrations.webhook_secret_v1`, launcher ho
  načte automaticky — hodnotu nikdy nevypisuje, jen 12místný fingerprint).

Nikdy secret necommituj ani netiskni. Přepsat cestu lze proměnnou
`AURION_STUDIO_WEBHOOK_SECRET_FILE`.

## Ověření

    python -m tools.studio_real_n8n_gate_v1

Při plné konfiguraci vypíše `STUDIO_REAL_N8N_LOCAL_PASS`. Pokud secret ještě
není v n8n čitelný, vypíše `STUDIO_REAL_N8N_LOCAL_BLOCKED_CONFIG` a co dodělat.

Diagnostický „Aurion Probe V1" workflow (z fáze zkoumání) je deaktivovaný;
pokud ho chceš úplně odstranit, smaž ho v n8n UI (aktivní zůstane jen
„Aurion — Client Intake Delivery V1").
