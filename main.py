# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "requests",
# ]
# ///

import argparse
import os
import sys
import threading
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

import requests

# 加载 .env 文件（exe 模式取 exe 所在目录，python 模式取脚本所在目录）
if getattr(sys, 'frozen', False):
    _env_path = Path(sys.executable).parent / ".env"
else:
    _env_path = Path(__file__).parent / ".env"
if _env_path.exists():
    for _line in _env_path.read_text(encoding="utf-8").splitlines():
        _line = _line.strip()
        if not _line or _line.startswith("#") or "=" not in _line:
            continue
        _key, _val = _line.split("=", 1)
        _val = _val.strip().strip('"').strip("'")
        os.environ.setdefault(_key.strip(), _val)

API_GUARD_ACTIVE = "https://api.live.bilibili.com/xlive/general-interface/v1/guard/GuardActive"
API_MY_MEDALS = "https://api.live.bilibili.com/xlive/app-ucenter/v1/user/GetMyMedals"
API_HISTORY_CURSOR = "https://api.bilibili.com/x/web-interface/history/cursor"

SESSDATA = os.environ.get("BILI_SESSDATA", "")
BILI_JCT = os.environ.get("BILI_JCT", "")
if not SESSDATA or not BILI_JCT:
    if not _env_path.exists():
        _env_path.write_text(
            'BILI_SESSDATA=\n'
            'BILI_JCT=\n'
            'EXCLUDE_NAMES=\n',
            encoding="utf-8",
        )
        print(f"[提示] 已生成 .env 模板: {_env_path}", file=sys.stderr)
        print("  请填入 BILI_SESSDATA 和 BILI_JCT 后重新运行", file=sys.stderr)
    else:
        print("[错误] .env 中未设置 BILI_SESSDATA 或 BILI_JCT", file=sys.stderr)
    input("按任意键退出...")
    sys.exit(1)
COOKIE = f"SESSDATA={SESSDATA}; bili_jct={BILI_JCT}"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Referer": "https://live.bilibili.com/",
    "Cookie": COOKIE,
}

GUARD_LEVEL_MAP = {0: "无", 1: "总督", 2: "提督", 3: "舰长"}

_exclude_raw = os.environ.get("EXCLUDE_NAMES", "")
EXCLUDE_NAMES = [n.strip() for n in _exclude_raw.split(",") if n.strip()]

_print_lock = threading.Lock()


def _display_width(text: str) -> int:
    w = 0
    for ch in text:
        ea = unicodedata.east_asian_width(ch)
        if ea in ("W", "F"):
            w += 2
        elif unicodedata.category(ch) == "Mn":
            w += 0
        else:
            w += 1
    return w


def cjk_ljust(text: str, width: int) -> str:
    dw = _display_width(text)
    return text + " " * max(0, width - dw)


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except UnicodeEncodeError:
        encoded = []
        for arg in args:
            if isinstance(arg, str):
                arg = arg.encode(sys.stdout.encoding or "utf-8", errors="replace").decode(
                    sys.stdout.encoding or "utf-8", errors="replace"
                )
            encoded.append(arg)
        print(*encoded, **kwargs)


def get_guard_active(ruid: str) -> dict | None:
    params = {"ruid": ruid, "platform": "pc"}
    try:
        resp = requests.get(API_GUARD_ACTIVE, params=params, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        data = resp.json()
    except requests.RequestException as e:
        print(f"[错误] 请求失败 ({ruid}): {e}", file=sys.stderr)
        return None
    except ValueError:
        print(f"[错误] 响应 JSON 解析失败 ({ruid})", file=sys.stderr)
        return None
    if data.get("code") != 0:
        return None
    return data.get("data")


def get_my_medals() -> list[dict]:
    all_items = []
    page = 1
    while True:
        params = {"page": page, "page_size": 10}
        try:
            resp = requests.get(API_MY_MEDALS, params=params, headers=HEADERS, timeout=15)
            resp.raise_for_status()
            data = resp.json()
        except requests.RequestException as e:
            print(f"[错误] 获取勋章列表失败: {e}", file=sys.stderr)
            break
        except ValueError:
            print("[错误] 勋章列表 JSON 解析失败", file=sys.stderr)
            break
        if data.get("code") != 0:
            print(f"[错误] 勋章列表 API 异常: {data.get('message')}", file=sys.stderr)
            break
        d = data.get("data", {})
        items = d.get("items", [])
        all_items.extend(items)
        page_info = d.get("page_info", {})
        if page >= page_info.get("total_page", 1):
            break
        page += 1
    return all_items


def format_seconds(seconds: int) -> str:
    decimal_hours = seconds / 3600

    remaining = seconds
    years = remaining // (365 * 86400)
    remaining %= (365 * 86400)
    months = remaining // (30 * 86400)
    remaining %= (30 * 86400)
    days = remaining // 86400
    remaining %= 86400
    hours = remaining // 3600
    remaining %= 3600
    minutes = remaining // 60

    detail_parts = []
    if years > 0:
        detail_parts.append(f"{years}年")
    if months > 0:
        detail_parts.append(f"{months}个月")
    if days > 0:
        detail_parts.append(f"{days}天")
    if hours > 0:
        detail_parts.append(f"{hours}小时")
    if minutes > 0:
        detail_parts.append(f"{minutes}分钟")

    result = f"{decimal_hours:.1f}小时"
    if detail_parts:
        result += f"（{''.join(detail_parts)}）"
    return result


def format_timestamp(ts: int) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d")


def cmd_query(args):
    print(f"正在查询主播 UID={args.ruid} 的舰长数据...")
    data = get_guard_active(args.ruid)
    if data is None:
        sys.exit(1)

    guard_level = data.get("latest_guard", 0)
    guard_name = GUARD_LEVEL_MAP.get(guard_level, "未知")

    now = data.get("now", int(datetime.now().timestamp()))
    active_guard = ""
    for g in data.get("guards_info", []):
        if g.get("expired_time", 0) >= now:
            active_guard = GUARD_LEVEL_MAP.get(g.get("guard_type", 0), "")
            break
    username = data.get("username", "")
    anchor_name = data.get("rusername", "")
    medal = data.get("up_medal", {})

    print(f"\n{'=' * 50}")
    print(f"  用户: {username}")
    print(f"  主播: {anchor_name}")
    print(f"  直播间: {data.get('room_id', '')}")
    print(f"{'=' * 50}")
    print(f"  大航海等级: {guard_name}")
    if active_guard:
        guard_tag = f"[当前: {active_guard}]" if guard_name != active_guard else ""
        print(f"  陪伴天数: {data.get('accomany_day', 0)} 天  {guard_tag}")
    else:
        print(f"  陪伴天数: {data.get('accomany_day', 0)} 天  [已过期]")
    print(f"  总舰长数: {data.get('guard_total', 0)} 人")
    print(f"{'=' * 50}")

    watch_time = data.get("watch_time", 0)
    print(f"  累计观看时长: {format_seconds(watch_time)}")

    send_bar = data.get("send_bar", 0)
    print(f"  累计发送弹幕: {send_bar} 条")

    if medal:
        print(f"\n  --- 粉丝勋章 ---")
        print(f"  勋章名称: {medal.get('medal_name', '')}")
        print(f"  勋章等级: {medal.get('level', 0)} 级")
        print(f"  今日已得亲密度: {medal.get('exp_today', 0)}")
        print(f"  每日上限: {medal.get('exp_limit', 0)}")

    guards_info = data.get("guards_info", [])
    if guards_info:
        g = guards_info[0]
        gtype = GUARD_LEVEL_MAP.get(g.get("guard_type", 0), "未知")
        expired = g.get("expired_time", 0)
        print(f"\n  --- 当前大航海 ---")
        print(f"  类型: {gtype}")
        print(f"  到期时间: {format_timestamp(expired)}")


def cmd_rank(args):
    safe_print("正在获取粉丝勋章列表...")
    medals = get_my_medals()
    if not medals:
        safe_print("未获取到勋章数据", file=sys.stderr)
        sys.exit(1)

    tasks = []
    for m in medals:
        ruid = str(m.get("target_id", ""))
        anchor_name = m.get("target_name", "") or m.get("uname", "")
        medal_name = m.get("medal_name", "")
        medal_level = m.get("level", 0)
        if not ruid:
            continue
        tasks.append({
            "ruid": ruid,
            "anchor_name": anchor_name,
            "medal_name": medal_name,
            "medal_level": medal_level,
        })

    total = len(tasks)
    safe_print(f"共 {total} 个勋章，{args.workers} 线程并发查询...\n")
    results = []
    completed = 0

    def fetch(task: dict) -> dict | None:
        data = get_guard_active(task["ruid"])
        if data is None:
            return None
        watch_time = data.get("watch_time", 0)
        send_bar = data.get("send_bar", 0)

        guard_level_str = ""
        now = data.get("now", int(datetime.now().timestamp()))
        for g in data.get("guards_info", []):
            if g.get("expired_time", 0) >= now:
                guard_level_str = GUARD_LEVEL_MAP.get(g.get("guard_type", 0), "")
                break

        return {
            "anchor_name": task["anchor_name"],
            "medal_name": task["medal_name"],
            "medal_level": task["medal_level"],
            "watch_time": watch_time,
            "send_bar": send_bar,
            "guard_level": guard_level_str,
            "ruid": task["ruid"],
        }

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        future_map = {executor.submit(fetch, t): t for t in tasks}
        for future in as_completed(future_map):
            task = future_map[future]
            try:
                r = future.result()
            except Exception:
                r = None

            completed += 1
            with _print_lock:
                if r is not None:
                    safe_print(
                        f"  [{completed}/{total}] {task['anchor_name']} "
                        f"({task['medal_name']}) — {format_seconds(r['watch_time'])}"
                    )
                    results.append(r)
                else:
                    safe_print(
                        f"  [{completed}/{total}] {task['anchor_name']} "
                        f"({task['medal_name']}) — 失败"
                    )

    results.sort(key=lambda x: x["watch_time"], reverse=True)

    excludes = list(EXCLUDE_NAMES) + args.exclude
    if excludes:
        filtered = []
        for r in results:
            if not any(
                kw in r["anchor_name"] or kw in r["medal_name"]
                for kw in excludes
            ):
                filtered.append(r)
        safe_print(f"\n  已排除 {len(results) - len(filtered)} 个 (匹配: {', '.join(excludes)})")
        results = filtered

    safe_print(f"\n{'=' * 70}")
    safe_print(f"  粉丝勋章观看时长排行（共 {len(results)} 个）")
    safe_print(f"{'=' * 70}")

    max_name = max((_display_width(r['anchor_name']) for r in results), default=10)
    max_guard = max((_display_width(f"[{r['guard_level']}]") if r['guard_level'] and r['guard_level'] != '无' else 0 for r in results), default=0)
    max_medal = max((_display_width(r['medal_name']) for r in results), default=8)
    max_watch = max((_display_width(format_seconds(r['watch_time'])) for r in results), default=20)

    for rank, r in enumerate(results, 1):
        guard_tag = f"[{r['guard_level']}]" if r['guard_level'] and r['guard_level'] != '无' else ""
        line = (
            f"  {str(rank).rjust(3)}. "
            f"{cjk_ljust(r['anchor_name'], max_name + 2)}"
            f"{cjk_ljust(guard_tag, max_guard + 2)}"
            f"{cjk_ljust(r['medal_name'], max_medal + 2)}"
            f"Lv.{str(r['medal_level']).rjust(2)}  "
            f"{cjk_ljust(format_seconds(r['watch_time']), max_watch + 2)}"
            f"弹幕: {r['send_bar']}"
        )
        safe_print(line)


def get_watch_history(max_pages: int = 10) -> list[dict]:
    all_items = []
    max_val = 0
    view_at_val = 0
    business_val = None

    for page in range(1, max_pages + 1):
        params = {"ps": 30}
        if max_val > 0:
            params["max"] = max_val
            params["view_at"] = view_at_val
            if business_val:
                params["business"] = business_val
        try:
            resp = requests.get(API_HISTORY_CURSOR, params=params, headers=HEADERS, timeout=15)
            resp.raise_for_status()
            data = resp.json()
        except requests.RequestException as e:
            safe_print(f"[错误] 获取观看历史第 {page} 页失败: {e}", file=sys.stderr)
            break
        except ValueError:
            safe_print("[错误] 观看历史 JSON 解析失败", file=sys.stderr)
            break
        if data.get("code") != 0:
            safe_print(f"[错误] 观看历史 API 异常: {data.get('message')}", file=sys.stderr)
            break
        d = data.get("data", {})
        items = d.get("list", [])
        if not items:
            break
        cursor = d.get("cursor", {})
        max_val = cursor.get("max", 0)
        view_at_val = cursor.get("view_at", 0)
        business_val = cursor.get("business", None)

        for item in items:
            history = item.get("history", {})
            if history.get("business") != "live":
                continue
            live_info = item.get("live_info", {}) or {}
            oid = history.get("oid", 0)
            anchor_uid = live_info.get("uid", 0) or 0
            anchor_name = live_info.get("name", "") or item.get("author", "")
            all_items.append({
                "room_id": oid,
                "title": item.get("title", ""),
                "anchor_name": anchor_name,
                "anchor_uid": anchor_uid,
                "view_at": history.get("dt", 0),
                "cover": item.get("cover", ""),
            })

    return all_items


def lookup_room_owner(room_id: int) -> dict:
    try:
        resp = requests.get(
            "https://api.live.bilibili.com/room/v1/Room/get_info",
            params={"room_id": room_id},
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()
        if data.get("code") == 0 and data.get("data"):
            d = data["data"]
            return {"uid": d.get("uid", 0), "uname": d.get("uname", "")}
    except Exception:
        pass
    return {"uid": 0, "uname": ""}


def cmd_historyrank(args):
    safe_print("正在获取直播观看历史...")
    items = get_watch_history(max_pages=args.pages)
    if not items:
        safe_print("未获取到直播观看历史记录", file=sys.stderr)
        sys.exit(1)

    safe_print(f"共获取到 {len(items)} 条直播观看记录\n")

    safe_print("正在获取粉丝勋章列表（用于匹配主播 UID）...")
    medals = get_my_medals()
    medal_room_map: dict[int, dict] = {}
    for m in medals:
        rid = m.get("roomid", 0)
        uid = m.get("target_id", 0)
        name = m.get("target_name", "") or m.get("uname", "")
        if rid > 0 and uid > 0:
            medal_room_map[rid] = {"uid": uid, "name": name}

    if medal_room_map:
        safe_print(f"勋章共匹配 {len(medal_room_map)} 个直播间\n")

    room_stats: dict[int, dict] = {}
    for item in items:
        rid = item["room_id"]
        if rid not in room_stats:
            anchor_uid = item["anchor_uid"]
            anchor_name = item["anchor_name"]
            if anchor_uid == 0 and rid in medal_room_map:
                anchor_uid = medal_room_map[rid]["uid"]
                if not anchor_name:
                    anchor_name = medal_room_map[rid]["name"]
            room_stats[rid] = {
                "room_id": rid,
                "anchor_name": anchor_name,
                "anchor_uid": anchor_uid,
                "history_count": 0,
                "last_view_at": 0,
                "titles": set(),
            }
        room_stats[rid]["history_count"] += 1
        if item["view_at"] > room_stats[rid]["last_view_at"]:
            room_stats[rid]["last_view_at"] = item["view_at"]
        if item["title"]:
            room_stats[rid]["titles"].add(item["title"])

    tasks = []
    rooms_needing_lookup = []
    for rid, rs in room_stats.items():
        if rs["anchor_uid"] > 0:
            tasks.append({
                "ruid": str(rs["anchor_uid"]),
                "room_id": rid,
                "anchor_name": rs["anchor_name"],
            })
        else:
            rooms_needing_lookup.append(rid)

    if rooms_needing_lookup:
        safe_print(f"正在从房间号反查 {len(rooms_needing_lookup)} 个主播 UID...")
        for rid in rooms_needing_lookup:
            owner = lookup_room_owner(rid)
            if owner["uid"] > 0:
                rs = room_stats[rid]
                rs["anchor_uid"] = owner["uid"]
                if not rs["anchor_name"]:
                    rs["anchor_name"] = owner["uname"]
                tasks.append({
                    "ruid": str(owner["uid"]),
                    "room_id": rid,
                    "anchor_name": rs["anchor_name"],
                })

    if not tasks:
        safe_print("无法获取任何主播的 UID，无法查询观看时长", file=sys.stderr)
        sys.exit(1)

    safe_print(f"正在查询 {len(tasks)} 个主播的观看时长...")
    total = len(tasks)
    results = []
    completed = 0

    def fetch(task: dict) -> dict | None:
        data = get_guard_active(task["ruid"])
        if data is None:
            return None
        watch_time = data.get("watch_time", 0)
        send_bar = data.get("send_bar", 0)

        guard_level_str = ""
        now = data.get("now", int(datetime.now().timestamp()))
        for g in data.get("guards_info", []):
            if g.get("expired_time", 0) >= now:
                guard_level_str = GUARD_LEVEL_MAP.get(g.get("guard_type", 0), "")
                break

        return {
            "anchor_name": task["anchor_name"],
            "room_id": task["room_id"],
            "watch_time": watch_time,
            "send_bar": send_bar,
            "guard_level": guard_level_str,
            "ruid": task["ruid"],
        }

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        future_map = {executor.submit(fetch, t): t for t in tasks}
        for future in as_completed(future_map):
            task = future_map[future]
            try:
                r = future.result()
            except Exception:
                r = None

            completed += 1
            with _print_lock:
                if r is not None:
                    safe_print(
                        f"  [{completed}/{total}] {task['anchor_name']} "
                        f"— {format_seconds(r['watch_time'])}"
                    )
                    results.append(r)
                else:
                    safe_print(
                        f"  [{completed}/{total}] {task['anchor_name']} — 失败"
                    )

    results.sort(key=lambda x: x["watch_time"], reverse=True)

    excludes = list(EXCLUDE_NAMES) + args.exclude
    if excludes:
        before = len(results)
        filtered = []
        for r in results:
            if not any(kw in r["anchor_name"] for kw in excludes):
                filtered.append(r)
        safe_print(f"\n已排除 {before - len(filtered)} 个主播 (匹配: {', '.join(excludes)})")
        results = filtered

    safe_print(f"\n{'=' * 70}")
    safe_print(f"  直播观看历史时长排行（共 {len(results)} 个）")
    safe_print(f"{'=' * 70}")

    max_name = max((_display_width(r['anchor_name']) for r in results), default=10)
    max_guard = max((_display_width(f"[{r['guard_level']}]") if r['guard_level'] and r['guard_level'] != '无' else 0 for r in results), default=0)
    max_medal = max((_display_width(r.get('medal_name', '')) for r in results), default=8)
    max_watch = max((_display_width(format_seconds(r['watch_time'])) for r in results), default=20)

    for rank, r in enumerate(results, 1):
        guard_tag = f"[{r['guard_level']}]" if r['guard_level'] and r['guard_level'] != '无' else ""
        hist_count = room_stats.get(r["room_id"], {}).get("history_count", 0)
        line = (
            f"  {str(rank).rjust(3)}. "
            f"{cjk_ljust(r['anchor_name'], max_name + 2)}"
            f"{cjk_ljust(guard_tag, max_guard + 2)}"
            f"{cjk_ljust(format_seconds(r['watch_time']), max_watch + 2)}"
            f"弹幕: {str(r['send_bar']).rjust(5)}  "
            f"访问: {hist_count} 次"
        )
        safe_print(line)

    total_items = len(items)
    safe_print(f"\n(共获取 {total_items} 条历史记录)")
    if len(results) < total:
        safe_print(f"(有 {total - len(results)} 个主播查询失败，未计入排行)")


def main():
    parser = argparse.ArgumentParser(description="查询 B站直播间数据 (舰长/勋章排行/观看历史排行)")
    subparsers = parser.add_subparsers(dest="command", help="子命令")

    parser_query = subparsers.add_parser("query", help="查询单个主播的舰长数据")
    parser_query.add_argument("ruid", help="主播的 UID")
    parser_query.set_defaults(func=cmd_query)

    parser_rank = subparsers.add_parser("rank", help="按观看时长排行所有粉丝勋章")
    parser_rank.add_argument("-w", "--workers", type=int, default=10,
                             help="并发线程数 (默认: 10)")
    parser_rank.add_argument("-e", "--exclude", action="append", default=[],
                             help="排除匹配的主播名/勋章名 (可多次使用)")
    parser_rank.set_defaults(func=cmd_rank)

    parser_hist = subparsers.add_parser("historyrank", help="从观看历史统计直播观看排行榜")
    parser_hist.add_argument("-w", "--workers", type=int, default=10,
                             help="并发线程数 (默认: 10)")
    parser_hist.add_argument("-p", "--pages", type=int, default=10,
                             help="获取历史记录页数 (默认: 10, 每页30条)")
    parser_hist.add_argument("-e", "--exclude", action="append", default=[],
                             help="排除匹配的主播名 (可多次使用)")
    parser_hist.set_defaults(func=cmd_historyrank)

    args = parser.parse_args()
    if args.command is None:
        parser.print_help()
        sys.exit(1)

    args.func(args)


if __name__ == "__main__":
    main()