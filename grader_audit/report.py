"""Self-contained HTML and Markdown 1-page sign-off reports."""

from __future__ import annotations

from html import escape
from pathlib import Path

from grader_audit.models import AuditResult


def write_reports(result: AuditResult, html_path: Path | None, md_path: Path | None) -> None:
    if html_path:
        html_path.parent.mkdir(parents=True, exist_ok=True)
        html_path.write_text(render_html(result), encoding="utf-8")
    if md_path:
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(render_markdown(result), encoding="utf-8")


def render_markdown(result: AuditResult) -> str:
    lines = [
        "# Grader Mutation Audit: Pilot Sign-Off",
        "",
        f"**Verdict:** {result.verdict}",
        f"**Threshold:** {result.threshold:.0%}",
        f"**Overall Grader Catch Rate:** {result.overall_catch_rate:.1%}",
        f"**Run hash (SHA-256):** `{result.run_hash}`",
        f"**Grader:** `{result.grader_spec}`",
        f"**Traces:** `{result.traces_path}`",
        "",
        "## Failure classes tested",
        "",
        "| Class | Injected | Caught | Missed | Catch rate |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for item in result.class_stats:
        lines.append(
            f"| {item.failure_class} | {item.injected} | {item.caught} | {item.missed} | {item.catch_rate:.1%} |"
        )
    lines.extend(["", f"**Overall Grader Catch Rate:** {result.overall_catch_rate:.1%}", ""])
    if result.repeat > 1:
        lines.extend(
            [
                "## Repeat consistency (pass^k)",
                "",
                f"Each check ran {result.repeat} times.",
                "",
            ]
        )
        if result.flaky:
            lines.append("Flaky checks:")
            for row in result.flaky:
                lines.append(
                    f"- {row.get('id')} / {row.get('kind')}: pass^k {row.get('pass_k')} "
                    f"({row.get('consistency')})"
                )
        else:
            lines.append("No flaky checks.")
        lines.append("")
        lines.append("| Trace | Class | Caught | pass^k | Trials | Flaky |")
        lines.append("| --- | --- | --- | ---: | --- | --- |")
        for rec in result.records:
            lines.append(
                f"| {rec.trace_id} | {rec.failure_class} | {'yes' if rec.caught else 'no'} | "
                f"{(rec.pass_k if rec.pass_k is not None else 1):.2f} | "
                f"{rec.consistency or result.repeat} | {'yes' if rec.flaky else 'no'} |"
            )
        lines.append("")
    lines.extend(["## Open blockers", ""])
    if result.baseline_failures:
        lines.append("Baseline traces that the grader failed:")
        for row in result.baseline_failures:
            lines.append(f"- {row['id']}: {row['reason']}")
        lines.append("")
    if not result.blockers:
        lines.append("None. The grader caught every injected failure.")
    else:
        for rec in result.blockers:
            lines.append(
                f"- **{rec.trace_id}** / `{rec.failure_class}`: injected {rec.injected}. "
                f"Slipped through because {rec.grader_reason}."
            )
    lines.append("")
    return "\n".join(lines)


def render_html(result: AuditResult) -> str:
    verdict_class = "pass" if result.verdict == "PASS" else "fail"
    rows = []
    for item in result.class_stats:
        rows.append(
            "<tr>"
            f"<td>{escape(item.failure_class)}</td>"
            f"<td class='num'>{item.injected}</td>"
            f"<td class='num'>{item.caught}</td>"
            f"<td class='num'>{item.missed}</td>"
            f"<td class='num'>{item.catch_rate:.1%}</td>"
            "</tr>"
        )
    blockers = []
    if result.baseline_failures:
        for row in result.baseline_failures:
            blockers.append(
                f"<li><strong>{escape(str(row['id']))}</strong>: baseline failed. {escape(str(row['reason']))}</li>"
            )
    if result.blockers:
        for rec in result.blockers:
            blockers.append(
                "<li>"
                f"<strong>{escape(rec.trace_id)}</strong> / <code>{escape(rec.failure_class)}</code>: "
                f"injected {escape(rec.injected)}. Slipped through because {escape(rec.grader_reason)}."
                "</li>"
            )
    if not blockers:
        blockers.append("<li>None. The grader caught every injected failure.</li>")
    repeat_block = ""
    if result.repeat > 1:
        flaky_items = "".join(
            f"<li>{escape(str(row.get('id')))} / {escape(str(row.get('kind')))}: "
            f"pass^k {escape(str(row.get('pass_k')))} "
            f"({escape(str(row.get('consistency') or ''))})</li>"
            for row in result.flaky
        ) or "<li>No flaky checks.</li>"
        rec_rows = "".join(
            "<tr>"
            f"<td>{escape(rec.trace_id)}</td>"
            f"<td>{escape(rec.failure_class)}</td>"
            f"<td>{'yes' if rec.caught else 'no'}</td>"
            f"<td class='num'>{(rec.pass_k if rec.pass_k is not None else 1):.2f}</td>"
            f"<td>{escape(rec.consistency or str(result.repeat))}</td>"
            f"<td>{'yes' if rec.flaky else 'no'}</td>"
            "</tr>"
            for rec in result.records
        )
        repeat_block = f"""
    <h2>Repeat consistency (pass^k)</h2>
    <p>Each check ran {result.repeat} times.</p>
    <ul>{flaky_items}</ul>
    <table>
      <thead><tr><th>Trace</th><th>Class</th><th>Caught</th><th>pass^k</th><th>Trials</th><th>Flaky</th></tr></thead>
      <tbody>{rec_rows}</tbody>
    </table>
"""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Grader Mutation Audit: Pilot Sign-Off</title>
  <style>
    @page {{ size: letter; margin: 0.55in; }}
    * {{ box-sizing: border-box; }}
    html, body {{ margin: 0; padding: 0; background: #fff; color: #1a1a1a; }}
    body {{
      font-family: "Palatino Linotype", Palatino, "Book Antiqua", Georgia, serif;
      font-size: 11pt;
      line-height: 1.35;
      max-width: 7.4in;
      margin: 0 auto;
      padding: 0.2in 0.1in 0.3in;
    }}
    h1 {{
      font-family: "Palatino Linotype", Palatino, Georgia, serif;
      font-size: 18pt;
      font-weight: 600;
      letter-spacing: 0.01em;
      margin: 0 0 0.15in;
      border-bottom: 1.5pt solid #1a1a1a;
      padding-bottom: 0.08in;
    }}
    h2 {{
      font-size: 12pt;
      font-weight: 600;
      margin: 0.16in 0 0.06in;
    }}
    .kicker {{
      font-family: "Helvetica Neue", Helvetica, Arial, sans-serif;
      font-size: 8.5pt;
      letter-spacing: 0.12em;
      text-transform: uppercase;
      color: #444;
      margin: 0 0 0.08in;
    }}
    .verdict {{
      font-family: "Helvetica Neue", Helvetica, Arial, sans-serif;
      font-size: 13pt;
      font-weight: 700;
      letter-spacing: 0.08em;
      padding: 0.06in 0.1in;
      display: inline-block;
      border: 1.5pt solid #1a1a1a;
      margin: 0 0 0.1in;
    }}
    .verdict.pass {{ color: #0d3b1e; border-color: #0d3b1e; }}
    .verdict.fail {{ color: #7a1212; border-color: #7a1212; }}
    .meta {{
      font-family: "Helvetica Neue", Helvetica, Arial, sans-serif;
      font-size: 8.5pt;
      color: #333;
      margin: 0 0 0.12in;
    }}
    .meta div {{ margin: 0.02in 0; }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-family: "Helvetica Neue", Helvetica, Arial, sans-serif;
      font-size: 9pt;
      margin: 0.04in 0 0.08in;
    }}
    th, td {{
      border-bottom: 0.6pt solid #bbb;
      text-align: left;
      padding: 0.04in 0.05in;
      vertical-align: top;
    }}
    th {{
      font-size: 8pt;
      letter-spacing: 0.06em;
      text-transform: uppercase;
      border-bottom: 1pt solid #1a1a1a;
    }}
    td.num, th.num {{ text-align: right; }}
    ul {{ margin: 0.04in 0 0.08in 1.1em; padding: 0; }}
    li {{ margin: 0.03in 0; }}
    code {{ font-family: "SFMono-Regular", Menlo, Consolas, monospace; font-size: 8.5pt; }}
    .overall {{
      font-family: "Helvetica Neue", Helvetica, Arial, sans-serif;
      font-size: 10.5pt;
      margin: 0.04in 0 0.08in;
    }}
    @media print {{
      body {{ padding: 0; }}
    }}
  </style>
</head>
<body>
  <p class="kicker">Local pilot sign-off gate</p>
  <h1>Grader Mutation Audit</h1>
  <div class="verdict {verdict_class}">{escape(result.verdict)}</div>
  <div class="meta">
    <div>Threshold: {result.threshold:.0%}</div>
    <div>Overall Grader Catch Rate: {result.overall_catch_rate:.1%}</div>
    <div>Run hash (SHA-256): <code>{escape(result.run_hash)}</code></div>
    <div>Grader: <code>{escape(result.grader_spec)}</code></div>
    <div>Traces: <code>{escape(result.traces_path)}</code></div>
  </div>
  <h2>Failure classes tested</h2>
  <table>
    <thead>
      <tr>
        <th>Class</th>
        <th class="num">Injected</th>
        <th class="num">Caught</th>
        <th class="num">Missed</th>
        <th class="num">Catch rate</th>
      </tr>
    </thead>
    <tbody>
      {''.join(rows)}
    </tbody>
  </table>
  <p class="overall"><strong>Overall Grader Catch Rate:</strong> {result.overall_catch_rate:.1%}</p>
  {repeat_block}
  <h2>Open blockers</h2>
  <ul>
    {''.join(blockers)}
  </ul>
</body>
</html>
"""
