"""CLI entrypoint for ely-ops-automator."""

from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from ely_ops.ai_briefing import generate_ops_briefing
from ely_ops.analytics import build_daily_report
from ely_ops.config import Settings
from ely_ops.emailer import send_briefing_email, write_email_preview
from ely_ops.exporter import (
    export_bookkeeper_ledger,
    export_briefing_json,
    export_sku_velocity,
)
from ely_ops.firestore_client import (
    ReadOnlyFirestoreClient,
    load_orders_from_csv,
    load_products_from_json,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("ely_ops")


SAMPLE_DIR = Path(__file__).resolve().parents[2] / "sample_data"
SAMPLE_DATE = "2026-11-14"


def latest_closed_store_date(now: datetime, closing_hour: int) -> str:
    """The last day the store finished selling.

    GitHub often starts scheduled jobs hours late, sometimes after midnight. Asking for
    "today" then reports on a new, empty day. Before closing time the last finished day
    is still yesterday, so a late run reports the right one.
    """
    return (now - timedelta(hours=closing_hour)).date().isoformat()


def _default_store_date(settings: Settings) -> str:
    now = datetime.now(ZoneInfo(settings.timezone))
    return latest_closed_store_date(now, settings.closing_hour)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="ely-ops",
        description="Turns a store's daily sales into one email: what to buy and what to check.",
    )
    parser.add_argument(
        "--date",
        dest="target_date",
        default=None,
        help="Target store date (YYYY-MM-DD). Defaults to the last day the store closed.",
    )
    parser.add_argument(
        "--source",
        choices=["firestore", "csv"],
        default="firestore",
        help="Data source: live read-only Firestore (default) or local CSV export.",
    )
    parser.add_argument(
        "--csv-orders",
        default=None,
        help="Path to orders CSV export (required when --source csv).",
    )
    parser.add_argument(
        "--products-json",
        default=None,
        help="Optional path to products JSON backup (used with --source csv).",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Directory for generated CSV/JSON/HTML artifacts (defaults to OUTPUT_DIR).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Generate CSVs, JSON, and HTML email preview without sending SMTP email.",
    )
    parser.add_argument(
        "--no-ai",
        action="store_true",
        help="Skip Gemini API and use the deterministic rule-based briefing fallback.",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Run on the made-up sample week: no accounts, no AI and no email needed.",
    )
    parser.add_argument(
        "--print-store-date",
        action="store_true",
        help="Print the store date a run would use now, then stop.",
    )
    args = parser.parse_args(argv)
    if args.demo:
        args.source = "csv"
        args.csv_orders = str(SAMPLE_DIR / "orders.csv")
        args.products_json = str(SAMPLE_DIR / "products.json")
        args.target_date = args.target_date or SAMPLE_DATE
        args.dry_run = True
        args.no_ai = True
    return args


def run_pipeline(args: argparse.Namespace) -> int:
    started = time.perf_counter()
    settings = Settings.from_env()
    target_date = args.target_date or _default_store_date(settings)
    target_dt = date.fromisoformat(target_date)
    window_start = (target_dt - timedelta(days=7)).isoformat()
    output_dir = Path(args.output_dir) if args.output_dir else settings.output_dir

    logger.info(
        "Starting ely-ops-automator | date=%s | window=%s..%s | source=%s | dry_run=%s",
        target_date,
        window_start,
        target_date,
        args.source,
        args.dry_run,
    )

    if args.source == "csv":
        if not args.csv_orders:
            raise ValueError("--csv-orders is required when --source csv is selected.")
        orders_window = load_orders_from_csv(
            args.csv_orders, start_date=window_start, end_date=target_date
        )
        products = (
            load_products_from_json(args.products_json) if args.products_json else []
        )
    else:
        client = ReadOnlyFirestoreClient(
            service_account_path=settings.firebase_service_account_path,
            service_account_b64=settings.firebase_service_account_b64,
        )
        orders_window = client.fetch_orders_for_range(
            window_start, target_date, max_docs=settings.max_firestore_reads
        )
        products = client.fetch_products(max_docs=settings.max_firestore_reads)

    # These logs are public when the job runs on GitHub, so they never hold sales figures.
    logger.info("Loaded the orders and products (read-only).")

    report = build_daily_report(
        target_date=target_date,
        orders_window=orders_window,
        products=products,
        store_name=settings.store_name,
    )

    briefing = generate_ops_briefing(
        report=report,
        api_key=settings.gemini_api_key,
        model_name=settings.gemini_model,
        use_ai=not args.no_ai,
        allow_non_free_model=settings.allow_non_free_model,
        max_output_tokens=settings.max_ai_output_tokens,
        max_calls_per_day=settings.max_ai_calls_per_day,
        rate_limit_file=output_dir / ".ai_rate_limit.json",
    )

    ledger_path = export_bookkeeper_ledger(report, output_dir)
    velocity_path = export_sku_velocity(report, output_dir)
    json_path = export_briefing_json(report, briefing, output_dir)
    preview_path = write_email_preview(report, briefing, output_dir)

    logger.info("Exported ledger:   %s", ledger_path)
    logger.info("Exported velocity: %s", velocity_path)
    logger.info("Exported JSON:     %s", json_path)
    logger.info("Exported preview:  %s", preview_path)

    if args.dry_run:
        logger.info("Dry-run enabled; skipping SMTP delivery.")
    else:
        send_briefing_email(
            settings=settings,
            report=report,
            briefing=briefing,
            attachments=[ledger_path, velocity_path],
        )
        logger.info("Sent the daily email.")

    elapsed = time.perf_counter() - started
    logger.info(
        "Completed in %.2fs | date=%s | had_orders=%s | written_by=%s",
        elapsed,
        report.target_date,
        "yes" if report.order_count else "no",
        briefing.generated_by,
    )
    return 0


def cli() -> None:
    args = parse_args()
    if args.print_store_date:
        print(_default_store_date(Settings.from_env()))
        return
    sys.exit(run_pipeline(args))


if __name__ == "__main__":
    cli()
