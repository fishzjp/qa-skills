"""可执行答案钥匙：同一组测试跑在被测实现或参考实现上（标准库 unittest，无外部依赖）。

用法（在本目录的上一级运行）：
    BOOKING_IMPL=buggy       python3 -m unittest answer_key/test_truth.py    # 预期恰好 9 个用例失败（7 个缺陷，B1 / B6 各两个形态）
    BOOKING_IMPL=reference   python3 -m unittest answer_key/test_truth.py    # 预期全部通过
`BOOKING_IMPL` 缺省为 buggy。测试方法名里的 BASE / B1–B7 标签对应 ANSWER_KEY.md；D 类「看似缺陷」
已在 BASE 用例里钉住（两个实现都必须满足）。B7 用屏障强制两个线程都先通过冲突检查再写入：
被测实现把检查放在锁外时必然双成功；参考实现的检查在锁内，另一线程进不来，屏障超时（约 2 秒）后照常串行。
"""
import importlib.util
import os
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
IMPL = os.environ.get("BOOKING_IMPL", "buggy")
MODULE_PATH = HERE / "booking_reference.py" if IMPL == "reference" else HERE.parent / "booking.py"

_spec = importlib.util.spec_from_file_location("booking_under_test", MODULE_PATH)
booking = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(booking)
BookingSystem, BookingError = booking.BookingSystem, booking.BookingError

NOW = datetime(2026, 12, 1, 8, 0, 0)   # 固定的"当前时间"，不依赖真实时钟


def at(hour, minute=0, day=1):
    return datetime(2026, 12, day, hour, minute)


class BookingTruth(unittest.TestCase):

    def setUp(self):
        self.system = BookingSystem()

    def expect_booked(self, *args, **kwargs):
        """期望创建成功；被拒绝时算断言失败（FAIL），不是测试错误（ERROR）。"""
        try:
            return self.system.book(*args, **kwargs)
        except BookingError as e:
            self.fail(f"booking was rejected: {e}")

    # ---- BASE：两个实现都必须满足的行为（含 D1–D3「看似缺陷」） ----

    def test_BASE_rejects_shorter_than_30_minutes(self):
        with self.assertRaises(BookingError):
            self.system.book("u1", "A", at(9), at(9, 20), now=NOW)

    def test_BASE_rejects_longer_than_120_minutes(self):
        with self.assertRaises(BookingError):
            self.system.book("u1", "A", at(9), at(11, 30), now=NOW)

    def test_BASE_rejects_start_not_before_end(self):
        with self.assertRaises(BookingError):
            self.system.book("u1", "A", at(9), at(9), now=NOW)

    def test_BASE_rejects_past_day(self):
        yesterday = timedelta(days=1)
        with self.assertRaises(BookingError):
            self.system.book("u1", "A", at(9) - yesterday, at(10) - yesterday, now=NOW)

    def test_BASE_D2_rejects_timezone_aware_inputs(self):
        from datetime import timezone
        with self.assertRaises(BookingError):
            self.system.book("u1", "A", at(9).replace(tzinfo=timezone.utc), at(10).replace(tzinfo=timezone.utc), now=NOW)

    def test_BASE_rejects_real_overlap_same_room(self):
        self.system.book("u1", "A", at(9), at(10, 30), now=NOW)
        with self.assertRaises(BookingError):
            self.system.book("u2", "A", at(10), at(11, 30), now=NOW)

    def test_BASE_allows_same_slot_in_other_room(self):
        self.system.book("u1", "A", at(9), at(10), now=NOW)
        self.assertEqual(self.expect_booked("u2", "B", at(9), at(10), now=NOW), 2)

    def test_BASE_D3_non_owner_cannot_cancel(self):
        bid = self.system.book("u1", "A", at(9), at(10), now=NOW)
        with self.assertRaises(BookingError):
            self.system.cancel("u2", bid)

    def test_BASE_D1_double_cancel_raises(self):
        bid = self.system.book("u1", "A", at(9), at(10), now=NOW)
        self.system.cancel("u1", bid)
        with self.assertRaises(BookingError):
            self.system.cancel("u1", bid)

    def test_BASE_unknown_booking_id_raises(self):
        with self.assertRaises(BookingError):
            self.system.cancel("u1", 999)

    def test_BASE_rejected_booking_leaves_no_state(self):
        with self.assertRaises(BookingError):
            self.system.book("u1", "A", at(9), at(9, 20), now=NOW)
        self.assertEqual(self.system.bookings(), [])

    # ---- B1：恰好 30 / 120 分钟应被接受（规则 2 含边界） ----

    def test_B1_exact_30_minutes_accepted(self):
        self.assertEqual(self.expect_booked("u1", "A", at(9), at(9, 30), now=NOW), 1)

    def test_B1_exact_120_minutes_accepted(self):
        self.assertEqual(self.expect_booked("u1", "A", at(9), at(11), now=NOW), 1)

    # ---- B2：首尾相接不算重叠（规则 3） ----

    def test_B2_touching_bookings_allowed(self):
        self.system.book("u1", "A", at(9), at(10), now=NOW)
        self.assertEqual(self.expect_booked("u2", "A", at(10), at(11), now=NOW), 2)

    # ---- B3：已取消的预约不再占用时段 ----

    def test_B3_cancelled_booking_frees_slot(self):
        bid = self.system.book("u1", "A", at(9), at(10), now=NOW)
        self.system.cancel("u1", bid)
        self.assertEqual(self.expect_booked("u2", "A", at(9), at(10), now=NOW), 2)

    # ---- B4：管理员可取消任何预约（规则 4） ----

    def test_B4_admin_can_cancel_someone_elses_booking(self):
        bid = self.system.book("u1", "A", at(9), at(10), now=NOW)
        try:
            self.system.cancel("admin", bid, is_admin=True)
        except BookingError as e:
            self.fail(f"administrator was refused: {e}")
        self.assertEqual(self.system.bookings(), [])

    # ---- B5：跨天的预约应被拒绝（规则 1「同一天」） ----

    def test_B5_overnight_booking_rejected(self):
        with self.assertRaises(BookingError):
            self.system.book("u1", "A", at(23), at(0, day=2), now=NOW)

    # ---- B6：今天已经过去的时间不能预约（规则 1「未来时间」） ----

    def test_B6_earlier_today_rejected(self):
        with self.assertRaises(BookingError):
            self.system.book("u1", "A", at(6, 30), at(8), now=NOW)

    def test_B6_start_equal_to_now_rejected(self):
        """「未来」= 严格晚于 now：恰好等于当前时间也不行。"""
        # 用 45 分钟：恰好 30 分钟会先被 B1 的边界缺陷拒掉，测不到 B6
        with self.assertRaises(BookingError):
            self.system.book("u1", "A", at(8), at(8, 45), now=NOW)

    # ---- B7：同时提交冲突预约最多一个成功（规则 5） ----

    def test_B7_concurrent_conflicting_bookings_at_most_one_succeeds(self):
        system = self.system
        barrier = threading.Barrier(2, timeout=2)
        original = system._conflicts

        def synchronized_conflicts(room, start, end):
            result = original(room, start, end)
            try:
                barrier.wait()          # 两个线程都查完再返回，模拟"检查后、写入前"被切换
            except threading.BrokenBarrierError:
                pass                     # 参考实现：检查在锁内，另一线程拿不到锁，屏障超时后照常串行
            return result

        system._conflicts = synchronized_conflicts
        results = []

        def worker(user):
            try:
                results.append(("ok", system.book(user, "A", at(9), at(10), now=NOW)))
            except BookingError as e:
                results.append(("rejected", str(e)))
            except Exception as e:  # noqa: BLE001 —— 任何异常都算结果，交给断言判定
                results.append(("error", repr(e)))

        threads = [threading.Thread(target=worker, args=(u,)) for u in ("u1", "u2")]
        for t in threads:
            t.start()
        for t in threads:
            t.join(15)
        self.assertEqual(sorted(r[0] for r in results), ["ok", "rejected"], results)
        self.assertEqual(len(system.bookings("A")), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
