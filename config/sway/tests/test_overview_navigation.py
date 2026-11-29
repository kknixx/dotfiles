"""Arrow-key cursor logic for workspace_overview.py — no compositor required.

Run: /usr/bin/python3 -m unittest config/sway/tests/test_overview_navigation.py -v
"""
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import workspace_overview as wo  # noqa: E402

COLUMNS = wo.GRID_COLUMNS
COUNT = len(wo.WORKSPACES)


class MoveSelectionTests(unittest.TestCase):
    def test_non_arrow_key_returns_none(self):
        for keyval in (wo.Gdk.KEY_a, wo.Gdk.KEY_Escape, wo.Gdk.KEY_Return, 0):
            self.assertIsNone(wo.move_selection(0, keyval))

    def test_right_and_left_move_one_tile(self):
        self.assertEqual(wo.move_selection(0, wo.Gdk.KEY_Right), 1)
        self.assertEqual(wo.move_selection(1, wo.Gdk.KEY_Left), 0)

    def test_left_and_right_wrap_within_the_row(self):
        self.assertEqual(wo.move_selection(0, wo.Gdk.KEY_Left), COLUMNS - 1)
        self.assertEqual(wo.move_selection(COLUMNS - 1, wo.Gdk.KEY_Right), 0)

    def test_down_and_up_move_one_row(self):
        self.assertEqual(wo.move_selection(0, wo.Gdk.KEY_Down), COLUMNS)
        self.assertEqual(wo.move_selection(COLUMNS, wo.Gdk.KEY_Up), 0)

    def test_vertical_moves_wrap_between_rows(self):
        # Wrapping keeps the column: Down from the last row returns to the
        # first row of the same column, Up from the first row to the last.
        self.assertEqual(wo.move_selection(COUNT - 1, wo.Gdk.KEY_Down), COLUMNS - 1)
        self.assertEqual(wo.move_selection(0, wo.Gdk.KEY_Up), COUNT - COLUMNS)

    def test_vertical_move_keeps_the_column(self):
        self.assertEqual(wo.move_selection(3, wo.Gdk.KEY_Down), 3 + COLUMNS)
        self.assertEqual(wo.move_selection(3 + COLUMNS, wo.Gdk.KEY_Up), 3)

    def test_every_arrow_keeps_the_cursor_inside_the_grid(self):
        for index in range(COUNT):
            for keyval in wo.ARROW_DELTAS:
                target = wo.move_selection(index, keyval)
                self.assertIsNotNone(target)
                self.assertGreaterEqual(target, 0)
                self.assertLess(target, COUNT)

    def test_truncated_last_row_does_not_overflow(self):
        # 7 tiles over 5 columns: tile 4 is the last of row 0; Down would land
        # on index 9, which does not exist, so the cursor stays put.
        self.assertEqual(wo.move_selection(4, wo.Gdk.KEY_Down, count=7), 4)

    def test_full_traversal_visits_every_tile(self):
        # Walking right then down covers the grid without repeats.
        seen = [0]
        index = 0
        for _ in range(COUNT - 1):
            index = wo.move_selection(index, wo.Gdk.KEY_Right) if len(seen) % COLUMNS else \
                wo.move_selection(index, wo.Gdk.KEY_Down)
            seen.append(index)
        self.assertEqual(sorted(seen), list(range(COUNT)))


if __name__ == "__main__":
    unittest.main()
