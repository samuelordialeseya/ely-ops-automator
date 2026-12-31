# ELY Ops Automator

Every night, this turns a family produce store's sales into one email: what to buy at the 4 AM market, and which orders to check.

The store uses [ELY.pos](https://github.com/samuelordialeseya/ELY-pos), a point of sale I built for it. Selling was quick, but closing the day still meant adding up orders by hand and guessing what to buy the next morning.

![The email's buying list, with advice to buy more, the same or less of each item](docs/slides/2-email.png)

## Try it

You need Python 3.11 or newer. The demo uses a made-up store, so there are no accounts, no keys and no email.

```bash
git clone https://github.com/samuelordialeseya/ely-ops-automator
cd ely-ops-automator
python -m venv .venv
.venv\Scripts\activate          # Mac and Linux: source .venv/bin/activate
pip install -e ".[dev]"
python -m ely_ops.main --demo
```

Open `output/email_preview_2026-11-14.html` to see the email. The same folder has the list of orders as a CSV file. Run the tests with `pytest`.

## How it works

```mermaid
flowchart LR
    A["GitHub Actions<br/>starts it at night"] --> B["Read the last 8 days<br/>of orders (read-only)"]
    B --> C["Add up every order again<br/>and compare with usual sales"]
    C --> D["Write the advice<br/>(Gemini, or fixed rules)"]
    C --> E["List of orders (CSV)"]
    D --> F["Email to the owner"]
    E --> F
```

![An order whose items add up to 423.94 pesos while the POS says 463.94](docs/slides/3-check.png)

## Choices I made

- **It can't change the store's data.** The code only has functions that read, so a bug here can't break the POS.
- **Python does the math, not the AI.** Totals use `Decimal`, which is exact to the centavo. Gemini only turns checked totals into advice, and it must answer in a fixed format.
- **The email still goes out without AI.** If Gemini is busy or its free limit is reached, fixed rules write the advice.
- **Customer names stay private.** They are never sent to Gemini, printed in the logs or saved on GitHub. Only the owner's email has them.
- **It costs nothing to run.** GitHub Actions, Gmail and Gemini's free tier cover it, with limits set in the code.

## What went wrong, and the fix

The first version asked for "today's" orders at 9 PM. GitHub starts scheduled jobs late when it is busy, and here that was often 4 to 15 hours. By then it was already the next day in Manila, so 39 of the first 40 nightly emails said there were no orders.

Every run was marked as successful, because nothing had crashed.

Now the program asks for the last day the store *closed*, so a late start still reports the right day. It also gets four chances a night, and stops once that day's email is sent. The rule is `latest_closed_store_date` in [`main.py`](src/ely_ops/main.py), with a test for the exact time that failed.

GitHub still doesn't promise a start time, so an email can arrive after 4 AM.

## Run it for a real store

Copy `.env.example` to `.env`, fill it in, then:

```bash
python -m ely_ops.main --dry-run    # build the report without sending it
python -m ely_ops.main              # build it and send the email
```

To run it every night, add these under **Settings → Secrets and variables → Actions**:

| Secret | What it is |
| --- | --- |
| `FIREBASE_SERVICE_ACCOUNT_B64` | Firebase service account file, encoded as base64 |
| `GEMINI_API_KEY` | Key from Google AI Studio |
| `SMTP_USER` | Gmail address that sends the email |
| `SMTP_APP_PASSWORD` | Google app password for that address |
| `REPORT_RECIPIENT_EMAIL` | Who gets the email |

## What's inside

| Path | What it does |
| --- | --- |
| `src/ely_ops/firestore_client.py` | Reads orders and products |
| `src/ely_ops/analytics.py` | Adds up orders, compares sales and finds mistakes |
| `src/ely_ops/ai_briefing.py` | Writes the advice, with Gemini or with fixed rules |
| `src/ely_ops/emailer.py` | Builds and sends the email |
| `sample_data/` | The made-up store week behind the demo, tests and pictures |

Built with Python, Firestore, Gemini, Pydantic and GitHub Actions.
