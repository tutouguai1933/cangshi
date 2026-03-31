"""Regression tests for the browser snapshot script."""

from __future__ import annotations

import unittest
from pathlib import Path


class SnapshotScriptTests(unittest.TestCase):
    """Guards against Douyin scroll regressions in the snapshot helper."""

    def test_douyin_scroll_uses_preferred_scroll_host_and_total_count(self) -> None:
        """Douyin favorite video pages should scroll the inner host and honor page totals."""
        script_path = Path('scripts') / 'automation' / 'Invoke-CdpSnapshot.ps1'
        content = script_path.read_text(encoding='utf-8')

        self.assertIn('const findPreferredScrollHost = () => {', content)
        self.assertIn('showSubTab=video', content)
        self.assertIn('scrollForward(scrollHost, step);', content)
        self.assertIn(r'bodyText.match(/\u5171\s*(\d+)\s*\u4e2a\u89c6\u9891/)', content)
        self.assertIn(r'/(?:\u6536\u85cf|\u89c6\u9891)/.test(text)', content)
        self.assertIn('scrollHostTag', content)


    def test_douyin_favorite_video_page_has_specific_card_extraction(self) -> None:
        """Douyin favorite video pages should extract one summary per video card."""
        script_path = Path('scripts') / 'automation' / 'Invoke-CdpSnapshot.ps1'
        content = script_path.read_text(encoding='utf-8')

        self.assertIn('const isDouyinItemHref = (href) =>', content)
        self.assertIn('const isDouyinMetricLine = (line) =>', content)
        self.assertIn('const findDouyinVideoCard = (anchor) =>', content)
        self.assertIn('const collectDouyinFavoriteVideoCards = () =>', content)


if __name__ == '__main__':
    unittest.main()
