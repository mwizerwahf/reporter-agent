# KIIN INNOVATION Report Agent — SaaS

Multi-user report automation: Notion → Groq AI → PDF → Gmail

## Quick Start

### 1. Install

```bash
pip install -r requirements.txt
cp .env.example .env   # set JWT_SECRET and fallback GROQ_API_KEY
```

### 2. Start server

```bash
uvicorn server:app --reload --port 8777
```

### 3. Register first user (becomes admin automatically)

```bash
python cli.py register
# or via curl:
curl -X POST http://localhost:8777/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "username": "frank",
    "password": "yourpassword",
    "full_name": "MWIZERWA Honore Frank",
    "department": "Information Technology",
    "position": "IT Officer",
    "supervisor_name": "MUTAGOMA Samuel",
    "phone": "+250 791 869 070",
    "work_location": "Office",
    "notion_token": "ntn_xxx",
    "notion_db_id": "xxx",
    "gmail_sender": "you@gmail.com",
    "gmail_password": "xxxx xxxx xxxx xxxx",
    "leader_email": "leader@company.com"
  }'
```

```bash
# for CMD
curl -X POST http://localhost:8777/auth/register -H "Content-Type: application/json" -d "{\"username\":\"mwizerwa\",\"password\":\"12345\",\"full_name\":\"MWIZERWA Honore Frank\",\"department\":\"Information Technology\",\"position\":\"IT Officer\",\"supervisor_name\":\"MUTAGOMA Samuel\",\"phone\":\"+250 791 869 070\",\"work_location\":\"Office\",\"notion_token\":\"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\",\"notion_db_id\":\"318f0f1cf93580408cd1d5ba4ed7348b\",\"gmail_sender\":\"gethelpanswer@gmail.com\",\"gmail_password\":\"ycwa uiwk hesz cqgp\",\"leader_email\":\"mhonorefrank@gmail.com\"}"
```

### 4. Login

```bash
python cli.py login
# or via curl:
curl -X POST http://localhost:8777/auth/login \
  -d "username=frank&password=yourpassword"
```

### 5. Set Groq API key (admin)

```bash
python cli.py admin-config
# or via curl:
curl -X PUT http://localhost:8777/admin/config \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"key": "GROQ_API_KEY", "value": "gsk_xxx"}'
```

### 6. Run a report

```bash
python cli.py run             # auto-detect type
python cli.py run --weekly
python cli.py run --dry-run   # PDF only, no email

# or via curl:
curl -X POST http://localhost:8777/report/run \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"report_type": "daily", "dry_run": false}'
```

## Cron (runs daily at 6 PM Mon-Fri)

```
0 18 * * 1-5 cd /path/to/saas-agent && python cli.py run >> logs/cron.log 2>&1
```

## API Docs

Visit http://localhost:8777/docs for interactive Swagger UI

## Notion Setup

Add "Start Time" and "End Time" columns (Date type) to your Notion database.
The agent reads shift times automatically from each note entry.

## Structure

```
saas-agent/
├── server.py        FastAPI app
├── cli.py           Terminal client
├── db/              SQLite models
├── auth/            JWT helpers
├── core/            Notion, AI, Email
├── reports/         PDF builder
├── memory/          Per-user JSON memory
├── data/            SQLite DB + memory files
└── output/          Generated PDFs
```
