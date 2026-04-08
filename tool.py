import math
from statistics import fmean
from pathlib import Path
import sys

import tkinter as tk
from tkinter import filedialog, simpledialog, messagebox

try:
    import pandas as pd
except ImportError:
    root = tk.Tk()
    root.withdraw()
    messagebox.showerror(
        "缺少依赖",
        "未安装 pandas。\n\n请先运行：\npip install pandas openpyxl"
    )
    sys.exit(1)

REQUIRED_COLS = {"姓名", "是否爱讲话"}


def normalize_talkative(value):
    """把“是否爱讲话”统一转成 True / False"""
    if pd.isna(value):
        return False
    s = str(value).strip().lower()
    return s in {"是", "1", "true", "yes", "y", "爱讲话", "会"}


def build_group_sizes(total_students, target_group_size):
    """
    根据总人数和每组目标人数，自动计算每组人数
    组人数差不超过 1
    """
    group_count = math.ceil(total_students / target_group_size)
    base = total_students // group_count
    remainder = total_students % group_count
    sizes = [base + 1 if i < remainder else base for i in range(group_count)]
    return sizes


def build_competition_blocks(group_count):
    """
    相邻组互为竞争组：
    - 偶数组：[(1,2), (3,4), ...]
    - 奇数组：最后三组为竞争组
    """
    if group_count == 1:
        return [[0]]

    if group_count % 2 == 0:
        return [list(range(i, i + 2)) for i in range(0, group_count, 2)]

    blocks = [list(range(i, i + 2)) for i in range(0, group_count - 3, 2)]
    blocks.append(list(range(group_count - 3, group_count)))
    return blocks


def build_seat_sequence(group_sizes, competition_blocks):
    """
    为每个竞争区生成镜像分配顺序：
    2组 -> 1,2,2,1
    3组 -> 1,2,3,3,2,1
    """
    remaining = group_sizes[:]
    seat_sequence = []

    for block in competition_blocks:
        pattern = block + block[::-1]
        idx = 0
        while any(remaining[g] > 0 for g in block):
            g = pattern[idx % len(pattern)]
            if remaining[g] > 0:
                seat_sequence.append(g)
                remaining[g] -= 1
            idx += 1

    return seat_sequence


def count_talkative(members):
    """统计一个组里有几个爱讲话学生"""
    return sum(1 for m in members if m["talkative"])


def calc_group_mean(members):
    if not members:
        return 0.0
    return fmean(m["avg"] for m in members)


def block_objective(groups, block):
    """
    目标函数：
    1. 竞争区内组均分尽量接近
    2. 组内成员分数尽量接近
    """
    means = [calc_group_mean(groups[g]) for g in block]
    block_mean = fmean(means) if means else 0.0

    mean_balance_penalty = sum(abs(m - block_mean) for m in means)

    compact_penalty = 0.0
    for g in block:
        scores = [m["avg"] for m in groups[g]]
        if scores:
            gm = fmean(scores)
            compact_penalty += sum(abs(x - gm) for x in scores)

    return mean_balance_penalty * 5 + compact_penalty


def can_swap_under_talkative_limit(groups, g1, i, g2, j):
    """
    交换两组成员后，仍需满足：
    每个组最多只能有 1 个爱讲话学生
    """
    s1 = groups[g1][i]
    s2 = groups[g2][j]

    new_g1 = groups[g1][:]
    new_g2 = groups[g2][:]

    new_g1[i] = s2
    new_g2[j] = s1

    return count_talkative(new_g1) <= 1 and count_talkative(new_g2) <= 1


def improve_block_by_swapping(groups, block, max_rounds=100):
    """
    在竞争区内做局部交换优化
    严格满足：每个组最多 1 个爱讲话学生
    """
    for _ in range(max_rounds):
        current_score = block_objective(groups, block)
        best_gain = 0
        best_swap = None

        for a in range(len(block)):
            for b in range(a + 1, len(block)):
                g1, g2 = block[a], block[b]

                for i in range(len(groups[g1])):
                    for j in range(len(groups[g2])):
                        if not can_swap_under_talkative_limit(groups, g1, i, g2, j):
                            continue

                        groups[g1][i], groups[g2][j] = groups[g2][j], groups[g1][i]
                        new_score = block_objective(groups, block)
                        groups[g1][i], groups[g2][j] = groups[g2][j], groups[g1][i]

                        gain = current_score - new_score
                        if gain > best_gain:
                            best_gain = gain
                            best_swap = (g1, i, g2, j)

        if best_swap is None:
            break

        g1, i, g2, j = best_swap
        groups[g1][i], groups[g2][j] = groups[g2][j], groups[g1][i]


def assign_students(students, group_sizes, seat_sequence):
    """
    按 seat_sequence 分配学生
    严格规则：每个组最多只能有 1 个爱讲话学生
    """
    total_talkative = sum(1 for s in students if s["talkative"])
    group_count = len(group_sizes)

    if total_talkative > group_count:
        raise ValueError(
            f"爱讲话学生共有 {total_talkative} 人，但总共只有 {group_count} 个组，"
            f"无法满足“每个组最多只能有 1 个爱讲话的学生”。"
        )

    groups = {i: [] for i in range(group_count)}
    remaining_seats = seat_sequence[:]

    for stu in students:
        placed = False

        for pos, g in enumerate(remaining_seats):
            if stu["talkative"] and count_talkative(groups[g]) >= 1:
                continue

            groups[g].append(stu)
            remaining_seats.pop(pos)
            placed = True
            break

        if not placed:
            raise ValueError(
                f"学生 {stu['name']} 无法分配。\n"
                f"请检查“爱讲话”人数是否过多，或分组人数设置是否合理。"
            )

    return groups


def make_competition_label_map(blocks):
    label_map = {}
    for idx, block in enumerate(blocks, start=1):
        group_text = "、".join(f"{g + 1}组" for g in block)
        label = f"竞争区{idx}（{group_text}）"
        for g in block:
            label_map[g] = label
    return label_map


def auto_adjust_column_width(writer, sheet_name, df):
    ws = writer.sheets[sheet_name]
    for i, col in enumerate(df.columns, start=1):
        max_len = len(str(col))
        for val in df[col].astype(str):
            max_len = max(max_len, len(val))
        ws.column_dimensions[ws.cell(1, i).column_letter].width = min(max_len + 2, 40)


def validate_groups(groups):
    """
    最终校验：
    每个组最多 1 个爱讲话学生
    """
    for g, members in groups.items():
        talkative_num = count_talkative(members)
        if talkative_num > 1:
            raise ValueError(f"第 {g + 1} 组爱讲话人数为 {talkative_num}，超过 1，不符合规则。")


def process_grouping(input_path, total_students_input, target_group_size, output_path):
    df = pd.read_excel(input_path)

    missing = REQUIRED_COLS - set(df.columns)
    if missing:
        raise ValueError(f"Excel 缺少必要列：{missing}")

    score_cols = [c for c in df.columns if c not in {"姓名", "是否爱讲话"}]
    if not score_cols:
        raise ValueError("未识别到成绩列。请确认除“姓名”“是否爱讲话”外，其余列都是成绩列。")

    for c in score_cols:
        df[c] = pd.to_numeric(df[c], errors="coerce")

    df["平均分"] = df[score_cols].mean(axis=1, skipna=True)

    invalid_rows = df[df["平均分"].isna()]
    if not invalid_rows.empty:
        names = invalid_rows["姓名"].astype(str).tolist()
        raise ValueError(f"这些学生没有有效成绩，无法计算平均分：{names}")

    actual_students = len(df)
    total_students = actual_students

    students = []
    for _, row in df.iterrows():
        stu = row.to_dict()
        stu["name"] = str(row["姓名"])
        stu["talkative"] = normalize_talkative(row["是否爱讲话"])
        stu["avg"] = float(row["平均分"])
        students.append(stu)

    students_sorted = sorted(students, key=lambda x: x["avg"], reverse=True)

    group_sizes = build_group_sizes(total_students, target_group_size)
    group_count = len(group_sizes)
    competition_blocks = build_competition_blocks(group_count)
    seat_sequence = build_seat_sequence(group_sizes, competition_blocks)

    try:
        groups = assign_students(students_sorted, group_sizes, seat_sequence)
    except ValueError:
        # 备选方案：先放爱讲话学生，再放其他学生
        talkative_students = [s for s in students_sorted if s["talkative"]]
        quiet_students = [s for s in students_sorted if not s["talkative"]]
        groups = assign_students(talkative_students + quiet_students, group_sizes, seat_sequence)

    for block in competition_blocks:
        improve_block_by_swapping(groups, block)

    for g in groups:
        groups[g] = sorted(groups[g], key=lambda x: x["avg"], reverse=True)

    validate_groups(groups)

    label_map = make_competition_label_map(competition_blocks)

    detail_rows = []
    summary_rows = []

    for g in range(group_count):
        members = groups[g]
        group_mean = calc_group_mean(members)
        talkative_num = count_talkative(members)

        summary_rows.append({
            "组号": g + 1,
            "竞争区": label_map[g],
            "组人数": len(members),
            "爱讲话人数": talkative_num,
            "组平均分": round(group_mean, 2),
            "成员名单": "、".join(str(m["姓名"]) for m in members)
        })

        for idx, stu in enumerate(members, start=1):
            row = {
                "组号": g + 1,
                "组内序号": idx,
                "竞争区": label_map[g],
                "学生平均分": round(stu["avg"], 2),
                "组平均分": round(group_mean, 2),
            }

            for col in df.columns:
                if col != "平均分":
                    row[col] = stu.get(col)

            detail_rows.append(row)

    detail_df = pd.DataFrame(detail_rows)
    summary_df = pd.DataFrame(summary_rows)

    detail_cols = ["组号", "组内序号", "竞争区", "学生平均分", "组平均分", "姓名", "是否爱讲话"] + score_cols
    detail_df = detail_df[detail_cols]
    summary_df = summary_df[["组号", "竞争区", "组人数", "爱讲话人数", "组平均分", "成员名单"]]

    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        detail_df.to_excel(writer, index=False, sheet_name="分组结果")
        summary_df.to_excel(writer, index=False, sheet_name="分组汇总")

        try:
            auto_adjust_column_width(writer, "分组结果", detail_df)
            auto_adjust_column_width(writer, "分组汇总", summary_df)
        except Exception:
            pass

    return actual_students, group_sizes, summary_df


def main():
    root = tk.Tk()
    root.withdraw()

    messagebox.showinfo(
        "提示",
        "请选择班级成绩 Excel 文件。\n\n"
        "Excel 需要包含列：\n"
        "1. 姓名\n"
        "2. 是否爱讲话\n"
        "3. 其他所有成绩列\n\n"
        "规则：每个组最多只能有 1 个爱讲话的学生。"
    )

    input_path = filedialog.askopenfilename(
        title="选择班级成绩 Excel 文件",
        filetypes=[("Excel 文件", "*.xlsx *.xls")]
    )

    if not input_path:
        messagebox.showinfo("已取消", "未选择文件，程序结束。")
        return

    total_students_input = simpledialog.askinteger(
        "输入全班人数",
        "请输入全班人数（如 44）：",
        minvalue=1
    )
    if total_students_input is None:
        messagebox.showinfo("已取消", "未输入全班人数，程序结束。")
        return

    target_group_size = simpledialog.askinteger(
        "输入每组人数",
        "请输入每组人数（如 4）：",
        minvalue=1
    )
    if target_group_size is None:
        messagebox.showinfo("已取消", "未输入每组人数，程序结束。")
        return

    input_file = Path(input_path)
    default_output = input_file.with_name(input_file.stem + "_分组结果.xlsx")

    output_path = filedialog.asksaveasfilename(
        title="选择结果保存位置",
        defaultextension=".xlsx",
        initialfile=default_output.name,
        filetypes=[("Excel 文件", "*.xlsx")]
    )

    if not output_path:
        messagebox.showinfo("已取消", "未选择保存位置，程序结束。")
        return

    try:
        actual_students, group_sizes, summary_df = process_grouping(
            input_path=input_path,
            total_students_input=total_students_input,
            target_group_size=target_group_size,
            output_path=output_path
        )

        if actual_students != total_students_input:
            messagebox.showwarning(
                "人数不一致",
                f"你输入的全班人数是 {total_students_input}，\n"
                f"但 Excel 实际人数是 {actual_students}。\n"
                f"程序已按 Excel 实际人数处理。"
            )

        group_desc = "、".join([f"{i+1}组({size}人)" for i, size in enumerate(group_sizes)])

        messagebox.showinfo(
            "分组完成",
            f"分组完成，结果已保存到：\n{output_path}\n\n"
            f"共 {len(group_sizes)} 组：\n{group_desc}\n\n"
            f"规则已执行：每个组最多 1 个爱讲话学生。"
        )

    except Exception as e:
        messagebox.showerror("运行失败", f"程序运行出错：\n\n{str(e)}")


if __name__ == "__main__":
    main()
