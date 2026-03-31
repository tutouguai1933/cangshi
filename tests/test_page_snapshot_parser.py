from __future__ import annotations

import unittest

from packages.connectors.page_snapshot_parser import parse_snapshot


class PageSnapshotParserTests(unittest.TestCase):
    def test_parse_xiaohongshu_snapshot_extracts_visible_items(self) -> None:
        snapshot = {
            'title': '我的小红书收藏',
            'url': 'https://www.xiaohongshu.com/explore',
            'text': '收藏列表',
            'html': '''
                <html><body>
                    <a href="https://www.xiaohongshu.com/explore/abc123">雅思备考笔记</a>
                    <a href="https://www.xiaohongshu.com/discovery/item/def456">留学申请经验</a>
                    <a href="https://www.xiaohongshu.com/collection/1">我的专辑</a>
                </body></html>
            ''',
        }

        result = parse_snapshot('xiaohongshu', snapshot)

        self.assertEqual(result['count'], 2)
        self.assertEqual(result['current_collection']['name'], '我的小红书收藏')
        self.assertEqual(result['items'][0]['title'], '雅思备考笔记')
        self.assertEqual(result['collections'][0]['name'], '我的专辑')

    def test_parse_xiaohongshu_note_favorites_uses_visible_cards_only(self) -> None:
        snapshot = {
            'title': '小红书收藏内容',
            'url': 'https://www.xiaohongshu.com/user/profile/64398e2a000000000d019578?tab=fav&subTab=note',
            'text': '收藏内容',
            'html': '<html><body><div id="root"></div></body></html>',
            'visible_links': [
                {
                    'href': 'https://www.xiaohongshu.com/explore/abc123',
                    'text': '雅思备考笔记',
                    'containerText': '雅思备考笔记\n7天从6到7.5\n这是我的提分经验',
                },
                {
                    'href': 'https://www.xiaohongshu.com/collection/1',
                    'text': '我的专辑',
                    'containerText': '我的专辑\n12篇内容',
                },
            ],
        }

        result = parse_snapshot('xiaohongshu', snapshot)

        self.assertEqual(result['count'], 1)
        self.assertEqual(len(result['items']), 1)
        self.assertEqual(len(result['collections']), 0)
        self.assertEqual(result['items'][0]['title'], '雅思备考笔记')
        self.assertIn('7天从6到7.5', result['items'][0]['summary'])

    def test_parse_xiaohongshu_note_favorites_prefers_visible_cards_over_id_links(self) -> None:
        snapshot = {
            'title': '小红书收藏内容',
            'url': 'https://www.xiaohongshu.com/user/profile/64398e2a000000000d019578?tab=fav&subTab=note',
            'text': '收藏内容',
            'html': '<html><body><div id="root"></div></body></html>',
            'visible_links': [
                {
                    'href': 'https://www.xiaohongshu.com/explore/69ae5ddc000000001a0327de',
                    'text': '69ae5ddc000000001a0327de',
                    'containerText': '69ae5ddc000000001a0327de',
                }
            ],
            'visible_cards': [
                {
                    'href': 'https://www.xiaohongshu.com/explore/69ae5ddc000000001a0327de',
                    'title': '雅思二战上岸经验',
                    'summary': '从 6 分到 7.5 的完整复盘',
                    'author': 'Mina',
                    'containerText': '雅思二战上岸经验\n从 6 分到 7.5 的完整复盘\nMina',
                    'kind': 'item',
                }
            ],
        }

        result = parse_snapshot('xiaohongshu', snapshot)

        self.assertEqual(result['count'], 1)
        self.assertEqual(result['items'][0]['title'], '雅思二战上岸经验')
        self.assertIn('从 6 分到 7.5', result['items'][0]['summary'])

    def test_parse_snapshot_keeps_more_than_sixty_visible_cards(self) -> None:
        visible_cards = []
        for index in range(80):
            visible_cards.append(
                {
                    'href': f'https://www.xiaohongshu.com/explore/item-{index}',
                    'title': f'收藏笔记 {index}',
                    'summary': f'这是第 {index} 条摘要',
                    'containerText': f'收藏笔记 {index}\n这是第 {index} 条摘要',
                    'kind': 'item',
                }
            )
        snapshot = {
            'title': '小红书收藏内容',
            'url': 'https://www.xiaohongshu.com/user/profile/64398e2a000000000d019578?tab=fav&subTab=note',
            'text': '收藏内容',
            'html': '<html><body><div id="root"></div></body></html>',
            'visible_cards': visible_cards,
        }

        result = parse_snapshot('xiaohongshu', snapshot)

        self.assertEqual(result['count'], 80)
        self.assertEqual(len(result['items']), 80)
        self.assertEqual(result['items'][79]['title'], '收藏笔记 79')

    def test_parse_xiaohongshu_note_favorites_filters_navigation_noise(self) -> None:
        snapshot = {
            'title': '小红书收藏内容',
            'url': 'https://www.xiaohongshu.com/user/profile/64398e2a000000000d019578?tab=fav&subTab=note',
            'text': '收藏内容',
            'html': '<html><body><div id="root"></div></body></html>',
            'visible_cards': [
                {
                    'href': 'https://www.xiaohongshu.com/explore',
                    'title': '创作中心',
                    'summary': '业务合作',
                    'containerText': '创作中心\n业务合作',
                    'kind': 'item',
                },
                {
                    'href': 'https://www.xiaohongshu.com/livelist?channel_id=0&channel_type=web_live_list',
                    'title': '直播',
                    'summary': '发现 / 发布 / 通知',
                    'containerText': '直播\n发现 / 发布 / 通知',
                    'kind': 'item',
                },
                {
                    'href': 'https://www.xiaohongshu.com/explore/69ae5ddc000000001a0327de',
                    'title': '雅思二战上岸经验',
                    'summary': '从 6 分到 7.5 的完整复盘',
                    'containerText': '雅思二战上岸经验\n从 6 分到 7.5 的完整复盘',
                    'kind': 'item',
                },
            ],
        }

        result = parse_snapshot('xiaohongshu', snapshot)

        self.assertEqual(result['count'], 1)
        self.assertEqual(result['items'][0]['title'], '雅思二战上岸经验')

    def test_parse_xiaohongshu_note_favorites_uses_initial_state_when_cards_missing(self) -> None:
        snapshot = {
            'title': '没错是Icarus😀 - 小红书',
            'url': 'https://www.xiaohongshu.com/user/profile/64398e2a000000000d019578?tab=fav&subTab=note',
            'text': '创作中心 发现 我',
            'html': '''
                <html><body>
                    <script>
                      window.__INITIAL_STATE__ = {
                        "feeds": [
                          {
                            "id": "69ae5ddc000000001a0327de",
                            "modelType": "note",
                            "noteCard": {
                              "displayTitle": "一行命令，让Claude Code和Codex交互合作",
                              "desc": "这是一篇关于多智能体协作的笔记",
                              "user": {
                                "nickname": "rkt"
                              }
                            },
                            "trackId": "track-1"
                          },
                          {
                            "id": "6922caa9000000001e003c8c",
                            "modelType": "note",
                            "noteCard": {
                              "displayTitle": "Code is cheap, show me the talk",
                              "user": {
                                "nickName": "麦克雷"
                              }
                            },
                            "trackId": "track-2"
                          }
                        ]
                      }
                    </script>
                </body></html>
            ''',
            'visible_links': [
                {
                    'href': 'https://www.xiaohongshu.com/explore',
                    'text': '发现',
                    'containerText': '发现\n直播\n发布\n通知\n我',
                }
            ],
            'visible_cards': [],
        }

        result = parse_snapshot('xiaohongshu', snapshot)

        self.assertEqual(result['count'], 2)
        self.assertEqual(result['items'][0]['title'], '一行命令，让Claude Code和Codex交互合作')
        self.assertEqual(result['items'][0]['author'], 'rkt')
        self.assertIn('多智能体协作', result['items'][0]['summary'])
        self.assertEqual(result['items'][1]['author'], '麦克雷')
        self.assertEqual(result['items'][1]['url'], 'https://www.xiaohongshu.com/explore/6922caa9000000001e003c8c')

    def test_parse_xiaohongshu_note_favorites_merges_initial_state_with_visible_cards(self) -> None:
        snapshot = {
            'title': '没错是Icarus😀 - 小红书',
            'url': 'https://www.xiaohongshu.com/user/profile/64398e2a000000000d019578?tab=fav&subTab=note',
            'text': '收藏内容',
            'html': '''
                <html><body>
                    <script>
                      window.__INITIAL_STATE__ = {
                        "feeds": [
                          {
                            "id": "69ae5ddc000000001a0327de",
                            "noteCard": {
                              "displayTitle": "一行命令，让Claude Code和Codex交互合作",
                              "user": {
                                "nickname": "rkt"
                              }
                            }
                          },
                          {
                            "id": "6922caa9000000001e003c8c",
                            "noteCard": {
                              "displayTitle": "Code is cheap, show me the talk",
                              "user": {
                                "nickName": "麦克雷"
                              }
                            }
                          }
                        ]
                      }
                    </script>
                </body></html>
            ''',
            'visible_cards': [
                {
                    'href': 'https://www.xiaohongshu.com/explore/69ae5ddc000000001a0327de',
                    'title': '一行命令，让Claude Code和Codex交互合作',
                    'summary': '首屏卡片摘要',
                    'author': 'rkt',
                    'containerText': '一行命令，让Claude Code和Codex交互合作\n首屏卡片摘要\nrkt',
                    'kind': 'item',
                }
            ],
        }

        result = parse_snapshot('xiaohongshu', snapshot)

        self.assertEqual(result['count'], 2)
        self.assertEqual(result['items'][0]['title'], '一行命令，让Claude Code和Codex交互合作')
        self.assertEqual(result['items'][1]['title'], 'Code is cheap, show me the talk')

    def test_parse_xiaohongshu_note_favorites_merges_runtime_state_cards(self) -> None:
        snapshot = {
            'title': '小红书收藏内容',
            'url': 'https://www.xiaohongshu.com/user/profile/64398e2a000000000d019578?tab=fav&subTab=note',
            'text': '收藏内容\n共 972 条笔记',
            'html': '<html><body><div id="root"></div></body></html>',
            'visible_cards': [
                {
                    'href': 'https://www.xiaohongshu.com/explore/first-visible',
                    'title': '首屏卡片',
                    'summary': '首屏摘要',
                    'containerText': '首屏卡片\n首屏摘要',
                    'kind': 'item',
                }
            ],
            'state_cards': [
                {
                    'href': 'https://www.xiaohongshu.com/explore/runtime-1',
                    'title': '滚动后加载的笔记 1',
                    'summary': '这是运行时里累积出来的摘要 1',
                    'author': '作者A',
                    'containerText': '滚动后加载的笔记 1\n这是运行时里累积出来的摘要 1\n作者A',
                    'kind': 'item',
                },
                {
                    'href': 'https://www.xiaohongshu.com/explore/runtime-2',
                    'title': '滚动后加载的笔记 2',
                    'summary': '这是运行时里累积出来的摘要 2',
                    'author': '作者B',
                    'containerText': '滚动后加载的笔记 2\n这是运行时里累积出来的摘要 2\n作者B',
                    'kind': 'item',
                },
            ],
        }

        result = parse_snapshot('xiaohongshu', snapshot)

        self.assertEqual(result['count'], 3)
        self.assertEqual(result['page_total_count'], 972)
        self.assertEqual(result['items'][1]['title'], '滚动后加载的笔记 1')
        self.assertEqual(result['items'][2]['author'], '作者B')


    def test_parse_douyin_snapshot_extracts_video_items(self) -> None:
        snapshot = {
            'title': '测试抖音账号的收藏视频',
            'url': 'https://www.douyin.com/user/self?from_tab_name=main&showSubTab=video&showTab=favorite_collection',
            'text': '收藏视频\\n共 972 个视频',
            'html': '''
                <html><body>
                    <a href="https://www.douyin.com/video/111">高效学习法</a>
                    <a href="https://www.douyin.com/note/222">晨间计划</a>
                    <a href="https://www.douyin.com/collection/333">我的合集</a>
                    <a href="https://www.douyin.com/user/self?showTab=favorite_collection">收藏</a>
                </body></html>
            ''',
        }

        result = parse_snapshot('douyin', snapshot)

        self.assertEqual(result['page_mode'], 'items_only')
        self.assertEqual(result['count'], 2)
        self.assertEqual(result['page_total_count'], 972)
        self.assertEqual(result['items'][1]['title'], '晨间计划')
        self.assertEqual(result['collections'], [])


    def test_parse_douyin_favorite_video_page_uses_items_only_mode(self) -> None:
        snapshot = {
            'title': '抖音收藏视频',
            'url': 'https://www.douyin.com/user/self?from_tab_name=main&showSubTab=video&showTab=favorite_collection',
            'text': '收藏视频\\n共 972 个视频',
            'html': '<html><body><div>共 972 个视频</div></body></html>',
            'visible_cards': [
                {
                    'href': 'https://www.douyin.com/video/111',
                    'title': '高效学习法',
                    'summary': '复习节奏整理',
                    'containerText': '高效学习法\\n复习节奏整理',
                    'kind': 'item',
                },
                {
                    'href': 'https://www.douyin.com/user/self',
                    'title': '首页',
                    'summary': '',
                    'containerText': '首页',
                    'kind': 'item',
                },
            ],
        }

        result = parse_snapshot('douyin', snapshot)

        self.assertEqual(result['page_mode'], 'items_only')
        self.assertEqual(result['count'], 1)
        self.assertEqual(result['page_total_count'], 972)
        self.assertEqual(result['items'][0]['title'], '高效学习法')

    def test_parse_douyin_favorite_video_page_filters_shared_metric_summary(self) -> None:
        snapshot = {
            'title': '抖音收藏视频',
            'url': 'https://www.douyin.com/user/self?from_tab_name=main&showSubTab=video&showTab=favorite_collection',
            'text': '收藏视频\n共 972 个视频',
            'html': '<html><body><div>共 972 个视频</div></body></html>',
            'visible_cards': [
                {
                    'href': 'https://www.douyin.com/video/111',
                    'title': '春日樱花韩系拍照姿势',
                    'summary': '20.4万 / 存一些春日樱花韩系拍照姿势～出门必须出片！ #拍照 #韩系 / 26.8万',
                    'containerText': '春日樱花韩系拍照姿势\n20.4万\n存一些春日樱花韩系拍照姿势～出门必须出片！ #拍照 #韩系\n26.8万',
                    'kind': 'item',
                }
            ],
        }

        result = parse_snapshot('douyin', snapshot)

        self.assertEqual(result['count'], 1)
        self.assertEqual(result['items'][0]['title'], '春日樱花韩系拍照姿势')
        self.assertEqual(result['items'][0]['summary'], '存一些春日樱花韩系拍照姿势～出门必须出片！ #拍照 #韩系')


    def test_parse_xiaohongshu_note_favorites_extracts_total_count(self) -> None:
        snapshot = {
            'title': '没错是Icarus😀 的收藏 - 小红书',
            'url': 'https://www.xiaohongshu.com/user/profile/64398e2a000000000d019578?tab=fav&subTab=note',
            'text': '收藏内容\n共 972 条笔记',
            'html': '<html><body><div>收藏内容</div><div>972</div></body></html>',
            'visible_cards': [
                {
                    'href': 'https://www.xiaohongshu.com/explore/abc123',
                    'title': '雅思二战上岸经验',
                    'summary': '从 6 分到 7.5 的完整复盘',
                    'containerText': '雅思二战上岸经验\n从 6 分到 7.5 的完整复盘',
                    'kind': 'item',
                }
            ],
        }

        result = parse_snapshot('xiaohongshu', snapshot)

        self.assertEqual(result['count'], 1)
        self.assertEqual(result['page_total_count'], 972)

if __name__ == '__main__':
    unittest.main()

