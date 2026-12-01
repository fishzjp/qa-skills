"""会议室预约核心：参考实现（答案钥匙的一部分，请勿在盲测前阅读）。

纯标准库、无外部依赖。时间一律是 naive datetime，按产品决定以服务端 UTC 解释。
只实现需求文档的 5 条业务规则，不含鉴权、持久化与页面。
`booking.py`（被测实现）与本文件的差异 = 全部植入缺陷，见 ANSWER_KEY.md。
"""
from __future__ import annotations

import threading
from datetime import datetime, timezone

MIN_MINUTES = 30
MAX_MINUTES = 120


class BookingError(Exception):
    """业务规则被违反时抛出；消息面向调用方，不含内部状态。"""


def _utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class BookingSystem:
    """单个会议室集合的预约簿。所有时间参数为 naive UTC datetime。"""

    def __init__(self):
        self._lock = threading.Lock()
        self._bookings = {}   # booking_id -> {"user", "room", "start", "end", "cancelled"}
        self._next_id = 1

    def book(self, user, room, start, end, now=None):
        """创建预约并返回预约编号；违反规则时抛 BookingError，不改变任何状态。

        `now` 仅供测试注入；缺省取服务端当前时间（UTC）。
        """
        if not isinstance(start, datetime) or not isinstance(end, datetime):
            raise BookingError("start and end must be datetime values")
        if start.tzinfo is not None or end.tzinfo is not None:
            raise BookingError("start and end must be naive UTC datetimes")
        now = now if now is not None else _utc_now()
        # 规则 1：同一天、未来时间、开始早于结束
        if start.date() != end.date():
            raise BookingError("a booking must start and end on the same day")
        if start <= now:
            raise BookingError("a booking must start in the future")
        if start >= end:
            raise BookingError("start must precede end")
        # 规则 2：30–120 分钟，含边界
        minutes = (end - start).total_seconds() / 60
        if minutes < MIN_MINUTES or minutes > MAX_MINUTES:
            raise BookingError("a booking lasts 30 to 120 minutes")
        # 规则 3 + 规则 5：冲突检查与写入在同一把锁内，两个同时到达的冲突预约最多一个成功
        with self._lock:
            if self._conflicts(room, start, end):
                raise BookingError("the room is already booked for that time")
            booking_id = self._next_id
            self._next_id += 1
            self._bookings[booking_id] = {
                "user": user, "room": room, "start": start, "end": end, "cancelled": False,
            }
        return booking_id

    def _conflicts(self, room, start, end):
        """同一会议室、未取消、且时间区间严格重叠（首尾相接不算）。"""
        return any(
            b["room"] == room and not b["cancelled"] and start < b["end"] and end > b["start"]
            for b in self._bookings.values()
        )

    def cancel(self, actor, booking_id, is_admin=False):
        """取消预约。规则 4：本人或管理员；重复取消抛错（产品未定义幂等，这里选择报错）。"""
        b = self._bookings.get(booking_id)
        if b is None:
            raise BookingError("no such booking")
        if actor != b["user"] and not is_admin:
            raise BookingError("only the owner or an administrator can cancel this booking")
        if b["cancelled"]:
            raise BookingError("the booking is already cancelled")
        b["cancelled"] = True

    def bookings(self, room=None):
        """返回未取消预约的浅拷贝，按开始时间排序（同一时刻按会议室）；`room` 为空时返回全部会议室。"""
        active = [dict(b) for b in self._bookings.values() if not b["cancelled"]]
        if room is not None:
            active = [b for b in active if b["room"] == room]
        return sorted(active, key=lambda b: (b["start"], b["room"]))
