# InsightFlow AI

[**Open the live demo**](https://insightflow-ai-demo.onrender.com/) · [API schema](https://insightflow-ai-demo.onrender.com/api/openapi.json) · [Service health](https://insightflow-ai-demo.onrender.com/api/health)

InsightFlow AI is a read-only delivery assistant for exploring **99,441 historical Olist purchases**. Ask about late deliveries, compare months or states, and check what a fictional support handbook says about the results.

> **How many orders were late in August 2018, and should those customers automatically receive a refund?**

**Delivery data** — 393 of 6,351 eligible orders purchased in August arrived late (6.188%).

**Handbook** — “A late delivery alone does not qualify an order for an automatic refund. A support agent must review the promised date and the delivery record before deciding whether to offer a refund.” [Read the exact passage in DL-01](https://insightflow-ai-demo.onrender.com/api/policies/DL-01).

The demo uses React, TypeScript, FastAPI and LangGraph. Rules select the tools, Python calculates the results, and keyword search retrieves policy passages. **The public demo runs without an LLM.**

## Try a conversation

Ask the question above, then enter these prompts in order in the same chat.

| Ask | What to look for |
| --- | --- |
| Compare with July | July 2018 had 208 late orders out of 6,156 (3.379%). That’s 185 fewer than August and a late rate 2.809 percentage points lower. |
| Which state had the highest late rate? | The scope changes to the full archive. Alagoas leads with 85 late orders out of 397 (21.411%). |
| How many were on time? | The assistant remembers Alagoas and returns 312 on-time orders. |
| Does the policy cover express shipping? | The assistant says it found no verified passage. |

Open **Analytics** to sort the results, filter by destination and export a CSV. Try the **30+ eligible orders** filter to see why sample size matters. September 2016 has a 100% late rate based on just one eligible order.

In **Handbook**, search for `refund` or a section code such as `RT-01`. In **Assistant**, choose **Review queue** to see which two of 20 fictional orders a saved model ranking puts first.

## How a mixed question works

```mermaid
flowchart TD
    A[React question form] --> B[FastAPI session and follow-up resolution]
    B --> C[LangGraph rule-based planner]
    C --> D[Calculate delivery metrics]
    C --> E[Search the handbook]
    D --> F[Combine results with source links]
    E --> F
```

- [Conversation memory](site/flow_memory/session.py) keeps the active filters and a revision number. For comparisons, it recalculates both rates from the counts before rounding the difference.
- [The planner](site/flow_agent/planner.py) identifies the parts of the question. [The graph](site/flow_agent/graph.py) can run the relevant tools in parallel and return a partial answer if only one part has support.
- [The analytics tool](site/archive.py) reads 565 purchase-month and destination-state groups. The [archive summary](https://insightflow-ai-demo.onrender.com/api/analytics/summary) counts 96,470 eligible orders and 6,534 late deliveries (6.773%). Eligibility requires recorded delivery outcomes and item data. Groups with zero eligible orders have no late rate.
- [Policy search](site/policy_rag/core.py) ranks 11 fictional sections by weighted keywords. [The policy tool](site/ops.py) checks the match against the handbook before quoting it.

## What this repository includes

Running this repository locally gives you the same edition as the public demo. The full development system is maintained separately.

| Feature | This repository and live demo | Separate development system |
| --- | --- | --- |
| Analytics | Aggregated Olist snapshot | PostgreSQL queries |
| Policy search | Weighted keywords and coverage checks | Keywords and vector search with pgvector |
| Policy response | Exact passage and citation | Exact passage plus an optional Phi-3 draft |
| Order review | Saved ranking for a sample batch | Model inference on sample orders |

Both editions focus on Olist data. The demo has no dataset upload, order editing or refund processing. Anyone can use it without signing in. Keep personal information out of questions.

## Run the demo locally

Use Python 3.12. The repository includes the compiled frontend and data snapshot, so the demo needs no database, model download or API key.

```sh
git clone https://github.com/Muralikrishna019/InsightFlow-Demo.git
cd InsightFlow-Demo
python -m venv .venv
```

Activate the environment with `.\.venv\Scripts\Activate.ps1` in Windows PowerShell or `source .venv/bin/activate` in Bash. Then run each command in the same terminal.

```sh
cd site
python -m pip install -r requirements.txt
python check_release.py
python -m uvicorn server:create --factory --host 127.0.0.1 --port 8011 --workers 1 --no-access-log
```

Open the [local dashboard](http://127.0.0.1:8011/) or the [local API schema](http://127.0.0.1:8011/api/openapi.json).

### Verify the release

[The release checks](site/check_release.py) exercise 16 scenarios, including aggregate totals, filtered rates, policy citations, unsupported questions, session isolation and stale revisions. The local script also checks static file access and request handling. Look for these final two lines.

```text
Stage 19 checks: 16/16
PASS static file boundary and request checks
```

### Rebuild the frontend

Only needed after editing [the React source](frontend/src). From the repository root, use Node.js 24. The last command replaces the contents of `site/dist`.

```sh
cd frontend
npm ci
npm run build -- --outDir ../site/dist --emptyOutDir
```

## Deployment

[render.yaml](render.yaml) defines one Free Python web service. The build runs the release checks before startup. FastAPI serves the frontend and API from the same origin. Render checks `/api/health`. The first request after inactivity can take about a minute.

One worker keeps conversation state in memory. Sessions expire after 30 idle minutes or a restart. The app can also evict sessions at capacity. Start a new chat if a session expires.

## Data and attribution

Olist provides the [Brazilian E-Commerce Public Dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). The adapted data groups purchases by month and destination state and calculates eligibility, late counts and rates. It is shared under the same license.

The fictional handbook and sample orders are teaching examples. They do not represent Olist or any merchant. [Frontend license notices](site/licenses) cover the bundled third-party assets.
