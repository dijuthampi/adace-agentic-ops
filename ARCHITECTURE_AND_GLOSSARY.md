# AdAce Agentic Ops - System Architecture, Codebase Reference & Engineering Glossary

> **Document Type:** Production Engineering Architecture & Architectural Reference  
> **Platform:** `adace-agentic-ops` (Enterprise Agentic AI Workflow Automation for Amazon Ads)  
> **Target Audience:** Distributed Systems Architects, AdTech Engineers, AI Engineers, and PHP/Laravel Developers migrating to / integrating with Python Agentic Systems  
> **Scope:** Full-system topology, dual-database data flow, file-by-file component mapping, stack comparison with Laravel, and an authoritative AdTech/AI engineering glossary.

---

## 1. System Architecture & Data Flow

`adace-agentic-ops` is an enterprise-grade agentic AI platform designed to sit directly on top of the production Amazon Advertising relational schema (`adace` / `boonzeads`). It automates campaign management through cyclic state graphs, Model Context Protocol (MCP) tool execution, deterministic Python guardrails, and true asynchronous Human-In-The-Loop (HITL) pause-and-resume workflows.

### 1.1 Dual-Database Topology & Network Bridging

The system maintains a strict **Dual-Database Hybrid Topology** that decouples high-volume OLTP Amazon Ads operations from agentic cognitive checkpoints and audit logs:

```text
+----------------------------------------------------------------------------------------------------+
|                                      DUAL-DATABASE TOPOLOGY                                        |
+----------------------------------------------------------------------------------------------------+
|  1. ADACE OLTP RELATIONAL DATABASE (MySQL 8.0 / MariaDB 10.x)                                      |
|     • Driver: Async SQLAlchemy 2.0 via `aiomysql`                                                  |
|     • Connection URI: mysql+aiomysql://root:@host.docker.internal:3306/boonzeads                    |
|     • Purpose: Live advertising entity state, bid/budget mutation ledger, optimizer parameters    |
|     • Key Tables: sellers, seller_communication_management, campaigns, campaign_optimizers,         |
|                   campaign_metrics, keyword_reports, search_terms, adace_status_logs               |
+----------------------------------------------------------------------------------------------------+
                                               ▲
                                               │ MCP Tools / Async Sessions
                                               ▼
+----------------------------------------------------------------------------------------------------+
|  FASTAPI APPLICATION CONTAINER (`adace_agentic_api` @ port 8000)                                  |
|  • LangGraph StateGraph Execution Engine (`analyze` ➔ `plan` ➔ `auto_exec` ➔ `hitl` ➔ `finalize`)   |
|  • MCPServer v2 Tool Interface Layer (Strict seller_id scoping & deterministic guardrail enforcement)  |
+----------------------------------------------------------------------------------------------------+
                                               ▲
                                               │ State Checkpoints & Audit Events
                                               ▼
+----------------------------------------------------------------------------------------------------+
|  2. AGENT STATE & AUDIT LEDGER (PostgreSQL 16 Alpine @ container port 5432 / host 5434)            |
|     • Driver: Async SQLAlchemy 2.0 via `asyncpg` + `psycopg[binary,pool]`                          |
|     • Connection URI: postgresql+asyncpg://agent_user:agent_pass@localhost:5433/agent_state       |
|     • Purpose: Durable LangGraph state checkpointers, thread histories, node transition traces    |
|     • Key Tables: agent_workflow_runs, agent_audit_events, checkpoints, checkpoint_blobs           |
+----------------------------------------------------------------------------------------------------+
```

#### The `host.docker.internal` Bridging Strategy
When running `adace_agentic_api` within Docker Compose on Windows, local host services (such as Laragon's MySQL/MariaDB server running on host port `3306`) are not reachable via `localhost`. The platform configures Docker networking via `host.docker.internal`:
- **Docker Compose Networking:** Containers attach to the `adace_network` bridge driver.
- **Laragon MariaDB Access:** The `.env` variable `ADACE_MYSQL_URL=mysql+aiomysql://root:@host.docker.internal:3306/boonzeads` routes traffic across the Docker virtual bridge gateway directly into the host OS's Laragon MySQL daemon.
- **Sandbox Fallback:** When working completely self-contained without Laragon, the compose file provisions `adace_mysql` (MySQL 8.0 on host port `3307`), seeded from `db/mysql/init.sql`.

---

### 1.2 End-to-End Execution Lifecycle Flow

The complete request-to-mutation lifecycle flows through distinct architectural layers:

```mermaid
sequenceDiagram
    autonumber
    actor Operator as AdAce Operator / Client
    participant FastAPI as FastAPI Gateway (app/main.py)
    participant Router as API Endpoints (app/api/v1/endpoints/workflows.py)
    participant Graph as LangGraph Engine (app/agent/adops_graph.py)
    participant Planner as Dual-Mode Planner (app/agent/planner.py)
    participant MCP as MCPServer v2 (app/mcp/adace_server.py)
    participant MySQL as MySQL / MariaDB (OLTP)
    participant Postgres as PostgreSQL (State & Checkpoints)

    Operator->>FastAPI: POST /api/v1/workflows/sellers/1/run {"objective": "Scale Q4 winners"}
    FastAPI->>Router: run_workflow_for_seller(seller_id=1)
    Router->>Postgres: Upsert AgentWorkflowRun (status="running")
    Router->>Graph: ainvoke(initial_state, thread_id="wf_adops_1_...")
    
    rect rgb(240, 245, 255)
        Note over Graph,MCP: Stage 1: Analyze Account
        Graph->>MCP: get_seller_guardrails(seller_id=1)
        MCP->>MySQL: SELECT sellers, seller_communication_management
        Graph->>MCP: get_campaign_performance(seller_id=1)
        MCP->>MySQL: SELECT campaigns, optimizers, metrics
        Graph->>MCP: find_bleeding_search_terms(seller_id=1)
        MCP->>MySQL: SELECT search_terms (clicks >= threshold, orders = 0)
        Graph->>MCP: find_oob_scaling_candidates(seller_id=1)
        MCP->>MySQL: SELECT campaigns (spend/budget >= 80%, ROAS >= 3.0)
        Graph->>Postgres: Record AgentAuditEvent (node="analyze_account", event="analysis")
    end

    rect rgb(245, 255, 240)
        Note over Graph,Planner: Stage 2: Plan Actions (Gemini Multi-Tier Cascade)
        Graph->>Planner: plan_adops_actions(seller_id=1, guardrails, analytics)
        Planner->>Planner: Try Gemini 2.5 Flash ➔ Fallback 2.5 Flash-Lite ➔ Rule Engine
        Planner->>Planner: Enforce Deterministic Python Clamps (DNT, bid <= cap, +20% limit)
        Graph->>Postgres: Record AgentAuditEvent (node="plan_actions", event="plan_created")
    end

    rect rgb(255, 250, 240)
        Note over Graph,MCP: Stage 3: Autonomous Execution (Tier 1 & Tier 2)
        Graph->>MCP: add_negative_keyword(CAMP102, "fake oil", "NEGATIVE_EXACT")
        MCP->>MySQL: INSERT INTO adace_status_logs (module_id=3, action_id=1)
        Graph->>MCP: adjust_keyword_bid(KW102_01, new_bid=1.60)
        MCP->>MySQL: UPDATE keyword_reports, INSERT INTO adace_status_logs (module_id=6, action_id=2)
        Graph->>Postgres: Record AgentAuditEvent (node="execute_autonomous", event="auto_executed")
    end

    rect rgb(255, 240, 245)
        Note over Graph,Operator: Stage 4: Conditional Routing & HITL Interrupt
        Graph->>Graph: route_after_autonomous()
        alt increase_budget_option != 1 (Approval Required, e.g., Seller 1)
            Graph->>Postgres: Record AgentAuditEvent (event="hitl_interrupted", tier=3)
            Graph->>Postgres: Update AgentWorkflowRun (status="pending_approval")
            Graph-->>Router: interrupt({"thread_id": "...", "pending_actions": [CAMP101]})
            Router-->>Operator: 201 Created (status="pending_approval", thread_id="...")
            
            Note over Operator,Router: Human Review & Resume
            Operator->>Router: POST /api/v1/workflows/{thread_id}/resume {"approved": true, "reviewer": "Diju Thampi"}
            Router->>Graph: ainvoke(Command(resume={"approved": true}))
            Graph->>MCP: scale_campaign_budget(CAMP101, 650.00, human_approved=True)
            MCP->>MySQL: UPDATE campaigns.budget, INSERT INTO adace_status_logs (module_id=14, action_id=2)
            Graph->>Postgres: Record AgentAuditEvent (event="hitl_resumed", tier=3)
        else increase_budget_option == 1 (Autonomous Pre-Approved, e.g., Seller 2)
            Graph->>MCP: scale_campaign_budget(CAMP201, 1560.00, human_approved=False)
            MCP->>MySQL: UPDATE campaigns.budget, INSERT INTO adace_status_logs
        end
    end

    rect rgb(240, 255, 255)
        Note over Graph,Postgres: Stage 5: Finalize & State Persistence
        Graph->>Postgres: Update AgentWorkflowRun (status="completed")
        Graph->>Postgres: Record AgentAuditEvent (node="finalize_report", event="completed")
        Graph-->>Router: Final State
        Router-->>Operator: 200 OK (status="completed")
    end
```

---

## 2. Technology Stack, Tools & Libraries (With PHP/Laravel Equivalents)

For engineers familiar with the PHP/Laravel ecosystem, the table below provides a side-by-side conceptual translation of every core dependency utilized in `adace-agentic-ops`:

| Library / Tool | Version | Purpose in `adace-agentic-ops` | Conceptual PHP / Laravel Equivalent | Key Differences & Advantages |
| :--- | :--- | :--- | :--- | :--- |
| **FastAPI** | `>=0.115.0` | Asynchronous high-performance REST API framework providing dependency injection (`Depends`), OpenAPI / Swagger generation, and Pydantic request/response serialization. | **Laravel Routing, Controllers & Form Requests** (or **Lumen**) | Native async event loop (`async/await`); built directly on ASGI (Starlette) for non-blocking I/O during heavy LLM and multi-DB network operations. |
| **Uvicorn** | `>=0.32.0` (standard) | Lightning-fast ASGI web server implementation using `uvloop` and `httptools` to serve FastAPI asynchronously. | **FrankenPHP**, **Laravel Octane** (Swoole / RoadRunner), or **PHP-FPM** | Native event-driven concurrency in a single process without needing worker restarts or thread-pool overhead. |
| **LangGraph** | `>=0.2.50` | Stateful, multi-actor cyclic agent orchestration engine. Manages state machines with nodes, conditional edges, and true durable checkpoints. | **Laravel Workflow** / **Spatie Model States** / Custom finite state machines | Implements true runtime suspension via `interrupt()` and resumption via `Command(resume=...)` without bespoke database polling loops. |
| **google-genai** | `>=1.0.0` | Official Google GenAI SDK used to query Google Gemini models (`gemini-2.5-flash`, `gemini-2.5-flash-lite`) with structured JSON schema outputs. | **Prism PHP (`prism-php/prism`)** or custom Guzzle OpenAI/Gemini clients | Native async client (`client.aio.models.generate_content`) with structured JSON mime-type validation and type-safe configuration. |
| **MCP / MCPServer (MCP v2)** | `>=1.2.0` | Model Context Protocol implementation exposing standard tool contracts (`@mcp.tool()`) that decouple tool definitions from LLM prompts. | **Laravel Service Layer Interfaces / Plugin Toolkits** | Industry standard protocol (Anthropic / open standard) for publishing callable capabilities to any AI agent or IDE. |
| **SQLAlchemy (Async)** | `>=2.0.36` | Enterprise object-relational mapping (ORM) with declarative mapping (`Mapped`, `mapped_column`), Unit of Work, and async session management. | **Eloquent ORM** | Data Mapper pattern decoupling domain entities from raw queries; supports atomic transactions across multiple discrete async database engines. |
| **aiomysql** | `>=0.2.0` | Pure-Python asynchronous database driver for MySQL and MariaDB, utilizing asyncio connection pooling. | **`ext-pdo_mysql`** or **ReactPHP MySQL** | Non-blocking database calls; prevents threads from freezing during large analytical queries on `search_terms` or `campaign_metrics`. |
| **asyncpg** | `>=0.30.0` | High-performance asynchronous PostgreSQL database client library utilizing binary wire protocol communication. | **`ext-pdo_pgsql`** or **Laravel PostgreSQL Driver** | Bypasses C-extensions where possible, achieving up to 5x higher throughput than standard DB-API drivers for checkpointer blob reads/writes. |
| **psycopg (v3)** | `>=3.2.0` (`[binary,pool]`) | Modern PostgreSQL adapter for Python providing robust connection pooling for LangGraph checkpointers. | **Laravel Database Pool / Swoole Postgres Pool** | Used by `langgraph-checkpoint-postgres` for thread-safe session acquisition. |
| **Pydantic v2** | `>=2.9.0` | Fast data validation and parsing using Python type hints, compiled into Rust (`pydantic-core`). | **Laravel FormRequests**, **Spatie Laravel-Data**, or **Webmozart Assert** | Enforces strict schemas and data coercion (e.g. integer `1`/`0` to string `"active"`/`"inactive"`) prior to controller invocation. |
| **pydantic-settings** | `>=2.6.0` | Type-safe environment management parsing `.env` files with automatic type casting and casing rules. | **Laravel `config/*.php`** & **`Dotenv` (`vlucas/phpdotenv`)** | Automatically maps environment variables to strongly-typed class attributes with validation on startup. |
| **httpx** | `>=0.27.0` | Async HTTP client supporting HTTP/1.1 and HTTP/2 for testing and external REST communications. | **`Illuminate\Support\Facades\Http`** (Laravel HTTP Client / Guzzle) | Fully async (`AsyncClient`) with `ASGITransport` support to test API endpoints in-memory without network binding. |
| **Pytest** | `>=8.3.0` | Leading Python testing framework supporting fixtures, parameterized tests, and structured assertions. | **PHPUnit** / **Pest PHP** | Clean fixture dependency injection (`@pytest.fixture`) and expressive pythonic assertions without verbose boilerplate. |
| **pytest-asyncio** | `>=0.24.0` | Pytest extension providing native coroutine execution (`@pytest.mark.asyncio`) with function-scoped event loops. | **Pest PHP Async** or **PCOV** | Seamlessly tests async database transactions, MCP tools, and LangGraph workflow graphs. |
| **Docker & Compose** | `v2.x` | Containerization engine and multi-service topology manager (`api`, `adace_mysql`, `agent_pg`). | **Laravel Sail** / **Docker Compose** | Reproducible dual-database topology isolating MySQL OLTP and Postgres checkpointers with healthcheck triggers. |

---

## 3. File-by-File Codebase Map

Below is an exhaustive inventory of every file and directory across the `adace-agentic-ops` repository:

```text
adace-agentic-ops/
├── .env                              # Environment variable configuration (DB URLs, API keys, Log levels)
├── .env.example                      # Template environment file for setup
├── .gitignore                        # Git exclusion rules (__pycache__, volumes, .env)
├── Dockerfile                        # Multi-stage Python 3.12-slim container definition
├── docker-compose.yml                # Dual-DB service topology (api, adace_mysql, agent_pg)
├── pyproject.toml                    # Pytest configuration (asyncio mode & loop scoping)
├── pytest.ini                        # Pytest runtime configuration
├── requirements.txt                  # Locked application dependencies
├── README.md                         # Project overview, 5-minute quickstart & curl verification guide
├── ARCHITECTURE_AND_GLOSSARY.md      # This comprehensive architecture & glossary document
├── docs/
│   └── ARCHITECTURE.md               # Visual Mermaid sequence and architecture diagrams
├── db/
│   └── mysql/
│       └── init.sql                  # AdAce production MySQL schema seed (Sellers 1 & 2, Campaigns, Metrics)
└── app/
    ├── __init__.py                   # App package initialization
    ├── main.py                       # FastAPI application entrypoint, lifespan events & middleware
    ├── core/
    │   ├── __init__.py               # Core package initialization
    │   └── config.py                 # Pydantic Settings class (ADACE_MYSQL_URL, AGENT_PG_URL, Gemini config)
    ├── db/
    │   ├── __init__.py               # DB package initialization
    │   ├── mysql.py                  # MySQL engine, sessionmaker, AdAceBase, and health probe
    │   └── postgres.py               # PostgreSQL engine, sessionmaker, AgentBase, init_agent_db, and health probe
    ├── models/
    │   ├── __init__.py               # Models package initialization
    │   ├── adace.py                  # AdAce OLTP SQLAlchemy models (Seller, Campaign, Metric, Optimizer, etc.)
    │   └── agent.py                  # Agent State SQLAlchemy models (AgentWorkflowRun, AgentAuditEvent)
    ├── schemas/
    │   ├── __init__.py               # Schema exports
    │   ├── health.py                 # HealthResponse and DatabaseStatus schemas
    │   ├── seller.py                 # SellerGuardrailsSchema, CampaignOverviewSchema, CampaignMetricSummarySchema
    │   ├── mcp.py                    # MCPToolInfo, MCPToolsListResponse, SellerAnalysisResponse
    │   ├── workflow.py               # RunWorkflowRequest, ResumeWorkflowRequest, WorkflowRunResponse
    │   └── audit.py                  # AuditTrailItem, UnifiedAuditTrailResponse, WorkflowRunSummary
    ├── mcp/
    │   ├── __init__.py               # MCP package initialization
    │   └── adace_server.py           # MCPServer v2 instance exposing 7 production AdOps tools
    ├── agent/
    │   ├── __init__.py               # Agent package initialization
    │   ├── planner.py                # Dual-mode planner (Gemini 2.5 Flash -> Flash-Lite -> Rule Engine)
    │   └── adops_graph.py            # LangGraph StateGraph, nodes, conditional edges, and HITL interrupt gate
    ├── api/
    │   ├── __init__.py               # API package initialization
    │   └── v1/
    │       ├── __init__.py           # V1 package initialization
    │       ├── router.py             # Main API v1 routing registry assembling all endpoints
    │       └── endpoints/
    │           ├── __init__.py       # Endpoints package initialization
    │           ├── health.py         # GET /api/v1/health (concurrent DB health & latency monitoring)
    │           ├── sellers.py        # GET /api/v1/sellers/{id}/overview (guardrails, HITL options, campaigns)
    │           ├── mcp_tools.py      # GET /api/v1/mcp/tools, GET /sellers/{id}/analyze, POST /execute
    │           ├── workflows.py      # POST /workflows/sellers/{id}/run, GET /{id}, POST /{id}/resume
    │           └── audit.py          # GET /audit/sellers/{id}/trail, GET /audit/sellers/{id}/workflows
    └── tests/
        ├── __init__.py               # Test package initialization
        ├── test_health_and_sandbox.py# Unit & integration tests for health checks and seller overview
        ├── test_mcp_tools.py         # Unit tests for all 7 MCP tools and deterministic guardrails
        ├── test_langgraph_workflows.py# Unit tests for LangGraph execution, HITL pause, and resume flows
        └── test_audit_trail.py       # Unit tests for cross-database audit trail merging and history
```

---

### 3.1 The 7 Production MCP AdOps Tools (`app/mcp/adace_server.py`)

Every tool in `app/mcp/adace_server.py` is registered with `@mcp.tool()`, strictly requires `seller_id: int` as its first parameter for multi-tenant isolation, and deterministically checks safety constraints:

| Tool Name | Risk Tier | Access Mode | Parameters | Purpose & Deterministic Guardrails |
| :--- | :--- | :--- | :--- | :--- |
| **`get_seller_guardrails`** | Read-Only | Query | `seller_id: int` | Fetches seller safety caps (`max_bid_cap`, `max_budget_cap`, `neg_key_max_no_orders`, `status`) and communication approval rules (`increase_budget_option`, `day_parting_option`). Flags whether budget increases require human sign-off (`requires_hitl_approval`). |
| **`get_campaign_performance`** | Read-Only | Query | `seller_id: int` | Joins `Campaign`, `CampaignOptimizer`, and `CampaignMetric` tables to compute spend utilization %, active status, ACOS, and ROAS. Emits normalized `state` (`"enabled"`/`"paused"`). |
| **`find_bleeding_search_terms`** | Read-Only | Query | `seller_id: int` | Identifies search terms from customer queries where `units_sold_clicks_7d == 0` and `clicks >= threshold`. **Guardrail:** Strictly excludes campaigns where `dnt == 1` (Do Not Touch brand defense). |
| **`find_oob_scaling_candidates`** | Read-Only | Query | `seller_id: int` | Discovers enabled campaigns with spend utilization $\ge 80\%$ and strong efficiency ($\text{ROAS} \ge 3.0$). Computes $+30\%$ scaled budget capped at `max_budget_cap`. Flags `requires_hitl_approval = (increase_budget_option != 1)`. |
| **`add_negative_keyword`** | Tier 1 | Mutation | `seller_id: int`, `campaign_str_id: str`, `keyword_text: str`, `match_type: str`, `reason: str` | **Autonomous Bleeder Elimination:** Adds negative exact keyword. **Guardrail:** Rejects if campaign has `dnt == 1`. Logs execution to MySQL `adace_status_logs` (`module_id=3`, `action_id=1`). |
| **`adjust_keyword_bid`** | Tier 2 | Mutation | `seller_id: int`, `keyword_id: str`, `new_bid: float`, `reason: str` | **Bounded Autonomous Optimization:** Adjusts keyword bid. **Guardrails:** Checks parent campaign `dnt == 0`, enforces `new_bid <= max_bid_cap`, and restricts single-step increases to $\le 20\%$ of current bid. Logs before/after bid in `adace_status_logs` (`module_id=6`, `action_id=2`). |
| **`scale_campaign_budget`** | Tier 3 | Mutation | `seller_id: int`, `campaign_str_id: str`, `proposed_budget: float`, `human_approved: bool`, `reason: str` | **HITL Guardrailed Scaling:** Scales campaign daily budget. **Guardrails:** Enforces `dnt == 0`, `proposed_budget <= max_budget_cap`. If `increase_budget_option != 1` and `human_approved is False`, **aborts mutation** and returns `status="approval_required"`. When approved, updates `Campaign.budget` and logs before/after in `adace_status_logs` (`module_id=14`, `action_id=2`). |

---

## 4. Applied AI & AdTech Engineering Glossary

Below are comprehensive definitions of all specialized AI, distributed systems, and advertising technology concepts implemented within `adace-agentic-ops`, accompanied by concrete code references from the project:

### 1. Model Context Protocol (MCP)
- **Definition:** An open, standardized protocol developed to allow LLMs and agent frameworks to safely discover and invoke local or remote tools, data sources, and resources without hardcoding custom API prompts.
- **In `adace-agentic-ops`:** Implemented via `mcp.server.mcpserver.MCPServer("AdAce-AdOps-Server")` in `app/mcp/adace_server.py`. The 7 AdOps tools are decorated with `@mcp.tool()`. This decouples tool implementation from agent prompt logic, allowing tools to be queried via REST (`GET /api/v1/mcp/tools`) or hooked into IDEs and external agents.

### 2. LangGraph `StateGraph`, Nodes, Conditional Edges & `AdOpsAgentState`
- **Definition:** LangGraph is a library for building stateful, multi-actor applications with LLMs using graph structures.
  - **`AdOpsAgentState`:** A typed dictionary (`TypedDict`) passed between all nodes in the graph, containing volatile execution context (`thread_id`, `seller_id`, `guardrails`, `analytics`, `proposed_actions`, `auto_executed_actions`, `tier3_pending_actions`, `hitl_decision`, `status`).
  - **Nodes:** Async Python functions representing discrete tasks (`analyze_account`, `plan_actions`, `execute_autonomous_actions`, `human_approval_gate`, `finalize_report`).
  - **Conditional Edges:** Dynamic routing functions (`route_after_autonomous`). Based on the seller's `increase_budget_option`, the graph either routes directly to `finalize_report` (autonomous completion) or routes to `human_approval_gate` (suspension for human review).

### 3. Checkpointer & Durable State Persistence
- **Definition:** A mechanism that saves a snapshot of the graph's entire state at every superstep, allowing workflows to be safely suspended, resumed, or recovered after crashes or server restarts.
- **In `adace-agentic-ops`:** Uses `MemorySaver` in development and `langgraph-checkpoint-postgres` in production. Every state transition is written to disk alongside PostgreSQL models `AgentWorkflowRun` and `AgentAuditEvent`.

### 4. Human-in-the-Loop (HITL) `interrupt()` & `Command(resume=...)`
- **Definition:** A first-class orchestration pattern where an agent intentionally pauses execution at a high-risk decision boundary, waits indefinitely for external human authorization, and resumes without losing in-memory state.
- **In `adace-agentic-ops`:** Located in `app/agent/adops_graph.py` inside `human_approval_gate`:
  ```python
  # Suspends execution and returns control to API caller
  decision = interrupt({
      "thread_id": thread_id,
      "seller_id": seller_id,
      "pending_actions": tier3_pending,
      "message": "Human approval required for Tier 3 budget scaling",
  })
  ```
  When the operator submits `POST /api/v1/workflows/{thread_id}/resume`, the graph resumes execution exactly where it paused via `await adops_graph.ainvoke(Command(resume=resume_payload), config=config)`.

### 5. Deterministic Guardrails vs. Probabilistic LLM Reasoning
- **Definition:** The architectural separation between generative, probabilistic intelligence (LLMs deciding strategy) and deterministic safety logic (imperative Python rules that cannot be violated).
- **In `adace-agentic-ops`:** Even if an LLM (Gemini) hallucinatingly proposes increasing a budget by $+500\%$ or bidding on a protected campaign, `app/agent/planner.py` and `app/mcp/adace_server.py` enforce non-negotiable Python invariants:
  - If `campaign.optimizer.dnt == 1`, action is hard-blocked.
  - If `proposed_bid > max_bid_cap`, bid is clamped or rejected.
  - If `new_bid > current_bid * 1.20`, single-step limit triggers a clamp.
  - If `increase_budget_option == 2` and `human_approved is False`, mutation is blocked.

### 6. Do Not Touch (`dnt`) Brand Protection Flag
- **Definition:** An AdAce database column in `campaign_optimizers.dnt` (`1` = active, `0` = inactive) marking proprietary brand defense, executive-controlled, or highly sensitive campaigns that automated algorithms must never alter.
- **In `adace-agentic-ops`:** Every MCP action tool queries `optimizer.dnt`. If `dnt == 1`, the tool immediately halts with `{"status": "blocked", "reason": "Campaign has DNT flag enabled"}`. Example: Seller 1's `CAMP103` (`O3M-SP-BRAND-PROTECT`) has `dnt=1` and is completely safeguarded.

### 7. Risk-Tier Classification (Tier 1, Tier 2, Tier 3)
- **Definition:** A three-tiered risk management taxonomy governing what level of autonomous authority the agent possesses:
  - **Tier 1 (Autonomous Negative Harvesting):** Low risk. Zero-order bleeder search terms are negated without human intervention to immediately halt wasted spend.
  - **Tier 2 (Bounded Autonomous Bid Adjustments):** Medium risk. Keyword bids on high-ROAS winners are incremented up to a maximum step of $+20\%$, safely below the seller's `max_bid_cap`.
  - **Tier 3 (HITL Guardrailed Budget Scaling):** High risk. Daily campaign budgets are increased by $+30\%$ for out-of-budget campaigns. Requires operator approval unless the seller explicitly selected `increase_budget_option = 1`.

### 8. Out-of-Budget (OOB) Scaling, ROAS & ACoS Thresholds
- **Definition:** Key performance metrics in Amazon Advertising:
  - **OOB (Out of Budget):** A campaign whose daily spend nears or exhausts its budget before the end of the day ($\text{Spend Utilization} \ge 80\%$).
  - **ROAS (Return on Ad Spend):** $\text{Total Sales} / \text{Total Spend}$. A ROAS $\ge 3.0$ indicates strong efficiency.
  - **ACoS (Advertising Cost of Sales):** $(\text{Total Spend} / \text{Total Sales}) \times 100\%$. The inverse of ROAS.
- **In `adace-agentic-ops`:** `find_oob_scaling_candidates` identifies campaigns with $\ge 80\%$ budget utilization and $\text{ROAS} \ge 3.0$ as candidates for Tier 3 budget expansion.

### 9. Multi-Tenant Isolation (`seller_id` Scoping)
- **Definition:** A software architecture principle ensuring that data and operations for one tenant (Seller) are strictly segregated from other tenants, preventing cross-tenant data leaks or unauthorized mutations.
- **In `adace-agentic-ops`:** Every MCP tool query and API endpoint explicitly requires `seller_id: int` as an invariant filter:
  - `Campaign.seller_id == seller_id`
  - `KeywordReport.seller_id == seller_id`
  - When resuming a workflow via `POST /api/v1/workflows/{thread_id}/resume`, the system cross-checks the payload's `seller_id` against the workflow's owning `seller_id`. If they do not match, it returns `403 Forbidden ("Multi-tenant violation: You cannot resume a workflow belonging to another seller")`.

### 10. Resilient Multi-Model Fallback
- **Definition:** A graceful degradation strategy where the agent attempts to use advanced LLMs, but cascades through smaller models and ultimately into deterministic heuristics if APIs encounter timeouts, rate limits, or network failures.
- **In `adace-agentic-ops`:** Located in `app/agent/planner.py`:
  1. Primary: `gemini-2.5-flash` (Structured JSON output, temperature 0.2).
  2. Secondary Fallback: `gemini-2.5-flash-lite` (Fast, lightweight).
  3. Tertiary Safe Fallback: `_plan_deterministic()` (Direct Python rule engine calculating savings and $+30\%$ OOB candidates from SQL analytics).

### 11. Dual-Layer Immutable Audit Trail
- **Definition:** A compliance-grade ledger recording every cognitive step of the agent alongside the exact before-and-after values of any database mutation.
- **In `adace-agentic-ops`:** Reconciled via `GET /api/v1/audit/sellers/{seller_id}/trail`:
  - **Layer 1 (PostgreSQL `agent_audit_events`):** Records workflow node transitions (`analyze_account`, `plan_actions`, `hitl_interrupted`, `hitl_resumed`, `completed`).
  - **Layer 2 (MySQL `adace_status_logs`):** Records exact before/after bid and budget changes (`campaign_prv_budget` $\to$ `campaign_cur_budget`, `keywd_prev_bid` $\to$ `keywd_cur_bid`, `neg_keywd_product`). Timestamps are normalized to UTC for a unified, chronological compliance record.
