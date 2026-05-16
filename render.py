"""HTML/Playwright renderer for the HELP command board."""

from __future__ import annotations

import html
import os
import threading
from pathlib import Path


FONT_DIR = Path(__file__).resolve().parent / "fonts"
FONT_REGULAR = FONT_DIR / "NotoSansCJK-Regular.ttc"
FONT_BOLD = FONT_DIR / "NotoSansCJK-Bold.ttc"

_SYS_FONTS = [
    Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"),
    Path("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"),
    Path("/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc"),
]


def _font_uri(bold: bool = False) -> str | None:
    keyword = "Bold" if bold else "Regular"
    for path in _SYS_FONTS:
        if keyword in str(path) and path.exists():
            return path.as_uri()
    local = FONT_BOLD if bold else FONT_REGULAR
    if local.exists():
        return local.as_uri()
    return None


def _e(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _split_aliases(value) -> list[str]:
    if not value:
        return []
    return [part for part in str(value).split() if part]


def _command_count(groups: list[dict]) -> tuple[int, int]:
    total = 0
    disabled = 0
    for group in groups:
        for command in group.get("commands", []):
            total += 1
            disabled += 1 if command.get("disabled") else 0
            for sub in command.get("subcommands", []) or []:
                total += 1
                disabled += 1 if sub.get("disabled") else 0
    return total, disabled


def _full_sub_usage(parent: dict, sub: dict) -> str:
    if sub.get("usage"):
        return str(sub["usage"])
    parent_cmd = str(parent.get("cmd", "")).strip()
    sub_cmd = str(sub.get("cmd", "")).strip()
    if parent_cmd and sub_cmd and not sub_cmd.startswith("/"):
        return f"{parent_cmd} {sub_cmd}"
    return sub_cmd


def _render_aliases(aliases: list[str]) -> str:
    if not aliases:
        return ""
    chips = "".join(f'<span class="alias">{_e(alias)}</span>' for alias in aliases)
    return f'<div class="aliases">{chips}</div>'


def _render_note(note: str | None) -> str:
    if not note:
        return ""
    return f'<div class="note">{_e(note)}</div>'


def _render_disabled(item: dict) -> str:
    if not item.get("disabled"):
        return ""
    reason = item.get("disabled_reason", "暂不可用")
    return f'<span class="disabled-badge">{_e(reason)}</span>'


def _render_command(item: dict) -> str:
    disabled = " is-disabled" if item.get("disabled") else ""
    aliases = _render_aliases(_split_aliases(item.get("alias")))
    note = _render_note(item.get("note"))
    disabled_badge = _render_disabled(item)
    return f"""
      <article class="command{disabled}">
        <div class="command-main">
          <div class="command-line">
            <span class="cmd">{_e(item.get("cmd", ""))}</span>
            {disabled_badge}
          </div>
          <div class="usage">{_e(item.get("usage", ""))}</div>
          {aliases}
          {note}
        </div>
        <p class="desc">{_e(item.get("desc", ""))}</p>
      </article>
    """


def _render_subcommand(parent: dict, sub: dict) -> str:
    disabled = " is-disabled" if sub.get("disabled") else ""
    aliases = _render_aliases(_split_aliases(sub.get("alias")))
    note = _render_note(sub.get("note"))
    disabled_badge = _render_disabled(sub)
    usage = _full_sub_usage(parent, sub)
    return f"""
      <article class="subcommand{disabled}">
        <div class="sub-spine"></div>
        <div class="command-main">
          <div class="command-line">
            <span class="cmd subcmd">{_e(sub.get("cmd", ""))}</span>
            {disabled_badge}
          </div>
          <div class="usage">{_e(usage)}</div>
          {aliases}
          {note}
        </div>
        <p class="desc">{_e(sub.get("desc", ""))}</p>
      </article>
    """


def _render_command_with_subs(item: dict) -> str:
    body = [_render_command(item)]
    subs = item.get("subcommands", []) or []
    if subs:
        body.append('<div class="subcommands">')
        body.extend(_render_subcommand(item, sub) for sub in subs)
        body.append("</div>")
    return "".join(body)


def _render_group(group: dict, index: int) -> str:
    commands = group.get("commands", []) or []
    cmd_total = len(commands) + sum(len(cmd.get("subcommands", []) or []) for cmd in commands)
    disabled = sum(1 for cmd in commands if cmd.get("disabled"))
    disabled += sum(1 for cmd in commands for sub in cmd.get("subcommands", []) or [] if sub.get("disabled"))
    tag = group.get("tag", "")
    rendered_commands = "".join(_render_command_with_subs(cmd) for cmd in commands)
    return f"""
      <section class="module theme-{index % 12}">
        <header class="module-head">
          <div>
            <h2>{_e(group.get("name", ""))}</h2>
            <p>{_e(tag)}</p>
          </div>
          <div class="module-count">
            <strong>{cmd_total}</strong>
            <span>commands</span>
          </div>
        </header>
        {'<div class="module-alert">' + str(disabled) + ' disabled</div>' if disabled else ''}
        <div class="command-list">
          {rendered_commands}
        </div>
      </section>
    """


def _column_count(groups: list[dict]) -> int:
    if len(groups) <= 1:
        return 1
    if len(groups) <= 4:
        return 2
    if len(groups) <= 10:
        return 3
    if len(groups) >= 28:
        return 5
    return 4


def _group_weight(group: dict) -> float:
    commands = group.get("commands", []) or []
    weight = 3.4
    for item in commands:
        weight += 1.0
        if item.get("alias"):
            weight += 0.18
        if item.get("note"):
            weight += 0.35
        desc_len = len(str(item.get("desc", "")))
        usage_len = len(str(item.get("usage", "")))
        weight += min(desc_len / 54, 0.55) + min(usage_len / 70, 0.35)
        for sub in item.get("subcommands", []) or []:
            weight += 0.86
            if sub.get("alias"):
                weight += 0.16
            if sub.get("note"):
                weight += 0.30
            weight += min(len(str(sub.get("desc", ""))) / 60, 0.45)
    return weight


def _arrange_groups(groups: list[dict], columns: int) -> list[list[tuple[int, dict]]]:
    arranged: list[list[tuple[int, dict]]] = [[] for _ in range(columns)]
    heights = [0.0 for _ in range(columns)]
    # Keep the first few cards in their natural order so the image starts predictably,
    # then pack the rest to avoid one very tall column.
    anchored = min(columns, len(groups))
    for index, group in enumerate(groups[:anchored]):
        arranged[index].append((index, group))
        heights[index] += _group_weight(group)
    rest = list(enumerate(groups[anchored:], start=anchored))
    rest.sort(key=lambda pair: _group_weight(pair[1]), reverse=True)
    for index, group in rest:
        target = min(range(columns), key=lambda col: heights[col])
        arranged[target].append((index, group))
        heights[target] += _group_weight(group)
    return arranged


def _build_html(groups: list[dict], title: str) -> str:
    total, disabled = _command_count(groups)
    columns = _column_count(groups)
    width = {1: 1120, 2: 1700, 3: 2580, 4: 7600, 5: 8600, 6: 7600}[columns]
    regular = _font_uri(False)
    bold = _font_uri(True) or regular
    regular_face = f"@font-face{{font-family:HelpCJK;src:url('{regular}');font-weight:400;}}" if regular else ""
    bold_face = f"@font-face{{font-family:HelpCJK;src:url('{bold}');font-weight:700;}}" if bold else ""
    columns_html = []
    for column in _arrange_groups(groups, columns):
        cards = "".join(_render_group(group, index) for index, group in column)
        columns_html.append(f'<div class="module-column">{cards}</div>')
    modules = "".join(columns_html)
    subtitle = f"{len(groups)} 个功能模块 · {total} 条命令"
    if disabled:
        subtitle += f" · {disabled} 条暂不可用"

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<style>
{regular_face}
{bold_face}
:root {{
  --ink: #1f2430;
  --muted: #667085;
  --paper: #f5f7fb;
  --card: #ffffff;
  --line: #dde3ee;
  --soft: #eef2f7;
  --accent: #2863d8;
  --danger: #d73b45;
  --danger-soft: #fff1f2;
  --shadow: 0 18px 48px rgba(25, 36, 64, .10);
}}
* {{ box-sizing: border-box; }}
html, body {{
  margin: 0;
  width: {width}px;
  min-height: {width}px;
  background:
    radial-gradient(circle at 10% 0%, rgba(64, 126, 255, .13), transparent 28%),
    radial-gradient(circle at 92% 6%, rgba(33, 172, 127, .12), transparent 30%),
    linear-gradient(135deg, #f8fafc 0%, #eef3f8 52%, #f8f4ee 100%);
  color: var(--ink);
  font-family: HelpCJK, "Noto Sans CJK JP", "Noto Sans CJK SC", "Microsoft YaHei", sans-serif;
  letter-spacing: 0;
}}
body {{
  padding: 42px;
  min-height: {width}px;
}}
.shell {{
  width: 100%;
  min-height: calc({width}px - 84px);
  border: 1px solid rgba(156, 170, 194, .35);
  border-radius: 30px;
  background: rgba(255, 255, 255, .58);
  box-shadow: var(--shadow);
  padding: 28px;
}}
.hero {{
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 36px;
  padding: 2px 6px 26px;
  border-bottom: 1px solid rgba(118, 132, 160, .22);
  margin-bottom: 24px;
}}
.eyebrow {{
  margin: 0 0 12px;
  color: #2863d8;
  font-size: 26px;
  font-weight: 700;
}}
h1 {{
  margin: 0;
  font-size: 66px;
  line-height: 1.04;
  font-weight: 800;
  letter-spacing: 0;
}}
.subtitle {{
  margin: 16px 0 0;
  color: var(--muted);
  font-size: 28px;
}}
.quick {{
  display: flex;
  gap: 12px;
  align-items: center;
  flex-wrap: wrap;
  justify-content: flex-end;
  max-width: 900px;
}}
.quick span {{
  display: inline-flex;
  align-items: center;
  min-height: 44px;
  padding: 8px 16px;
  border-radius: 999px;
  background: rgba(255,255,255,.72);
  border: 1px solid rgba(143, 157, 180, .34);
  color: #344054;
  font-size: 22px;
  font-weight: 650;
}}
.modules {{
  display: grid;
  grid-template-columns: repeat({columns}, minmax(0, 1fr));
  gap: 24px;
  align-items: start;
}}
.module-column {{
  display: flex;
  flex-direction: column;
  gap: 24px;
}}
.module {{
  width: 100%;
  overflow: hidden;
  border-radius: 22px;
  background: var(--card);
  border: 1px solid rgba(174, 184, 204, .56);
  box-shadow: 0 10px 24px rgba(25, 36, 64, .07);
}}
.module-head {{
  display: flex;
  justify-content: space-between;
  gap: 18px;
  min-height: 112px;
  padding: 20px 22px 18px;
  color: #fff;
  background: linear-gradient(135deg, var(--c1), var(--c2));
}}
.module-head h2 {{
  margin: 0;
  font-size: 34px;
  line-height: 1.18;
  font-weight: 800;
}}
.module-head p {{
  margin: 10px 0 0;
  color: rgba(255,255,255,.78);
  font-size: 18px;
  line-height: 1.25;
}}
.module-count {{
  flex: 0 0 auto;
  min-width: 80px;
  text-align: right;
}}
.module-count strong {{
  display: block;
  font-size: 38px;
  line-height: 1;
}}
.module-count span {{
  color: rgba(255,255,255,.76);
  font-size: 15px;
  text-transform: uppercase;
}}
.module-alert {{
  margin: 18px 22px 0;
  padding: 10px 14px;
  border-radius: 14px;
  background: var(--danger-soft);
  border: 1px solid #ffd3d6;
  color: #b4232d;
  font-size: 18px;
  font-weight: 700;
}}
.command-list {{ padding: 12px 14px 16px; }}
.command, .subcommand {{
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, .92fr) minmax(0, 1.08fr);
  gap: 16px;
  padding: 14px 12px;
  border-radius: 16px;
}}
.command:nth-child(odd), .subcommand:nth-child(odd) {{ background: #f8fafd; }}
.command + .command, .subcommands + .command {{ margin-top: 3px; }}
.command-line {{
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}}
.cmd {{
  display: inline-flex;
  max-width: 100%;
  min-height: 36px;
  align-items: center;
  border-radius: 11px;
  padding: 4px 11px 5px;
  background: #eaf1ff;
  color: #174ea6;
  font-size: 22px;
  line-height: 1.14;
  font-weight: 800;
  overflow-wrap: anywhere;
}}
.subcmd {{
  background: #edf7f4;
  color: #116149;
  font-size: 20px;
}}
.usage {{
  margin-top: 6px;
  color: #475467;
  font-size: 18px;
  line-height: 1.28;
  overflow-wrap: anywhere;
}}
.aliases {{
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 6px;
}}
.alias {{
  display: inline-flex;
  min-height: 24px;
  align-items: center;
  border-radius: 8px;
  padding: 2px 8px;
  background: #f1f3f8;
  color: #667085;
  font-size: 16px;
  overflow-wrap: anywhere;
}}
.desc {{
  margin: 2px 0 0;
  color: #2f3848;
  font-size: 19px;
  line-height: 1.46;
  overflow-wrap: anywhere;
}}
.note {{
  margin-top: 6px;
  border-left: 3px solid #9aa8c7;
  padding-left: 9px;
  color: #667085;
  font-size: 16px;
  line-height: 1.38;
}}
.subcommands {{
  margin: 1px 0 5px 12px;
  border-left: 2px solid #d7deea;
  padding-left: 9px;
}}
.subcommand {{
  grid-template-columns: minmax(0, .92fr) minmax(0, 1.08fr);
  padding-top: 12px;
  padding-bottom: 12px;
  border-radius: 14px;
}}
.sub-spine {{
  position: absolute;
  left: -11px;
  top: 28px;
  width: 14px;
  border-top: 2px solid #d7deea;
}}
.disabled-badge {{
  display: inline-flex;
  min-height: 30px;
  align-items: center;
  border-radius: 999px;
  padding: 3px 10px;
  background: #d92d3a;
  color: #fff;
  font-size: 16px;
  font-weight: 800;
}}
.is-disabled {{
  background: #fbf5f5 !important;
}}
.is-disabled .cmd {{
  color: #9f8c8c;
  background: #eee5e5;
  text-decoration: line-through;
}}
.is-disabled .usage, .is-disabled .desc, .is-disabled .alias, .is-disabled .note {{
  color: #9b8f8f;
}}
.theme-0 {{ --c1:#2563eb; --c2:#15a37f; }}
.theme-1 {{ --c1:#d9486e; --c2:#f59f3a; }}
.theme-2 {{ --c1:#0f8fb3; --c2:#5b8def; }}
.theme-3 {{ --c1:#6f52d9; --c2:#d34f99; }}
.theme-4 {{ --c1:#138a62; --c2:#8ab83e; }}
.theme-5 {{ --c1:#d86a3a; --c2:#c43e6a; }}
.theme-6 {{ --c1:#2d6cdf; --c2:#6f8bd6; }}
.theme-7 {{ --c1:#9b6a21; --c2:#d59633; }}
.theme-8 {{ --c1:#2b7a78; --c2:#3aa6b9; }}
.theme-9 {{ --c1:#7a5cc9; --c2:#4687d8; }}
.theme-10 {{ --c1:#af3f3f; --c2:#df7040; }}
.theme-11 {{ --c1:#26705c; --c2:#4f9d69; }}
</style>
</head>
<body>
  <main class="shell">
    <section class="hero">
      <div>
        <p class="eyebrow">ATRI Command Board</p>
        <h1>{_e(title)}</h1>
        <p class="subtitle">{_e(subtitle)}</p>
      </div>
      <div class="quick">
        <span>/帮助 [关键词]</span>
        <span>/帮助预渲染</span>
        <span>/帮助标记 #模块</span>
      </div>
    </section>
    <section class="modules">
      {modules}
    </section>
  </main>
</body>
</html>"""


def _render_html_to_png(html_text: str, width: int) -> bytes:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = browser.new_page(device_scale_factor=1, viewport={"width": width, "height": 1400})
        page.set_content(html_text, wait_until="load")
        page.locator(".shell").wait_for(state="visible", timeout=30000)
        png = page.screenshot(type="png", full_page=True)
        browser.close()
        return png


def _render_in_thread(html_text: str, width: int) -> bytes:
    result: dict[str, bytes | BaseException] = {}

    def target():
        try:
            result["value"] = _render_html_to_png(html_text, width)
        except BaseException as exc:
            result["error"] = exc

    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    thread.join(timeout=90)
    if thread.is_alive():
        raise TimeoutError("Playwright 渲染超时")
    if "error" in result:
        raise result["error"]  # type: ignore[misc]
    return result["value"]  # type: ignore[return-value]


def render_groups(groups, title="亚托莉 · 命令速查"):
    html_text = _build_html(groups, title)
    width = {1: 1120, 2: 1700, 3: 2580, 4: 7600, 5: 8600, 6: 7600}[_column_count(groups)]
    return _render_in_thread(html_text, width)


def render_to_bytes(groups, title="亚托莉 · 命令速查"):
    return render_groups(groups, title)
