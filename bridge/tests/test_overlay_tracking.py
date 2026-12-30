"""Unit tests for the target outline's follow-window geometry and safe occlusion guards."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bridge.overlays import TargetOverlay  # noqa: E402
from bridge import winapi  # noqa: E402


class TargetOverlayTrackingTests(unittest.TestCase):
    def test_target_rect_follows_window_drag(self):
        # Baseline window (100,100)-(500,400), control target inside it.
        baseline_window = [100, 100, 500, 400]
        baseline_target = [150, 150, 250, 200]
        # Window dragged right/down by (+200,+100) and enlarged slightly.
        dragged_window = [300, 200, 760, 560]
        moved = TargetOverlay._following_rect(baseline_window, baseline_target, dragged_window)
        self.assertEqual(moved, [350, 250, 450, 300])
        # A whole-window target keeps matching the entire current window rect.
        self.assertEqual(TargetOverlay._following_rect(baseline_window, baseline_window, dragged_window), dragged_window)

    def test_occlusion_guard_rejects_missing_or_minimized_handles(self):
        self.assertFalse(winapi.window_is_fully_presented(0, [0, 0, 100, 100]))
        self.assertFalse(winapi.window_is_fully_presented(0x7FFFFFFF, [0, 0, 100, 100]))
        # A target rect outside the target window cannot be considered fully presented.
        # Use any real window handle existing on this desktop; if none, just skip that branch.
        desktop = winapi.get_foreground_window()
        if desktop:
            self.assertFalse(winapi.window_is_fully_presented(desktop, [-100000, -100000, -99990, -99990]))


if __name__ == "__main__":
    unittest.main()
