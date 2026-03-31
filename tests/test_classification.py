import unittest

from packages.core.classification import infer_taxonomy


class ClassificationTests(unittest.TestCase):
    def test_infer_taxonomy_uses_platform_defaults_and_keywords(self) -> None:
        result = infer_taxonomy(
            source_platform='bilibili',
            source_type='bilibili_favorite_video',
            title='雅思时间管理技巧',
            summary='',
            content_text='',
            tags=[],
            category_primary='',
            category_secondary='',
        )

        self.assertEqual(result['category_primary'], '学习')
        self.assertEqual(result['category_secondary'], '语言')
        self.assertIn('B站', result['tags'])
        self.assertIn('视频', result['tags'])
        self.assertIn('雅思', result['tags'])

    def test_infer_taxonomy_keeps_existing_category_and_merges_tags(self) -> None:
        result = infer_taxonomy(
            source_platform='xiaohongshu',
            source_type='xiaohongshu_page_item',
            title='健身打卡',
            summary='',
            content_text='',
            tags=['已收藏'],
            category_primary='生活',
            category_secondary='运动',
        )

        self.assertEqual(result['category_primary'], '生活')
        self.assertEqual(result['category_secondary'], '运动')
        self.assertIn('已收藏', result['tags'])
        self.assertIn('健身', result['tags'])


if __name__ == '__main__':
    unittest.main()
