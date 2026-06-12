# bili-live-stats

B站直播间数据查询工具。支持舰长信息查询、粉丝勋章观看时长排行、直播观看历史排行。

## 快速开始（exe版）

### 1. 下载

从 `dist/` 目录获取 `bili-live-stats.exe`，放到任意文件夹。

### 2. 配置 Cookie

双击运行 `bili-live-stats.exe`，首次会自动生成 `.env` 模板文件，提示：

```
[提示] 已生成 .env 模板: D:\tools\bili-live-stats\.env
  请填入 BILI_SESSDATA 和 BILI_JCT 后重新运行
按任意键退出...
```

用记事本打开同目录下的 `.env` 文件，填入 Cookie：

```env
BILI_SESSDATA=你的SESSDATA值
BILI_JCT=你的bili_jct值
EXCLUDE_NAMES=
```

#### Cookie 获取方式

1. 浏览器登录 [bilibili.com](https://www.bilibili.com)
2. 按 `F12` 打开开发者工具
3. 切到 `Application`（应用程序）标签 → 左侧 `Cookies` → 选择 `https://www.bilibili.com`
4. 找到并复制 `SESSDATA` 和 `bili_jct` 的值

![alt text](image.png)

### 3. 使用

在 `bili-live-stats.exe` 所在目录打开终端（或直接在资源管理器地址栏输入 `cmd`），运行：

```bash
# 查询单个主播舰长数据
bili-live-stats.exe query 12345678

# 粉丝勋章观看时长排行
bili-live-stats.exe rank

# 直播观看历史排行
bili-live-stats.exe historyrank
```

也可以直接双击 exe 查看帮助信息。

## 配置说明

`.env` 文件配置项：

| 变量 | 必填 | 说明 |
|------|------|------|
| `BILI_SESSDATA` | ✅ | Cookie 中的 SESSDATA |
| `BILI_JCT` | ✅ | Cookie 中的 bili_jct |
| `EXCLUDE_NAMES` | ❌ | 排除的主播名，逗号分隔，可留空 |

示例：

```env
BILI_SESSDATA=27bbefe4%2C1794776471%...
BILI_JCT=2f0933d47d03c72a136e23...
EXCLUDE_NAMES=某主播,另一个主播
```

## 子命令

### `query` — 查询单个主播

```bash
bili-live-stats.exe query <主播UID>
```

显示：大航海等级、陪伴天数、总舰长数、累计观看时长、弹幕数、粉丝勋章、当前大航海到期时间。

### `rank` — 粉丝勋章排行

```bash
bili-live-stats.exe rank                    # 默认10线程
bili-live-stats.exe rank -w 20              # 20线程并发
bili-live-stats.exe rank -e "某主播"         # 排除指定主播（可多次使用）
```

遍历所有粉丝勋章，查询各主播观看时长，按观看时长降序排列。

### `historyrank` — 观看历史排行

```bash
bili-live-stats.exe historyrank             # 默认10线程，10页历史
bili-live-stats.exe historyrank -p 20       # 获取20页历史记录
bili-live-stats.exe historyrank -w 20 -p 30 # 20线程，30页
```

从B站观看历史中提取直播记录，统计各直播间观看次数和时长。

## 通用参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `-w, --workers` | 并发线程数 | 10 |
| `-p, --pages` | 历史记录页数（仅 historyrank） | 10 |
| `-e, --exclude` | 排除的主播名，可多次使用 | 无 |

## 输出示例

```
======================================================================
  粉丝勋章观看时长排行（共 42 个）
======================================================================
    1. 某主播       [舰长]  某勋章  Lv.20  123.4小时（1天10小时）  弹幕: 567
    2. 另一个主播           勋章名  Lv.15  80.2小时（3天8小时）    弹幕: 234
```

## 常见问题

**Q: 双击 exe 闪退？**
A: 从终端运行可以看到错误信息。首次运行会自动生成 `.env` 模板。

**Q: 提示 Cookie 无效？**
A: Cookie 过期了，重新从浏览器获取 SESSDATA 和 bili_jct。

**Q: 查询很慢？**
A: 用 `-w` 参数增大线程数，但过大可能触发B站风控，建议不超过 20。

## 从源码运行（需要 Python）

```bash
# 安装 uv（如果没有）
pip install uv

# 安装依赖
uv sync

# 运行
uv run python main.py rank
uv run python main.py query 12345678
uv run python main.py historyrank

# 重新打包 exe
uv run pyinstaller --onefile --name bili-live-stats main.py
```
