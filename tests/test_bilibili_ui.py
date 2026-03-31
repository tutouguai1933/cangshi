from __future__ import annotations

import unittest

from services.api.routes.bilibili_ui import render_bilibili_wizard_page


class BilibiliWizardUiTests(unittest.TestCase):
    def test_wizard_page_contains_core_steps_and_local_qr(self) -> None:
        page = render_bilibili_wizard_page()

        self.assertIn('step-login', page)
        self.assertIn('step-collections', page)
        self.assertIn('step-preview', page)
        self.assertIn('step-sync', page)
        self.assertIn('qrcodeImage', page)
        self.assertIn('qr.createSvgTag(6, 2)', page)
        self.assertNotIn('api.qrserver.com', page)

    def test_wizard_page_contains_state_reset_guards(self) -> None:
        page = render_bilibili_wizard_page()

        self.assertIn('resetCollectionSelection', page)
        self.assertIn('resetConnectionScopedState', page)
        self.assertIn('applyConnection', page)
        self.assertIn('btn-open-items', page)
        self.assertIn('btn-open-knowledge', page)
        self.assertIn('btn-select-all-collections', page)
        self.assertIn('btn-sync-selected-items', page)
        self.assertIn('本地 ID：', page)
        self.assertIn('B 站 ID：', page)
        self.assertIn('数量：', page)
        self.assertIn('状态：', page)
        self.assertIn('选择这个收藏夹', page)
        self.assertNotIn('?? ID?', page)
        self.assertNotIn('B ? ID?', page)
        self.assertNotIn('选择这个收藏夹选择这个收藏夹', page)
        self.assertNotIn('选择这个收藏夹数量：??', page)
        self.assertIn('selectedCollectionIds', page)
        self.assertIn('syncSelectedCollections', page)
        self.assertIn('window.open(state.itemsPageUrl', page)
        self.assertIn('window.open(state.knowledgePageUrl', page)
        self.assertIn("setEnabled('btn-open-items', false);", page)
        self.assertIn("setEnabled('btn-open-knowledge', false);", page)
        self.assertIn('去知识检索看处理结果', page)


if __name__ == '__main__':
    unittest.main()
