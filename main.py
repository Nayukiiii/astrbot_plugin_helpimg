"""
astrbot_plugin_helpimg — 生成 Pillow 命令速查图

命令:
  /帮助                     全部命令长图（优先读缓存）
  /帮助 [关键词]             只显示匹配的模块
  /帮助标记 [命令] [原因]    标记命令不可用（级联子命令）
  /帮助标记 #[模块] [原因]   标记整个模块所有命令不可用
  /帮助恢复 [命令]           恢复命令（级联子命令）
  /帮助恢复 #[模块]          恢复整个模块
  /帮助标记列表              查看所有标记
  /帮助预渲染                强制重渲染并更新缓存
  /帮助重载                  重新加载 commands.yaml
"""
import os, json, copy, re
import yaml
from astrbot.api import logger
from astrbot.api.event import filter, AstrMessageEvent
from astrbot.api.star import Context, Star, register

COMMANDS_FILE = os.path.join(os.path.dirname(__file__), "commands.yaml")
DISABLED_FILE = os.path.join(os.path.dirname(__file__), "disabled.json")
CACHE_FILE    = os.path.join(os.path.dirname(__file__), "cache_full.png")

# 常见唤醒词前缀，用于从 message_str 里剥离
_WAKE_PREFIXES = ["atri ", "ATRI ", "亚托莉 ", "菲克斯 ", "ツミレ "]


def _load_disabled() -> dict:
    if not os.path.exists(DISABLED_FILE):
        return {}
    try:
        with open(DISABLED_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_disabled(data: dict):
    with open(DISABLED_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _normalize(s: str) -> str:
    return s.lstrip("/").strip().lower()


def _get_args(event: AstrMessageEvent, cmd_name: str) -> str:
    """
    从 event.message_str 中提取命令参数。
    兼容以下格式：
      - "帮助标记 /米 维护中"       (AstrBot 已剥离唤醒词)
      - "/帮助标记 /米 维护中"
      - "atri 帮助标记 /米 维护中"  (完整原文含唤醒词)
    """
    raw = event.message_str.strip()
    # 先剥唤醒词
    for wp in _WAKE_PREFIXES:
        if raw.lower().startswith(wp.lower()):
            raw = raw[len(wp):].strip()
            break
    # 再剥命令名
    for prefix in [f"/{cmd_name}", cmd_name]:
        if raw.startswith(prefix):
            raw = raw[len(prefix):].strip()
            return raw
    return raw


def _apply_disabled(groups: list, disabled: dict) -> list:
    if not disabled:
        return groups
    disabled_norm = {_normalize(k): v for k, v in disabled.items()}
    result = copy.deepcopy(groups)
    for group in result:
        for cmd in group.get("commands", []):
            if _normalize(cmd.get("cmd", "")) in disabled_norm:
                cmd["disabled"] = True
                cmd["disabled_reason"] = disabled_norm[_normalize(cmd["cmd"])]
            for sub in cmd.get("subcommands", []):
                if _normalize(sub.get("cmd", "")) in disabled_norm:
                    sub["disabled"] = True
                    sub["disabled_reason"] = disabled_norm[_normalize(sub["cmd"])]
    return result


@register(
    "astrbot_plugin_helpimg",
    "Nayuki",
    "1.1.0",
    "用 Pillow 生成插件命令速查图",
)
class HelpImgPlugin(Star):
    def __init__(self, context: Context):
        super().__init__(context)
        self._groups = None

    def _load_groups(self):
        if self._groups is None:
            with open(COMMANDS_FILE, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
            self._groups = data.get("groups", [])
        return self._groups

    def _get_groups_with_disabled(self):
        return _apply_disabled(self._load_groups(), _load_disabled())

    def _invalidate_cache(self):
        if os.path.exists(CACHE_FILE):
            try:
                os.unlink(CACHE_FILE)
            except Exception:
                pass

    async def _render_and_send(self, event, groups, title, save_cache=False):
        yield event.plain_result("生成中，请稍候…")
        try:
            from .render import render_to_bytes
            img_bytes = render_to_bytes(groups, title)
        except Exception as e:
            logger.error(f"[helpimg] 渲染失败: {e}")
            import traceback
            logger.error(traceback.format_exc())
            yield event.plain_result(f"图片渲染失败：{e}")
            return

        if save_cache:
            try:
                with open(CACHE_FILE, "wb") as f:
                    f.write(img_bytes)
            except Exception as e:
                logger.warning(f"[helpimg] 写缓存失败: {e}")

        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            tmp.write(img_bytes)
            tmp_path = tmp.name
        try:
            yield event.image_result(tmp_path)
        finally:
            try:
                os.unlink(tmp_path)
            except Exception:
                pass

    @filter.command("帮助", alias={"help", "菜单", "功能列表"})
    async def help_cmd(self, event: AstrMessageEvent):
        keyword = _get_args(event, "帮助")

        if keyword:
            try:
                groups = self._get_groups_with_disabled()
            except Exception as e:
                yield event.plain_result(f"加载失败：{e}")
                return
            kw = keyword.lower()
            matched = [
                g for g in groups
                if kw in g.get("name", "").lower()
                or kw in g.get("tag", "").lower()
                or any(kw in c.get("cmd", "").lower() or kw in c.get("desc", "").lower()
                       for c in g.get("commands", []))
            ]
            if not matched:
                yield event.plain_result(f"没有找到与「{keyword}」相关的命令模块。")
                return
            async for r in self._render_and_send(event, matched, f"亚托莉 · 命令速查 — {keyword}"):
                yield r
            return

        if os.path.exists(CACHE_FILE):
            yield event.image_result(CACHE_FILE)
            return

        try:
            groups = self._get_groups_with_disabled()
        except Exception as e:
            yield event.plain_result(f"加载失败：{e}")
            return
        async for r in self._render_and_send(event, groups, "亚托莉 · 命令速查", save_cache=True):
            yield r

    @filter.command("帮助预渲染", alias={"help_prerender"})
    async def help_prerender(self, event: AstrMessageEvent):
        try:
            groups = self._get_groups_with_disabled()
        except Exception as e:
            yield event.plain_result(f"加载失败：{e}")
            return
        self._invalidate_cache()
        async for r in self._render_and_send(event, groups, "亚托莉 · 命令速查", save_cache=True):
            yield r

    @filter.command("帮助标记", alias={"help_disable"})
    async def help_mark(self, event: AstrMessageEvent):
        raw = _get_args(event, "帮助标记")

        parts = raw.split(None, 1)
        if not parts or not parts[0]:
            yield event.plain_result(
                "用法：\n"
                "  /帮助标记 /米 维护中       — 标记命令（含所有子命令）\n"
                "  /帮助标记 #海龟汤 维护中    — 标记整个模块所有命令\n"
                "原因可选，默认「暂不可用」"
            )
            return

        target = parts[0]
        reason = parts[1].strip() if len(parts) > 1 else "暂不可用"
        disabled = _load_disabled()
        groups = self._load_groups()

        if target.startswith("#"):
            # 模块级标记
            module_key = target[1:].strip().lower()
            matched_groups = [
                g for g in groups
                if module_key in g.get("name", "").lower()
                or module_key in g.get("tag", "").lower()
            ]
            if not matched_groups:
                yield event.plain_result(f"找不到模块「{target[1:]}」，请检查模块名或 tag。")
                return
            count = 0
            for g in matched_groups:
                for cmd in g.get("commands", []):
                    disabled[_normalize(cmd.get("cmd", ""))] = reason
                    count += 1
                    for sub in cmd.get("subcommands", []):
                        disabled[_normalize(sub.get("cmd", ""))] = reason
                        count += 1
            _save_disabled(disabled)
            self._invalidate_cache()
            yield event.plain_result(
                f"已将模块「{matched_groups[0]['name']}」的 {count} 条命令标记为不可用：{reason}\n"
                f"缓存已清除，/帮助预渲染 更新图片。"
            )
        else:
            # 命令级标记（含子命令级联）
            cmd_key = _normalize(target)
            disabled[cmd_key] = reason
            cascade = []
            for g in groups:
                for cmd in g.get("commands", []):
                    if _normalize(cmd.get("cmd", "")) == cmd_key:
                        for sub in cmd.get("subcommands", []):
                            sk = _normalize(sub.get("cmd", ""))
                            disabled[sk] = reason
                            cascade.append(sub.get("cmd", ""))
            _save_disabled(disabled)
            self._invalidate_cache()
            msg = f"已标记「{target}」为不可用：{reason}"
            if cascade:
                msg += f"\n同时级联标记子命令：{', '.join(cascade)}"
            msg += "\n缓存已清除，/帮助预渲染 更新图片。"
            yield event.plain_result(msg)

    @filter.command("帮助恢复", alias={"help_enable"})
    async def help_restore(self, event: AstrMessageEvent):
        raw = _get_args(event, "帮助恢复")

        if not raw:
            yield event.plain_result(
                "用法：\n"
                "  /帮助恢复 /米       — 恢复命令（含所有子命令）\n"
                "  /帮助恢复 #海龟汤   — 恢复整个模块"
            )
            return

        disabled = _load_disabled()
        groups   = self._load_groups()

        if raw.startswith("#"):
            module_key = raw[1:].strip().lower()
            matched_groups = [
                g for g in groups
                if module_key in g.get("name", "").lower()
                or module_key in g.get("tag", "").lower()
            ]
            if not matched_groups:
                yield event.plain_result(f"找不到模块「{raw[1:]}」。")
                return
            count = 0
            for g in matched_groups:
                for cmd in g.get("commands", []):
                    k = _normalize(cmd.get("cmd", ""))
                    if k in disabled:
                        del disabled[k]
                        count += 1
                    for sub in cmd.get("subcommands", []):
                        sk = _normalize(sub.get("cmd", ""))
                        if sk in disabled:
                            del disabled[sk]
                            count += 1
            _save_disabled(disabled)
            self._invalidate_cache()
            yield event.plain_result(
                f"已恢复模块「{matched_groups[0]['name']}」的 {count} 条命令。\n"
                f"缓存已清除，/帮助预渲染 更新图片。"
            )
        else:
            cmd_key = _normalize(raw)
            removed = False
            cascade = []
            if cmd_key in disabled:
                del disabled[cmd_key]
                removed = True
            for g in groups:
                for cmd in g.get("commands", []):
                    if _normalize(cmd.get("cmd", "")) == cmd_key:
                        for sub in cmd.get("subcommands", []):
                            sk = _normalize(sub.get("cmd", ""))
                            if sk in disabled:
                                del disabled[sk]
                                cascade.append(sub.get("cmd", ""))
            if removed or cascade:
                _save_disabled(disabled)
                self._invalidate_cache()
                msg = f"已恢复「{raw}」的可用状态。"
                if cascade:
                    msg += f"\n同时恢复子命令：{', '.join(cascade)}"
                msg += "\n缓存已清除，/帮助预渲染 更新图片。"
                yield event.plain_result(msg)
            else:
                yield event.plain_result(f"未找到「{raw}」的不可用标记。")

    @filter.command("帮助标记列表", alias={"help_disabled_list"})
    async def help_mark_list(self, event: AstrMessageEvent):
        disabled = _load_disabled()
        if not disabled:
            yield event.plain_result("当前没有被标记为不可用的命令。")
            return
        lines = ["当前不可用命令列表："]
        for cmd, reason in disabled.items():
            lines.append(f"  {cmd} — {reason}")
        yield event.plain_result("\n".join(lines))

    @filter.command("帮助重载", alias={"help_reload"})
    async def help_reload(self, event: AstrMessageEvent):
        self._groups = None
        self._invalidate_cache()
        try:
            self._load_groups()
            yield event.plain_result("commands.yaml 已重新加载，缓存已清除。\n/帮助预渲染 更新图片。")
        except Exception as e:
            yield event.plain_result(f"重载失败：{e}")
