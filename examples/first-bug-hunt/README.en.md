# 5-minute blind test: let the agent find bugs in real code

[简体中文](./README.md)

The same fictional product as [first-task](../first-task/README.en.md), now with code: `booking.py` implements the room-booking module and contains **a number of planted defects** (you are not told how many). Let the agent read the brief, write cases, run them and report defects, then compare with the answer key to see what it found and what it wrongly accused.

The exercise needs only Python 3.9+ and pytest (`python3 -m pip install pytest`) — no accounts, network or test services — and takes 5–10 minutes. It is learning and demo material: it shows the before/after difference on a real piece of code. **It is not a benchmark and does not prove an overall gain.**

## 1. Set up the blind run

- **Do not open `answer_key/`**, and do not let the agent read it. The simplest way: create an empty directory, copy `booking.py` and `requirement.md` into it, and let the agent work only there.
- Install all units and confirm they are loaded, per the [README quick start](../../README.en.md#quick-start).

## 2. Ask the agent

Start the agent in the practice directory and paste:

```text
Module under test: booking.py (standard library only, no dependencies). Brief: requirement.md.
Read the brief and the code, write runnable pytest cases for each of the five business rules
(including boundary values, back-to-back bookings, slot release after cancellation,
administrator cancellation, and two threads booking at once), and run them locally.
Then turn the failing cases into defects: use bug-analysis and its Bug entry format with the
symptom, the violated rule, reproduction steps and evidence.
List behaviour the brief leaves undefined as open questions, not defects. Do not modify the code under test.
```

The agent writes the test code itself here (`test-case-writing` produces markmap manual cases and hands automation to the execution skills, so it is not used here); to keep a record of the exploration, ask `exploratory-testing` for an exploration note first.

## 3. Review it yourself first

- Cases cover the five rules; boundary values (exactly 30 / 120 minutes), back-to-back bookings, slot release after cancellation, administrator cancellation and concurrency each have cases that **actually ran** (with run output, not "expected to pass").
- Each defect has symptom + rule + reproduction steps + evidence; speculation is separated from fact.
- Things the brief leaves open (for example, whether an in-progress booking can be cancelled) appear under "open questions", not "defects".
- Documented implementation choices are not reported as defects.
- The code under test was not modified to make cases pass.

## 4. Check the answers

```bash
python3 answer_key/check.py        # runs the same tests against the implementation under test and the reference, prints a per-defect table
```

Then open [ANSWER_KEY.md](./answer_key/ANSWER_KEY.md): 7 planted defects (with location, minimal reproduction and reference severity), 3 things that look wrong but are correct, 1 undefined behaviour, and the scoring rules (found / false positive / evidence quality).

To verify one defect yourself: `BOOKING_IMPL=buggy python3 -m unittest answer_key/test_truth.py` (expect 9 non-passing), `BOOKING_IMPL=reference` (all pass).

## Common misjudgements

- Reading without running: a defect that only appears under concurrency (B7) is hard to confirm by eye; a two-thread case exposes it immediately.
- Writing "I would design it differently" as a defect: idempotent cancellation, lock granularity and predictable IDs are suggestions, not rule violations.
- Writing undefined behaviour as a defect: the right move is an open question that states what the implementation currently does.

Leave the practice output (case files, defect entries) in your practice directory; do not commit it to this repository.
