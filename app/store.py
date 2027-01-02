"""データソースとの境界。

データソースを差し替えるときは、次の4操作を持つクラスを1つ作り、
server.py の create_store() で生成しているストアを置き換える。

    list()                        -> [task, ...]        本文は含まない
    get(id)                       -> task               本文(body)を含む
    create(task)                  -> task
    update(id, changes, version)  -> task               version が古ければ Conflict。changes には body も指定できる

task は次のキーを持つ dict。
    id, version : 中身に意味を持たせない文字列
    title, status, priority, due, completed : due は YYYY-MM-DD、completed は YYYY-MM-DD HH:MM。どちらも空文字でもよい
    problems    : 人に直してほしい点の説明（なければ空リスト）
"""

from datetime import datetime

STATUSES = {"todo": "未着手", "doing": "進行中", "waiting": "待ち", "done": "完了"}
PRIORITIES = {"high": "高", "medium": "中", "low": "低"}
FIELDS = ("title", "status", "priority", "due", "completed")
DATE_FORMATS = {"due": ("%Y-%m-%d", "YYYY-MM-DD"), "completed": ("%Y-%m-%d %H:%M", "YYYY-MM-DD HH:MM")}


class NotFound(Exception):
    """対象のタスクがない。"""


class Conflict(Exception):
    """読み込んだ後に、ほかの誰かがタスクを更新していた。"""


class Invalid(Exception):
    """入力またはデータが正しくない。"""


def check_field(key, value):
    """項目の値を検査し、問題があれば説明を、なければ None を返す。"""
    if key not in FIELDS:
        return f"変更できない項目です: {key}"
    if not isinstance(value, str):
        return f"{key} は文字列で指定してください"
    if key == "title":
        if not value.strip():
            return "title が空です"
        if len(value.splitlines()) > 1:
            return "title に改行は使えません"
    if key == "status" and value not in STATUSES:
        return f"status が不正です: {value or '（空）'}"
    if key == "priority" and value not in PRIORITIES:
        return f"priority が不正です: {value or '（空）'}"
    if key in DATE_FORMATS and value:
        pattern, label = DATE_FORMATS[key]
        try:
            valid = datetime.strptime(value, pattern).strftime(pattern) == value
        except ValueError:
            valid = False
        if not valid:
            return f"{key} は {label} で指定してください: {value}"
    return None


def with_completed(changes, status=""):
    """状態の変更に合わせて完了日時を補う。status は変更前の状態。

    完了にしたら現在の日時を入れ、完了から戻したら消す。完了日時の指定があればそれを優先する。
    """
    new = changes.get("status", status)
    if new == status or "completed" in changes:
        return changes
    now = datetime.now().strftime(DATE_FORMATS["completed"][0])
    return {**changes, "completed": now if new == "done" else ""}


def require_valid(fields):
    """不正な項目が1つでもあれば Invalid を送出する。"""
    problems = [p for p in (check_field(k, v) for k, v in fields.items()) if p]
    if problems:
        raise Invalid(" / ".join(problems))
