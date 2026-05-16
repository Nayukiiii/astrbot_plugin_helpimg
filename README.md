# astrbot_plugin_helpimg

用 Pillow 生成插件命令速查图，支持全量长图和按关键词查询单模块。

## 依赖

```bash
pip install pillow pyyaml
```

首次运行会自动从 GitHub 下载 NotoSansCJK 字体到插件目录的 `fonts/` 下。如果网络不通，手动传入：

```bash
docker cp NotoSansCJK-Regular.ttc astrbot:/AstrBot/data/plugins/astrbot_plugin_helpimg/fonts/
docker cp NotoSansCJK-Bold.ttc    astrbot:/AstrBot/data/plugins/astrbot_plugin_helpimg/fonts/
```

---

## 命令一览

### 查看帮助

| 命令 | 说明 |
|------|------|
| `/帮助` | 发送全部插件命令长图（优先读缓存） |
| `/帮助 [关键词]` | 只显示匹配的模块，实时渲染不走缓存 |

关键词可以是模块名、tag 或命令名的一部分：

```
/帮助 老婆
/帮助 pjsk
/帮助 sky
/帮助 米游社
```

---

### 缓存管理

| 命令 | 说明 |
|------|------|
| `/帮助预渲染` | 强制重新渲染全量图并更新缓存 |
| `/帮助重载` | 重新加载 `commands.yaml`，同时清除缓存 |

推荐工作流：修改 `commands.yaml` 或标记命令后，`/帮助重载` → `/帮助预渲染`，之后 `/帮助` 秒发。

---

### 不可用标记

可以在 QQ 里动态标记命令为不可用，图里显示删除线 + 红色标签。支持三种粒度：

| 命令 | 说明 |
|------|------|
| `/帮助标记 /命令 [原因]` | 标记单个命令（父命令自动级联所有子命令） |
| `/帮助标记 #模块名 [原因]` | 标记整个模块的所有命令 |
| `/帮助恢复 /命令` | 恢复单个命令（父命令自动级联子命令） |
| `/帮助恢复 #模块名` | 恢复整个模块所有命令 |
| `/帮助标记列表` | 查看所有已标记的命令 |

示例：

```
/帮助标记 /米 维护中          → 标记 /米 及其所有子命令（登录/验证/解绑/账号）
/帮助标记 #海龟汤 维护中       → 标记海龟汤模块下所有命令
/帮助标记 角色 开发中          → 只标记「角色」这条子命令
/帮助恢复 /米                 → 恢复 /米 及所有子命令
/帮助恢复 #海龟汤             → 恢复整个海龟汤模块
/帮助标记列表                 → 查看所有标记
```

原因可选，不填默认「暂不可用」。标记/恢复后缓存自动清除，记得跑 `/帮助预渲染`。

---

## 文件结构

```
astrbot_plugin_helpimg/
├── main.py            # 插件入口，注册所有命令
├── render.py          # Pillow 渲染逻辑
├── commands.yaml      # 命令列表（手动维护）
├── disabled.json      # 不可用标记（运行时生成）
├── cache_full.png     # 全量缓存图（运行时生成）
├── fonts/             # 字体目录（首次运行自动下载）
├── README.md
└── metadata.yaml
```

---

## commands.yaml 格式

```yaml
groups:
  - name: 模块显示名
    tag: 搜索关键词
    commands:
      - cmd: /命令名
        alias: /别名1 /别名2
        usage: /命令名 [参数]
        desc: 一句话说明
        note: "补充说明"           # 可选，渲染为浅紫色小字行
        subcommands:               # 可选
          - cmd: 子命令
            usage: /命令名 子命令
            desc: 子命令说明
```

### 字段说明

| 字段 | 必填 | 说明 |
|------|------|------|
| `cmd` | ✓ | 命令名 |
| `usage` | ✓ | 完整用法 |
| `desc` | ✓ | 一句话说明 |
| `alias` | 可选 | 别名，多个用空格分隔 |
| `note` | 可选 | 补充说明，渲染在命令行下方 |
| `subcommands` | 可选 | 子命令列表，缩进显示 |
| `disabled` | 可选 | `true` 时标记不可用（建议用命令动态设置） |
| `disabled_reason` | 可选 | 不可用原因 |
