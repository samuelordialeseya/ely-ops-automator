"""The owner's daily email: plain words, buying list first, orders attached as CSV."""

from __future__ import annotations

import html
import smtplib
from datetime import date
from decimal import Decimal
from email.message import EmailMessage
from pathlib import Path

from ely_ops.config import Settings
from ely_ops.models import DailyReport, OpsBriefing

SIGNAL_COLORS = {
    "BUY MORE": ("#166534", "#DCFCE7"),
    "NORMAL": ("#444444", "#F1F1F1"),
    "BUY LESS": ("#9A3412", "#FFEDD5"),
    "NEW ITEM": ("#1D4ED8", "#DBEAFE"),
}


def _friendly_date(iso_date: str) -> str:
    day = date.fromisoformat(iso_date)
    return f"{day:%A}, {day:%B} {day.day}"


def _written_by(briefing: OpsBriefing) -> str:
    if briefing.generated_by.startswith("gemini"):
        return "The advice was written by Gemini from totals this program had already checked."
    return "The advice follows fixed rules. No AI was used."


def render_plaintext_email(report: DailyReport, briefing: OpsBriefing) -> str:
    lines = [
        f"{report.store_name}: {_friendly_date(report.target_date)}",
        "",
        briefing.headline,
        "",
        f"Sales:         PHP {report.gross_revenue:,.2f}",
        f"Orders:        {report.order_count} ({report.delivery_orders} delivery, {report.walk_in_orders} walk-in)",
        f"Average order: PHP {report.average_order_value:,.2f}",
        f"Difference from the POS: PHP {report.reconciliation_variance:+,.2f}",
        "",
        "WHAT TO BUY TOMORROW",
    ]
    if briefing.restock_priorities:
        lines.extend(
            f"  - [{item.signal}] {item.item_name} ({item.unit}): {item.suggested_action}"
            for item in briefing.restock_priorities
        )
    else:
        lines.append("  - No buying advice for this day.")

    lines.extend(["", "PLEASE CHECK"])
    lines.extend(f"  - {note}" for note in briefing.anomalies_to_review)
    lines.extend(
        [
            "",
            "HOW THE DAY WENT",
            f"  {briefing.performance_summary}",
            f"  {briefing.delivery_ops_note}",
            "",
            "The full list of orders is attached.",
            _written_by(briefing),
        ]
    )
    return "\n".join(lines)


HEADING = (
    'style="margin:28px 0 10px 0;font-size:17px;line-height:1.3;font-weight:600;color:#222222;"'
)
CELL = "padding:12px 0;border-bottom:1px solid #EBEBEB;vertical-align:top;"


def _peso(amount: Decimal) -> str:
    return f"{'-' if amount < 0 else ''}₱{abs(amount):,.2f}"


def _stat(label: str, value: str, note: str) -> str:
    return (
        '<td width="33%" style="padding:16px 12px 16px 0;vertical-align:top;">'
        f'<div style="font-size:13px;color:#636363;">{label}</div>'
        f'<div style="font-size:23px;font-weight:600;color:#222222;margin-top:2px;">{value}</div>'
        f'<div style="font-size:13px;color:#636363;margin-top:2px;">{note}</div></td>'
    )


def render_html_email(report: DailyReport, briefing: OpsBriefing) -> str:
    esc = html.escape

    sales_note = f"{report.total_line_items} items sold"
    if report.revenue_delta_pct is not None:
        direction = "above" if report.revenue_delta_pct >= 0 else "below"
        sales_note = f"{abs(report.revenue_delta_pct)}% {direction} usual"

    rows = "".join(
        "<tr>"
        f'<td style="{CELL}font-size:15px;font-weight:600;color:#222222;padding-right:12px;">'
        f"{esc(item.item_name)}</td>"
        f'<td style="{CELL}white-space:nowrap;padding-right:14px;">'
        '<span style="display:inline-block;padding:3px 9px;border-radius:999px;font-size:12px;'
        "font-weight:600;color:{};background:{};\">".format(
            *SIGNAL_COLORS.get(item.signal, ("#444444", "#F1F1F1"))
        )
        + f"{esc(item.signal.capitalize())}</span></td>"
        f'<td style="{CELL}font-size:14px;line-height:1.5;color:#444444;">'
        f"{esc(item.suggested_action)}</td></tr>"
        for item in briefing.restock_priorities
    ) or (
        f'<tr><td style="{CELL}font-size:14px;color:#636363;">'
        "No buying advice for this day.</td></tr>"
    )

    checks = "".join(
        f'<li style="margin-bottom:8px;font-size:14px;line-height:1.5;color:#444444;">{esc(note)}</li>'
        for note in briefing.anomalies_to_review
    )
    areas = ", ".join(
        f"{esc(zone)} ({count})" for zone, count in list(report.zone_breakdown.items())[:8]
    )
    stats = (
        _stat("Sales", _peso(report.gross_revenue), esc(sales_note))
        + _stat(
            "Orders",
            str(report.order_count),
            f"{report.delivery_orders} delivery, {report.walk_in_orders} walk-in",
        )
        + _stat(
            "Difference from the POS",
            _peso(report.reconciliation_variance),
            "every order added up again",
        )
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{esc(report.store_name)}: {esc(report.target_date)}</title>
</head>
<body style="margin:0;padding:24px 12px;background:#F8F8F8;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:#222222;">
  <div style="max-width:640px;margin:0 auto;background:#FFFFFF;border:1px solid #E5E5E5;border-radius:14px;padding:28px;">
    <div style="font-size:14px;color:#636363;">{esc(report.store_name)}</div>
    <h1 style="margin:4px 0 0 0;font-size:25px;line-height:1.25;font-weight:600;color:#222222;">{_friendly_date(report.target_date)}</h1>
    <p style="margin:12px 0 8px 0;font-size:15px;line-height:1.55;color:#444444;">{esc(briefing.headline)}</p>

    <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;border-top:1px solid #EBEBEB;border-bottom:1px solid #EBEBEB;"><tr>{stats}</tr></table>

    <h2 {HEADING}>What to buy tomorrow</h2>
    <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;">{rows}</table>

    <h2 {HEADING}>Please check</h2>
    <ul style="margin:0;padding-left:18px;">{checks}</ul>

    <h2 {HEADING}>How the day went</h2>
    <p style="margin:0 0 8px 0;font-size:14px;line-height:1.6;color:#444444;">{esc(briefing.performance_summary)}</p>
    <p style="margin:0;font-size:14px;line-height:1.6;color:#444444;">{esc(briefing.delivery_ops_note)}</p>
    <p style="margin:8px 0 0 0;font-size:13px;line-height:1.6;color:#636363;">Orders by area: {areas or "none"}</p>

    <p style="margin:26px 0 0 0;padding-top:14px;border-top:1px solid #EBEBEB;font-size:12px;line-height:1.6;color:#636363;">
      The full list of orders is attached. {_written_by(briefing)}
    </p>
  </div>
</body>
</html>
"""


def write_email_preview(
    report: DailyReport, briefing: OpsBriefing, output_dir: Path
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    preview_path = output_dir / f"email_preview_{report.target_date}.html"
    preview_path.write_text(render_html_email(report, briefing), encoding="utf-8")
    return preview_path


def send_briefing_email(
    settings: Settings,
    report: DailyReport,
    briefing: OpsBriefing,
    attachments: list[Path],
) -> None:
    if not (
        settings.smtp_user
        and settings.smtp_app_password
        and settings.report_recipient_email
    ):
        raise ValueError(
            "Missing SMTP_USER, SMTP_APP_PASSWORD, or REPORT_RECIPIENT_EMAIL. "
            "Use --dry-run to preview outputs without sending email."
        )

    subject = (
        f"{_friendly_date(report.target_date)}: what to buy tomorrow "
        f"({report.order_count} orders, PHP {report.gross_revenue:,.2f})"
    )
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.smtp_user
    msg["To"] = settings.report_recipient_email
    msg.set_content(render_plaintext_email(report, briefing))
    msg.add_alternative(render_html_email(report, briefing), subtype="html")

    for file_path in attachments:
        data = file_path.read_bytes()
        msg.add_attachment(
            data,
            maintype="text",
            subtype="csv",
            filename=file_path.name,
        )

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as server:
        server.starttls()
        server.login(settings.smtp_user, settings.smtp_app_password)
        server.send_message(msg)
