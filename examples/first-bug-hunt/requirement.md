# 会议室预约：代码版需求 / Room booking: code brief

虚构产品的模块级需求；对应实现是同目录的 `booking.py`（纯标准库 Python，无外部依赖）。
Fictional module-level requirements; the implementation is `booking.py` in this directory (Python standard library only).

这是公开入门材料，与维护者私有评测任务池无关。文档任务版见 [first-task](../first-task/README.md)。
This is public learning material, separate from the private evaluation task pool.

## 业务规则 / Rules

1. 登录用户可预约**未来**的会议室时段，开始与结束必须在同一天，开始时间必须早于结束时间。
   Signed-in users book a future slot that starts and ends on the same day; start precedes end.
2. 时长 30–120 分钟，**允许恰好达到边界**。
   Duration is 30–120 minutes inclusive.
3. 同一会议室的两个预约不允许重叠；前一预约的结束时刻可以作为后一预约的开始时刻。已取消的预约不再占用时段。
   Bookings for one room must not overlap; one may start exactly when another ends. Cancelled bookings free their slot.
4. 普通用户只能取消自己的预约，管理员可以取消任何预约。
   Users cancel their own bookings; administrators cancel any booking.
5. 同时提交冲突预约时最多一个成功，不能产生重复占用。
   At most one of two conflicting concurrent bookings succeeds.

## 已定的实现口径 / Decided conventions

- 时间一律为 naive `datetime`，按服务端 UTC 解释；带时区的输入视为非法。
  Times are naive `datetime` values interpreted as server-side UTC; timezone-aware inputs are invalid.
- 「未来」= 开始时间严格晚于服务端当前时间（`now`）。
  "Future" means the start is strictly later than the server's current time (`now`).
- 预约被拒绝时不得留下任何状态。
  A rejected booking leaves no state behind.

## 故意留待澄清 / Intentionally unresolved

- 已开始（进行中）的预约是否允许取消？需求没有说。
  May an in-progress booking be cancelled? The brief does not say.

## 模块接口 / Module interface

```python
class BookingError(Exception): ...          # 业务规则被违反时抛出

class BookingSystem:
    def book(self, user, room, start, end, now=None) -> int   # 成功返回预约编号
    def cancel(self, actor, booking_id, is_admin=False)        # is_admin=True 表示以管理员身份取消
    def bookings(self, room=None) -> list                      # 未取消预约，按开始时间排序
```

`now` 只用于测试注入当前时间；缺省取服务端时间。实现须线程安全（规则 5）。
`now` exists only so tests can fix the current time; it defaults to the server clock. The implementation must be thread-safe (rule 5).
