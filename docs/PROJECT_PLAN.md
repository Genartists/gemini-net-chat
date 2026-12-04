# CPAN-226 Final Project Plan: 3-Tier Gemini Networked AI Client (`gemini-net-chat`)

## 1. Project Overview & Course Deliverables

**Course:** CPAN-226: Network Programming (Humber Polytechnic)  
**Selected Topic:** Adaptation of Suggested Project #5 (*Python program that communicates with an LLM API and prints answers*), upgraded from OpenAI ChatGPT to the **Google Gemini API** free tier and expanded into a **3-Tier Client–Server AI Relay** with live network diagnostics and SQLite persistence.

### Why Adapt Project #5 to Gemini?
- **No Paywall Blockers:** OpenAI's API requires prepaid billing credits (no free trial keys remain), whereas Google AI Studio provides a free-tier `GEMINI_API_KEY`.
- **Stronger Networking Depth:** Expanding a simple 20-line script into a client–server relay adds real networking concepts suited for a 3–4 person CPAN-226 team: DNS resolution, TCP connections, HTTPS/TLS 1.3 encryption, REST/JSON, Server-Sent Events (SSE) streaming, LAN client–server communication, and round-trip latency (RTT) telemetry.

### Mandatory Course Deliverables
2. **Live Lab Demo:** Demonstrate and present the working project in the lab by the deadline.
3. **Final Report:** Submit **one written final report per group on Blackboard** before the deadline.
   > **Important Course Policy:** There are **no exceptions and no extensions**. All email submissions are ignored and result in a grade of **zero** for the corresponding submission.

---

## 2. Prerequisites Checklist

- [ ] **Confirm Topic Adaptation:** Send a quick message to Dr. Baha Uddin Kazi confirming that substituting the Google Gemini API (free tier) for OpenAI ChatGPT in Project #5 is approved.
- [ ] **Generate Free Gemini API Key:** Sign in to [Google AI Studio API Keys](https://aistudio.google.com/apikey) and create a `GEMINI_API_KEY`. Keep it secret—never commit it to GitHub or expose it unredacted in report screenshots.
- [ ] **Confirm Team Roster:** Lock in 3 or 4 group members and assign module ownership.
- [ ] **Verify Local Tools:**
  - Python `3.13` and `pip` (verified installed)
  - Git (`2.55` verified installed)
  - Diagramming tool for the official topology diagram (**Visio**, **draw.io / diagrams.net**, **Lucidchart**, or **Cisco Packet Tracer**)

---

## 3. System Architecture & 3-Tier Network Topology

```text
+-------------------------------+       LAN (HTTP/JSON + SSE)       +------------------------------------+
|  Tier 1: Clients (Lab PCs)    |  <======== TCP Port 8000 =======> |  Tier 2: Python Relay Server       |
|  - Python CLI Client          |                                   |  - FastAPI + Uvicorn (0.0.0.0:8000)|
|  - Browser Web UI             |                                   |  - Holds GEMINI_API_KEY in .env    |
+-------------------------------+                                   |  - SQLite DB (history + telemetry) |
                                                                    |  - Network Diagnostics (DNS/TLS)   |
                                                                    +-----------------+------------------+
                                                                                      |
                                                                     Internet / WAN (HTTPS / TLS 1.3)
                                                                              TCP Port 443
                                                                                      |
                                                                                      v
                                                                    +------------------------------------+
                                                                    |  Tier 3: Google Gemini Cloud API   |
                                                                    |  - generativelanguage.googleapis   |
                                                                    |  - Model: gemini-4-hydrogen        |
                                                                    +------------------------------------+
```


flowchart LR
    subgraph LAN["Tier 1: Clients (Local Network / LAN)"]
        CLI["Python CLI Client (httpx + rich)"]
        WEB["Browser Web UI (HTML / CSS / JS)"]
    end

    ROUTER["LAN Router / Wi-Fi AP"]

    subgraph SERVER["Tier 2: Python Relay Server (Host PC - 0.0.0.0:8000)"]
        API["FastAPI + Uvicorn Server"]
        DIAG["Network Diagnostics (DNS / TCP / TLS)"]
        ENV[".env (GEMINI_API_KEY)"]
        DB[("SQLite Database (chat_history.db)")]
    end

    INTERNET(("Internet / WAN"))

    subgraph CLOUD["Tier 3: Google Cloud"]
        GEMINI["Google Gemini API (gemini-4-hydrogen)"]
    end

    CLI -- "HTTP/JSON + SSE (TCP 8000)" --> ROUTER
    WEB -- "HTTP/JSON + SSE (TCP 8000)" --> ROUTER
    ROUTER -- "LAN Traffic (TCP 8000)" --> API

    API --- ENV
    API <--> DB
    API --- DIAG

    API -- "HTTPS / TLS 1.3 (TCP 443)" --> INTERNET
    DIAG -. "DNS + TLS Probe (Port 443)" .-> INTERNET
    INTERNET -- "Interactions API (SSE Stream)" --> GEMINI

### Architectural Highlights
- **Tier 1 (Clients):** Both a Python terminal CLI client (directly satisfying the prompt) and an optional browser Web UI connect to the relay server over the local network (`TCP 8000`).
- **Tier 2 (Python Relay Server):** FastAPI + Uvicorn listens on `0.0.0.0:8000`, holds `GEMINI_API_KEY` securely in `.env` (clients never see the API key), runs live DNS/TCP/TLS diagnostics, streams responses over SSE, and logs messages + network telemetry to SQLite.
- **Tier 3 (Google Gemini Cloud API):** Communicates over HTTPS/TLS 1.3 (`TCP 443`) using the official `google-genai` Interactions API (`gemini-4-hydrogen`) with stateful multi-turn context (`previous_interaction_id`).

---

## 4. Tech Stack

| Layer | Technology | Purpose & Rationale |
| :--- | :--- | :--- |
| **Runtime** | Python 3.13 + `venv` | Clean, isolated per-machine dependencies across teammates. |
| **AI SDK & Model** | `google-genai` (`>= 3.5.0`) + `gemini-4-hydrogen` | Current official Google SDK using the Interactions API (`client.interactions.create`), stateful conversations (`previous_interaction_id`), and SSE streaming. |
| **Backend Server** | `FastAPI` + `uvicorn[standard]` | Lightweight async server, native SSE streaming, and auto-generated interactive API docs at `/docs` for demos and screenshots. |
| **CLI Client** | Python + `httpx` + `rich` | Satisfies the terminal client requirement with streamed output, `/stats`, `/diag`, and `/history` commands. |
| **Web Client** | Vanilla HTML / CSS / JS | Served directly by FastAPI—no Node.js/React build step required. |
| **Database** | `SQLite` (`sqlite3`) | Built into Python with zero setup; easy to inspect and screenshot in *DB Browser for SQLite*. |
| **Network Diagnostics** | Python `socket`, `ssl`, `time` | Live DNS lookup, TCP handshake timing, TLS version/cipher inspection, and request RTT measurement. |
| **Secrets / Config** | `python-dotenv` (`.env`) | Keeps `GEMINI_API_KEY` out of source code and Git history. |

---

## 5. Project Scaffold (Directory Structure)

```text
gemini-net-chat/
├── .env.example              # Safe template showing GEMINI_API_KEY=your_key_here
├── .gitignore                # Ignores .env, .venv/, *.db, __pycache__/
├── requirements.txt          # google-genai, fastapi, uvicorn[standard], httpx, rich, python-dotenv
├── README.md                 # Setup & run instructions for all teammates
│
├── server/
│   ├── __init__.py
│   ├── main.py               # FastAPI app, routes, SSE streaming, serves web UI
│   ├── gemini_service.py     # Wrapper around google-genai Interactions API + error handling
│   ├── database.py           # SQLite schema & queries (sessions, messages, latency/tokens)
│   ├── network_diag.py       # DNS lookup, TCP connect timing, TLS certificate/cipher check
│   └── schemas.py            # Pydantic request/response models
│
├── client/
│   └── cli_client.py         # Interactive Python terminal client (streaming + /stats, /diag, /history)
│
├── web/
│   ├── index.html            # Browser chat UI + live network diagnostics panel
│   ├── style.css             # Styling
│   └── app.js                # Fetch + SSE stream reader + history viewer
│
└── docs/
    ├── topology/             # Visio / draw.io topology source & exported PNGs
    └── screenshots/          # Captured evidence for Report Section 4
```

---

## 6. Core API Endpoints

| Method & Path | Description |
| :--- | :--- |
| `GET /` | Serves the browser Web UI (`web/index.html`). |
| `GET /api/health` | Quick server health and local LAN IP status check. |
| `GET /api/diagnostics` | Runs DNS resolution, TCP connect latency, and TLS version/cipher inspection against `generativelanguage.googleapis.com:443`. |
| `POST /api/chat` | Accepts `{ prompt, session_id }`, streams Gemini's reply back via **SSE**, logs client IP + latency + token count to SQLite, and preserves context via `previous_interaction_id`. |
| `GET /api/history` | Returns saved conversations and network telemetry records from SQLite. |

---

## 7. Suggested Team Role Split (3–4 Members)

- **Member 1 — Backend & AI Integration:** `server/main.py`, `server/gemini_service.py`, `server/schemas.py` (FastAPI server, Gemini Interactions API, SSE streaming, graceful timeout/rate-limit/offline error handling).
- **Member 2 — Networking & Data Layer:** `server/network_diag.py`, `server/database.py` (DNS/TCP/TLS diagnostics, RTT telemetry, SQLite schema/queries, Wireshark/packet/LAN testing).
- **Member 3 — Clients & UI:** `client/cli_client.py` and `web/` (Python CLI client with `httpx` + `rich` and browser Web UI).
- **Member 4 *(or shared across 3 members)* — Topology, Testing & Report Lead:** Visio/draw.io topology diagram, 2-laptop LAN demo testing, validation/error screenshots, IEEE citations, and final report assembly.

---

## 8. Local Machine Setup & GitHub Push Guide (Windows PowerShell)

> **OneDrive Tip:** Avoid storing `.venv/` and `.git/` inside a OneDrive-synced folder, as OneDrive file locking and syncing thousands of virtual-environment files often causes errors. Keep the code repository in a local path such as `C:\Projects\gemini-net-chat` and keep your Word/PDF report in OneDrive.

### Step 1: Create the Project Folder
```powershell
mkdir C:\Projects\gemini-net-chat
cd C:\Projects\gemini-net-chat

mkdir server, client, web, docs\topology, docs\screenshots
```

### Step 2: Create & Activate the Python Virtual Environment
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```
If PowerShell blocks script execution, run this once and re-run `Activate.ps1`:
```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

### Step 3: Create `requirements.txt` and Install Dependencies
Create `requirements.txt` in the project root:
```text
google-genai>=3.5.0
fastapi
uvicorn[standard]
httpx
rich
python-dotenv
```
Install into the active `.venv`:
```powershell
pip install -r requirements.txt
```

### Step 4: Protect Secrets Before Initializing Git
1. **Create `.gitignore`** in the project root:
   ```gitignore
   # Secrets
   .env

   # Python virtual environment & cache
   .venv/
   __pycache__/
   *.pyc

   # Local SQLite database
   *.db
   *.sqlite3

   # OS / IDE junk
   .DS_Store
   Thumbs.db
   .vscode/
   .idea/
   ```
2. **Create `.env.example`** (safe to commit so teammates know what variable to set):
   ```env
   GEMINI_API_KEY=your_gemini_api_key_here
   ```
3. **Create `.env`** (local only—never commit):
   ```env
   GEMINI_API_KEY=AIza...your_real_key_here
   ```
4. **Create `README.md`** documenting the project summary and setup steps.

### Step 5: Initialize Git Locally & Verify Before Committing
Set your Git identity once per machine if needed:
```powershell
git config --global user.name "Your Name"
git config --global user.email "your-email@example.com"
```
Initialize the repository and verify `.env` and `.venv/` are ignored:
```powershell
git init -b main
git status
```
> **Safety Check:** `git status` **must** list `.gitignore`, `.env.example`, `requirements.txt`, and `README.md`, and **must NOT** list `.env` or `.venv/`.

Commit the initial scaffold:
```powershell
git add .
git commit -m "Initial project scaffold and setup"
```

### Step 6: Create the GitHub Repository & Push
1. On [github.com](https://github.com), click **`+` → New repository** and name it `gemini-net-chat`.
2. Leave *Add a README*, *Add .gitignore*, and *Choose a license* **unchecked** so the remote starts empty.
3. Link and push from PowerShell:
   ```powershell
   git remote add origin https://github.com/<YOUR-USERNAME>/gemini-net-chat.git
   git push -u origin main
   ```
4. Invite teammates via **Settings → Collaborators → Add people**.

### Step 7: Teammate Onboarding & Branch Workflow
Teammates clone and set up locally with:
```powershell
git clone https://github.com/<YOUR-USERNAME>/gemini-net-chat.git
cd gemini-net-chat
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
# Paste personal GEMINI_API_KEY into .env
```

For feature work, use branches and Pull Requests so teammates do not overwrite each other:
```powershell
git checkout main
git pull
git checkout -b feat/network-diagnostics
# ... implement changes ...
git add .
git commit -m "Add DNS and TLS diagnostics module"
git push -u origin feat/network-diagnostics
```

---

## 9. Final Report Structure & Quality Checklist

Required sections from `PROJECT Requirements.pdf`:
1. **Cover Page** — Project title, course (`CPAN-226`), group member names, date.
2. **Table of Contents** — With accurate page numbers.
3. **1. Introduction** — Project objective and specific goals.
4. **2. Background and Literature Review** — Underlying networking protocols and tools (HTTP/HTTPS, TLS 1.3, DNS, TCP, SSE streaming, REST/JSON, SQLite, Gemini API) and documentation studied.
5. **3. Design and Implementation**
   - Brief overview of how the system works.
   - **Topology / Architecture Diagram** created in **Visio or equivalent** (e.g., draw.io / Cisco Packet Tracer) with labeled devices and proper device/media icons.
   - Description of functional modules and features.
   - Step-by-step implementation, code walkthrough, and configuration steps.
6. **4. Results and Discussions** — Clear screenshots with explanations covering:
   - Server startup & FastAPI `/docs`
   - CLI client streaming & Web UI chat
   - Multi-turn context memory & 2-laptop LAN relay test
   - `/api/diagnostics` output (DNS, TCP connect time, TLS cipher, RTT)
   - SQLite database records in *DB Browser for SQLite*
   - Error handling tests (offline/timeout, invalid input, rate limit)
7. **5. Conclusion**
   - What the team learned.
   - Challenges faced and solutions implemented.
   - Future work / potential enhancements.
   - **Clear individual contribution breakdown for every team member.**
8. **References** — Formatted strictly in **IEEE style** (e.g., `[1] Author/Org, "Title," ...`).
9. **Appendices** *(Optional)* — Complete source code listings or environment setup reference.

### Pitfalls to Avoid (Observed in Sample Reports)
- **Never leak secrets in screenshots:** Redact or omit your real `GEMINI_API_KEY` from every terminal, `.env`, and code screenshot.
- **Do not use MS Paint for diagrams:** Use Visio, draw.io, or Cisco Packet Tracer with labeled devices and standard networking icons.
- **Do not skip member contributions or use raw URLs for references:** Include a clear per-member contribution list and properly formatted IEEE citations.
