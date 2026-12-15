"""Service hours: totals per tutor, the certificate list, the CSV export and the chart.

Only COMPLETED sessions count. Scheduled sessions have not happened yet and
cancelled ones never will. Hours come from Session.duration_hours(), which is
exact (13:00-14:30 -> 1.5), so totals are summed unrounded and only rounded
when shown.
"""

import csv
import io

import matplotlib

matplotlib.use("Agg")  # No screen on a server: draw straight to an image. Must come before pyplot.
import matplotlib.pyplot as plt  # noqa: E402

from models.constants import REQUIRED_HOURS  # noqa: E402
from models.session import Session  # noqa: E402

CSV_COLUMNS = ("tutor_id", "username", "full_name", "completed_sessions", "hours", "certificate")

# Chart colors per theme: one series, so one hue (navy, or gold in dark mode); text in text colors;
# the surface matches the page's card color so the chart sits in its card.
CHART_THEMES = {
    "light": {"bar": "#0f2a52", "surface": "#ffffff", "text": "#0f1d36", "muted": "#64708a", "grid": "#e2e6ee"},
    "dark": {"bar": "#f2b624", "surface": "#0f1a2e", "text": "#eef2f8", "muted": "#8b98b0", "grid": "#1e2c45"},
}


def hours_by_tutor(tutors, sessions, required=REQUIRED_HOURS):
    """One row per tutor (tutors with no hours included), most hours first.

    tutors   - users-table rows of tutors
    sessions - sessions-table rows (any status: only completed ones are counted)
    """
    # Course topic: dictionaries ({tutor_id: [sessions, hours]})
    totals = {tutor["id"]: [0, 0.0] for tutor in tutors}
    for row in sessions:
        if row["status"] != "completed" or row["tutor_id"] not in totals:
            continue
        totals[row["tutor_id"]][0] += 1
        totals[row["tutor_id"]][1] += Session.from_row(row).duration_hours()

    report = []
    for tutor in tutors:
        count, hours = totals[tutor["id"]]
        report.append({"tutor_id": tutor["id"], "username": tutor["username"],
                       "full_name": tutor["full_name"], "completed_sessions": count,
                       "hours": hours, "certificate": hours >= required})
    # Course topic: sorting with a key (most hours first, then by name)
    report.sort(key=lambda row: (-row["hours"], row["full_name"]))
    return report


def certificate_list(report):
    """Tutors who reached REQUIRED_HOURS (exactly the threshold counts)."""
    return [row for row in report if row["certificate"]]


def report_csv(report):
    """The report as CSV text, written with the csv module."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(CSV_COLUMNS)
    for row in report:
        writer.writerow([row["tutor_id"], row["username"], row["full_name"],
                         row["completed_sessions"], f"{row['hours']:.2f}",
                         "yes" if row["certificate"] else "no"])
    return buffer.getvalue()


def chart_png(report, required=REQUIRED_HOURS, theme="light"):
    """Horizontal bar chart of hours per tutor, as PNG bytes. theme is "light" or "dark"."""
    colors = CHART_THEMES.get(theme, CHART_THEMES["light"])
    names = [row["full_name"] for row in report][::-1]  # Most hours at the top.
    hours = [row["hours"] for row in report][::-1]
    height = max(2.5, 0.42 * len(names) + 1.3)
    fig, ax = plt.subplots(figsize=(8, height), dpi=110)
    try:
        fig.patch.set_facecolor(colors["surface"])
        ax.set_facecolor(colors["surface"])
        bars = ax.barh(names, hours, height=0.55, color=colors["bar"])
        top = max(hours + [required]) or 1
        ax.set_xlim(0, top * 1.15)

        # Value at the end of each bar, in the text color (not the bar color).
        for bar, value in zip(bars, hours):
            ax.text(bar.get_width() + top * 0.015, bar.get_y() + bar.get_height() / 2,
                    f"{value:.2f}".rstrip("0").rstrip("."), va="center", fontsize=9, color=colors["text"])

        # Certificate threshold: a dashed reference line with its name and number.
        ax.axvline(required, color=colors["muted"], linewidth=1.5, linestyle=(0, (6, 4)))
        ax.text(required, len(names) - 0.4, f" Certificate: {required:g} h", color=colors["muted"],
                fontsize=9, va="bottom")

        ax.set_xlabel("Completed hours", color=colors["muted"])
        ax.tick_params(colors=colors["muted"], labelsize=9)
        ax.tick_params(axis="y", colors=colors["text"], length=0)
        ax.grid(axis="x", color=colors["grid"], linewidth=0.8)
        ax.set_axisbelow(True)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color(colors["grid"])
        buffer = io.BytesIO()
        fig.savefig(buffer, format="png", facecolor=colors["surface"], bbox_inches="tight", pad_inches=0.2)
        return buffer.getvalue()
    finally:
        plt.close(fig)  # Free the figure's memory every time, even after an error.
