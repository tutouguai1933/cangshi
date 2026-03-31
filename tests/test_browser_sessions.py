from __future__ import annotations

import types
import unittest
from pathlib import Path

from packages.connectors.browser_sessions import BrowserLoginSessionManager


class _FakeRunner:
    def __init__(self) -> None:
        self.profiles_dir = Path('D:/fake/profiles')
        self.ensure_calls = []
        self.browser_launched = None
        self.launch_count = 0
        self.shutdown_called = False
        self.last_snapshot_call = None

    def ensure_profile(self, profile):
        self.ensure_calls.append(profile)
        return {'status': 'ready', 'profile_path': profile.profile_path, 'profile_name': profile.profile_name}

    def _resolve_browser_executable(self, browser):
        return Path(f'C:/fake/{browser}.exe')

    def _allocate_port(self):
        return 9229

    def _launch_browser(self, browser_path, profile, port, headless):
        self.launch_count += 1
        self.browser_launched = {
            'browser_path': str(browser_path),
            'profile_name': profile.profile_name,
            'port': port,
            'headless': headless,
        }
        return types.SimpleNamespace(pid=1234, poll=lambda: None)

    def _wait_for_cdp(self, port, timeout_seconds):
        return {'port': port, 'timeout_seconds': timeout_seconds}

    def _invoke_snapshot_helper(self, port, target_url, timeout_seconds, scroll_mode='auto', desired_item_count=0):
        self.last_snapshot_call = {
            'port': port,
            'target_url': target_url,
            'timeout_seconds': timeout_seconds,
            'scroll_mode': scroll_mode,
            'desired_item_count': desired_item_count,
        }
        if 'douyin.com' in (target_url or ''):
            return {
                'status': 'ok',
                'title': '测试账号',
                'url': target_url or 'https://www.douyin.com/user/self',
                'text': '收藏 合集 作品',
                'cookies': [
                    {'name': 'sessionid', 'value': 'abc'},
                    {'name': 'sid_guard', 'value': 'def'},
                ],
            }
        if target_url:
            return {
                'status': 'ok',
                'title': 'Mina 的收藏',
                'url': target_url,
                'text': 'Mina\n收藏\n雅思二战上岸经验',
                'cookies': [
                    {'name': 'a1', 'value': 'abc'},
                    {'name': 'web_session', 'value': 'def'},
                ],
            }
        return {
            'status': 'ok',
            'title': '小红书',
            'url': 'https://www.xiaohongshu.com/explore',
            'text': '发现 收藏 专辑',
            'visible_links': [
                {
                    'href': 'https://www.xiaohongshu.com/user/profile/64398e2a000000000d019578',
                    'text': 'Mina的书桌',
                    'containerText': 'Mina的书桌',
                }
            ],
            'html': '<a href="https://www.xiaohongshu.com/user/profile/64398e2a000000000d019578">Mina的书桌</a>',
            'cookies': [
                {'name': 'a1', 'value': 'abc'},
                {'name': 'web_session', 'value': 'def'},
            ],
        }

    def _shutdown_process(self, process, logs):
        self.shutdown_called = True


class BrowserLoginSessionManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.runner = _FakeRunner()
        self.manager = BrowserLoginSessionManager(runner=self.runner)

    def test_profile_name_and_default_url(self) -> None:
        self.assertEqual(self.manager.profile_name('xiaohongshu'), 'xiaohongshu-login-profile')
        self.assertIn('douyin.com', self.manager.default_login_url('douyin'))

    def test_launch_login_browser_returns_session_info(self) -> None:
        result = self.manager.launch_login_browser('douyin')

        self.assertEqual(result['status'], 'ready')
        self.assertEqual(result['platform'], 'douyin')
        self.assertEqual(result['port'], 9229)
        self.assertEqual(self.runner.browser_launched['profile_name'], 'douyin-login-profile')
        self.assertIn('douyin.com', result['page_url'])
        self.assertEqual(self.runner.last_snapshot_call['scroll_mode'], 'none')

    def test_launch_login_browser_reuses_existing_session(self) -> None:
        first = self.manager.launch_login_browser('xiaohongshu')
        second = self.manager.launch_login_browser('xiaohongshu')

        self.assertEqual(first['port'], 9229)
        self.assertEqual(second['port'], 9229)
        self.assertEqual(self.runner.launch_count, 1)
        self.assertTrue(second.get('reused'))
        self.assertEqual(self.runner.last_snapshot_call['target_url'], '')
        self.assertEqual(self.runner.last_snapshot_call['scroll_mode'], 'none')

    def test_check_login_builds_cookie_header_and_connection_input(self) -> None:
        self.manager.launch_login_browser('douyin')

        result = self.manager.check_login('douyin')
        connection = self.manager.build_connection_input('douyin', result)

        self.assertTrue(result['logged_in'])
        self.assertIn('sessionid=abc', result['cookie_header'])
        self.assertEqual(connection.platform, 'douyin')
        self.assertEqual(connection.auth_mode, 'browser_profile')
        self.assertEqual(connection.status, 'connected')
        self.assertIn('cookies', connection.session_payload)
        self.assertEqual(self.runner.last_snapshot_call['scroll_mode'], 'none')

    def test_snapshot_current_page_uses_existing_session(self) -> None:
        self.manager.launch_login_browser('xiaohongshu')

        result = self.manager.snapshot_current_page('xiaohongshu', desired_item_count=30)

        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['platform'], 'xiaohongshu')
        self.assertEqual(result['browser'], 'chrome')
        self.assertEqual(self.runner.last_snapshot_call['target_url'], '')
        self.assertEqual(self.runner.last_snapshot_call['desired_item_count'], 30)

    def test_snapshot_current_page_returns_not_started_when_session_process_is_gone(self) -> None:
        self.manager.launch_login_browser('xiaohongshu')
        self.manager._sessions['xiaohongshu']['process'] = types.SimpleNamespace(poll=lambda: 0)

        result = self.manager.snapshot_current_page('xiaohongshu')

        self.assertEqual(result['status'], 'not_started')
        self.assertFalse(self.manager._sessions.get('xiaohongshu'))

    def test_open_target_page_navigates_existing_session(self) -> None:
        self.manager.launch_login_browser('xiaohongshu')

        result = self.manager.open_target_page('xiaohongshu', 'https://www.xiaohongshu.com/user/profile/64398e2a000000000d019578?tab=fav&subTab=note', desired_item_count=40)

        self.assertEqual(result['status'], 'ok')
        self.assertIn('tab=fav&subTab=note', result['url'])
        self.assertIn('tab=fav&subTab=note', self.runner.last_snapshot_call['target_url'])
        self.assertEqual(self.runner.last_snapshot_call['desired_item_count'], 40)

    def test_extract_account_name_prefers_profile_link_text(self) -> None:
        snapshot = self.runner._invoke_snapshot_helper(9229, '', 30)

        account_name = self.manager._extract_account_name('xiaohongshu', snapshot)
        profile_url = self.manager.infer_profile_url('xiaohongshu', snapshot)

        self.assertEqual(account_name, 'Mina的书桌')
        self.assertEqual(profile_url, 'https://www.xiaohongshu.com/user/profile/64398e2a000000000d019578')

    def test_extract_account_name_prefers_page_title_on_favorites_page(self) -> None:
        snapshot = {
            'title': '没错是Icarus😀 - 小红书',
            'url': 'https://www.xiaohongshu.com/user/profile/64398e2a000000000d019578?tab=fav&subTab=note',
            'text': '收藏内容',
            'visible_links': [
                {
                    'href': 'https://www.xiaohongshu.com/user/profile/6122d9250000000001009cb7',
                    'text': '太帅的',
                    'containerText': '太帅的',
                },
                {
                    'href': 'https://www.xiaohongshu.com/user/profile/64398e2a000000000d019578',
                    'text': '我',
                    'containerText': '我',
                },
            ],
        }

        account_name = self.manager._extract_account_name('xiaohongshu', snapshot)
        profile_url = self.manager.infer_profile_url('xiaohongshu', snapshot)

        self.assertEqual(account_name, '没错是Icarus😀')
        self.assertEqual(profile_url, 'https://www.xiaohongshu.com/user/profile/64398e2a000000000d019578?tab=fav&subTab=note')

    def test_shutdown_closes_running_session(self) -> None:
        self.manager.launch_login_browser('douyin')
        self.manager.shutdown('douyin')

        self.assertTrue(self.runner.shutdown_called)


if __name__ == '__main__':
    unittest.main()
