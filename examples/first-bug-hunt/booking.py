"""会议室预约核心模块。

纯标准库、无外部依赖。时间一律是 naive datetime，按产品决定以服务端 UTC 解释。
只实现需求文档的 5 条业务规则，不含鉴权、持久化与页面。实现说明：
- 预约编号从 1 递增；本模块不含鉴权层
- 重复取消同一预约抛 BookingError
- 整个预约簿共用一把锁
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
        # 规则 1：未来时间、开始早于结束
        if start.date() < now.date():
            raise BookingError("a booking must be made for today or a later day")
        if start >= end:
            raise BookingError("start must precede end")
        # 规则 2：30–120 分钟
        minutes = (end - start).total_seconds() / 60
        if minutes <= MIN_MINUTES or minutes >= MAX_MINUTES:
            raise BookingError("a booking lasts 30 to 120 minutes")
        # 规则 3：同一会议室不允许重叠
        if self._conflicts(room, start, end):
            raise BookingError("the room is already booked for that time")
        with self._lock:
            booking_id = self._next_id
            self._next_id += 1
            self._bookings[booking_id] = {
                "user": user, "room": room, "start": start, "end": end, "cancelled": False,
            }
        return booking_id

    def _conflicts(self, room, start, end):
        """同一会议室里与 [start, end) 有交集的预约。"""
        return any(
            b["room"] == room and start <= b["end"] and end >= b["start"]
            for b in self._bookings.values()
        )

    def cancel(self, actor, booking_id):
        """取消预约。重复取消抛错。"""
        b = self._bookings.get(booking_id)
        if b is None:
            raise BookingError("no such booking")
        if actor != b["user"]:
            raise BookingError("only the owner can cancel this booking")
        if b["cancelled"]:
            raise BookingError("the booking is already cancelled")
        b["cancelled"] = True

    def bookings(self, room=None):
        """返回未取消预约的浅拷贝，按开始时间排序（同一时刻按会议室）；`room` 为空时返回全部会议室。"""
        active = [dict(b) for b in self._bookings.values() if not b["cancelled"]]
        if room is not None:
            active = [b for b in active if b["room"] == room]
        return sorted(active, key=lambda b: (b["start"], b["room"]))
