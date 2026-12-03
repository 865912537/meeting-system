"""按业务语义重排部门 sort_order。

用法：
    python migrations/reorder_departments.py --dry-run   # 只预览，不改库
    python migrations/reorder_departments.py --apply     # 写入数据库（自动备份）

规则：
    L2：支队机关/直属部门 -> 市区大队 -> 区县大队
    L3/L4：综合室/办公室 -> 数字中队 -> 职能中队/科室 -> 其他 -> 派出所/办事网点/窗口
只更新 sort_order，不改动部门名称、层级、id 及其他字段。
"""
from __future__ import annotations

import argparse
import re
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "meeting_system.db"

# L2 分组：按名称精确归类，未列出的默认归入“区县大队”（并在组内排在末尾）
BRIGADE_OFFICE = [
    "温州支队办公室", "温州支队纪委", "温州支队政治处", "温州支队科技科",
    "温州支队宣传科", "温州支队后勤科", "温州支队车管所", "市局其它部门",
]
CITY_SQUAD = [
    "温州支队一大队", "温州支队二大队", "温州支队三大队", "温州支队四大队",
    "温州支队五大队", "温州支队机动大队", "温州支队机场大队", "温州支队事故处理大队",
    "温州支队执法大队", "温州支队督察大队", "温州支队秩序大队", "温州支队高速公路",
]
COUNTY_SQUAD = [
    "乐清大队", "瑞安大队", "永嘉大队", "苍南大队", "平阳大队",
    "文成大队", "泰顺大队", "洞头大队", "龙港大队", "海经区交警大队",
]

CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6,
          "七": 7, "八": 8, "九": 9, "十": 10}

OUTER_KEYWORDS = ("派出所", "办事网点", "办事窗口", "政务", "行政审批", "综合行政执法", "公安分局")
FUNCTION_KEYWORDS = ("事故处理", "秩序", "机动", "信息", "卡点", "缉查", "网办", "考试",
                     "检测", "非机动车", "分所", "事故", "督察", "执法")


def l2_group(name: str) -> tuple[int, int]:
    if name in BRIGADE_OFFICE:
        return (0, BRIGADE_OFFICE.index(name))
    if name in CITY_SQUAD:
        return (1, CITY_SQUAD.index(name))
    if name in COUNTY_SQUAD:
        return (2, COUNTY_SQUAD.index(name))
    # 兜底：含“温州支队”前缀但没列出的当市区大队，其余当区县大队
    if name.startswith("温州支队"):
        return (1, 100)
    return (2, 100)


def child_sort_key(name: str) -> tuple:
    """综合室 -> 数字中队 -> 职能中队 -> 其他 -> 外设机构。"""
    if name.endswith("综合室") or name.endswith("办公室"):
        return (0, 0, name)
    m = re.search(r"([一二三四五六七八九十]+)中队$", name)
    if m:
        return (1, CN_NUM.get(m.group(1), 99), name)
    if any(k in name for k in OUTER_KEYWORDS):
        return (4, 0, name)
    if any(k in name for k in FUNCTION_KEYWORDS):
        return (2, 0, name)
    m = re.search(r"([一二三四五六七八九十]+)(科|中队|分所|中心)$", name)
    if m:
        return (2, CN_NUM.get(m.group(1), 99), name)
    return (3, 0, name)


def build_plan(con: sqlite3.Connection) -> dict[int, int]:
    """返回 {部门id: 新sort_order}。"""
    plan: dict[int, int] = {}
    roots = con.execute(
        "SELECT id FROM departments WHERE parent_id IS NULL ORDER BY sort_order, id"
    ).fetchall()
    for (root_id,) in roots:
        plan[root_id] = 0
        for l2_id, l2_name in con.execute(
            "SELECT id, name FROM departments WHERE parent_id=?", (root_id,)
        ).fetchall():
            plan[l2_id] = l2_group(l2_name)
        # L2 排序值需要连续整数，重新按分组顺序编号
        l2_rows = con.execute(
            "SELECT id, name FROM departments WHERE parent_id=?", (root_id,)
        ).fetchall()
        ordered_l2 = sorted(l2_rows, key=lambda r: l2_group(r[1]))
        for idx, (l2_id, _) in enumerate(ordered_l2, start=1):
            plan[l2_id] = (idx, 0)

        for l2_id, _ in ordered_l2:
            children = con.execute(
                "SELECT id, name FROM departments WHERE parent_id=?", (l2_id,)
            ).fetchall()
            ordered_children = sorted(children, key=lambda r: child_sort_key(r[1]))
            for idx, (child_id, _) in enumerate(ordered_children, start=1):
                plan[child_id] = (idx, 0)
                # L4：若存在，同样排序
                grandchildren = con.execute(
                    "SELECT id, name FROM departments WHERE parent_id=?", (child_id,)
                ).fetchall()
                for gidx, (gid, _) in enumerate(
                    sorted(grandchildren, key=lambda r: child_sort_key(r[1])), start=1
                ):
                    plan[gid] = (gidx, 0)

    # 元组 sort key 转成连续整数（保持父节点在前、同级连续）
    result: dict[int, int] = {}
    counter = 0
    for (root_id,) in roots:
        result[root_id] = counter
        counter += 1
        for l2_id, _ in sorted(
            con.execute("SELECT id, name FROM departments WHERE parent_id=?", (root_id,)).fetchall(),
            key=lambda r: l2_group(r[1]),
        ):
            result[l2_id] = counter
            counter += 1
            for child_id, _ in sorted(
                con.execute("SELECT id, name FROM departments WHERE parent_id=?", (l2_id,)).fetchall(),
                key=lambda r: child_sort_key(r[1]),
            ):
                result[child_id] = counter
                counter += 1
                for gid, _ in sorted(
                    con.execute("SELECT id, name FROM departments WHERE parent_id=?", (child_id,)).fetchall(),
                    key=lambda r: child_sort_key(r[1]),
                ):
                    result[gid] = counter
                    counter += 1
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if not (args.dry_run or args.apply):
        parser.error("请指定 --dry-run 或 --apply")

    con = sqlite3.connect(DB_PATH)
    plan = build_plan(con)
    total = con.execute("SELECT COUNT(*) FROM departments").fetchone()[0]
    print(f"部门总数: {total}，纳入排序: {len(plan)}")

    print("\n=== L2 分组预览 ===")
    for group_idx, group_name in enumerate(("支队机关/直属", "市区大队", "区县大队")):
        rows = con.execute("SELECT id, name, sort_order FROM departments WHERE level=2").fetchall()
        selected = [r for r in rows if l2_group(r[1])[0] == group_idx]
        selected.sort(key=lambda r: (l2_group(r[1])[1], r[1]))
        print(f"\n[{group_name}] {len(selected)} 个")
        for i, (did, name, old) in enumerate(selected, start=1):
            print(f"  {i:2d}. {name} (id={did}, 旧sort={old} -> 新sort={plan[did]})")

    print("\n=== 三级部门排序预览（温州支队三大队）===")
    pid = con.execute("SELECT id FROM departments WHERE name='温州支队三大队'").fetchone()
    if pid:
        for did, name in sorted(
            con.execute("SELECT id, name FROM departments WHERE parent_id=?", (pid[0],)).fetchall(),
            key=lambda r: child_sort_key(r[1]),
        ):
            print(f"  {name} -> {plan[did]}")

    if args.dry_run:
        print("\n预览模式，未修改数据库")
        con.close()
        return

    backup = DB_PATH.with_name(DB_PATH.name + ".bak_reorder_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
    shutil.copy2(DB_PATH, backup)
    print(f"\n已备份: {backup}")

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    con.executemany(
        "UPDATE departments SET sort_order=?, updated_at=? WHERE id=?",
        [(order, now, did) for did, order in plan.items()],
    )
    con.commit()
    print(f"已更新 {len(plan)} 个部门的 sort_order")
    con.close()


if __name__ == "__main__":
    main()
