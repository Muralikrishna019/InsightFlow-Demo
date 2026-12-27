# InsightFlow AI | Delivery assistant

Explore 99,441 historical Olist purchases, compare delivery performance and look up exact passages in a fictional customer support handbook. The read-only demo also shows a saved review ranking for 20 invented orders.

## Try the demo

| Ask | What to look for |
| --- | --- |
| How many orders were late in August 2018, and should those customers automatically receive a refund? | 393 of 6,351 eligible orders. DL-01 explains the review requirement. |
| Compare with July | The chat retains the measure. July had 185 fewer late orders and a 2.809 percentage point lower late rate. |
| Which state had the highest late rate? | Alagoas, with 85 of 397 eligible orders late. |
| How many were on time? | The follow-up retains Alagoas and returns 312. |
| Does the policy cover express shipping? | The assistant abstains when the handbook lacks support. |

The Analytics tab filters and exports the full selected table. Use the 30-order cutoff to exclude very small groups. The Handbook tab searches by keyword or section code. The policies are fictional and do not represent Olist or any merchant.

## How it works

React and TypeScript provide the interface. FastAPI serves the compiled app and its API on one origin. LangGraph routes the question to the relevant tools and combines supported results. A session keeps the current filters and a revision number. Follow-up comparisons recompute the baseline and target from counts.

- **Analytics** uses 565 purchase-month and destination-state groups exported from a local PostgreSQL snapshot. Of 96,470 eligible orders, 6,534 were late. Eligibility requires recorded outcomes and item data. Rates use the eligible denominator, and an empty denominator has no rate.
- **Policies** use weighted keyword retrieval, coverage rules and verbatim citations from 11 training sections. The local development system also supports pgvector and Phi-3. This hosted edition does not call either service.
- **Review queue** displays the saved model ranking for one invented batch. It cannot score uploaded orders or issue refunds.
- **Sessions** expire after 30 idle minutes, on a service restart or when evicted at capacity. One worker keeps in-memory conversation state consistent. Use a new chat after a restart.

## Run locally

Use Python 3.12 and a virtual environment. From the repository root run

```sh
cd site
python -m pip install -r requirements.txt
python check_release.py
python -m uvicorn server:create --factory --host 127.0.0.1 --port 8011 --workers 1 --no-access-log
```

Open [the dashboard](http://127.0.0.1:8011/) or [the API schema](http://127.0.0.1:8011/api/openapi.json). The checks cover 16 development scenarios and verify that the static site does not serve the snapshot or Python files directly. The aggregate reports and fictional policies are accessible through public endpoints.

## Deployment

The root render.yaml defines one Free Python web service with a health check at `/api/health`. The build runs the checks before startup. The app needs no database connection, model download, persistent disk or API key. The server can sleep after inactivity. No authentication is provided. Use only public demo queries and keep personal information out of the questions.

The React source is in frontend. To rebuild the checked-in assets with Node 24, run the following from the repository root. The last command replaces the compiled site/dist folder.

```sh
cd frontend
npm ci
npm run build -- --outDir ../site/dist --emptyOutDir
```

## Attribution

The [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) is provided by Olist under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). The derived data groups purchases by month and destination state and computes eligibility, late counts and rates. The adapted Olist data is shared under the same license. The fictional policies and DEMO references are separate teaching examples. Third-party frontend license notices are in site/licenses and frontend/licenses.
