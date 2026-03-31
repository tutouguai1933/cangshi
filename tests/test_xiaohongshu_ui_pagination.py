from __future__ import annotations

import unittest

from services.api.routes.xiaohongshu_ui import render_xiaohongshu_wizard_page


class XiaohongshuUiPaginationTests(unittest.TestCase):
    def test_page_contains_preview_summary_and_action_controls(self) -> None:
        page = render_xiaohongshu_wizard_page()

        self.assertIn('previewSummary', page)
        self.assertIn('syncSummary', page)
        self.assertIn('btn-prev-page', page)
        self.assertIn('btn-next-page', page)
        self.assertIn('btn-open-library', page)
        self.assertIn('btn-open-latest-items', page)
        self.assertIn('setActionButtonStates', page)
        self.assertIn('renderSavedConnectionStatus', page)
        self.assertIn('加载已保存连接', page)
        self.assertIn("window.open(target, '_blank', 'noopener')", page)


if __name__ == '__main__':
    unittest.main()
