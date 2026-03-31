"""浏览器登录会话管理。"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin

from packages.automation.browser_runner import BrowserProfile
from packages.automation.local_cdp_runner import LocalCdpBrowserRunner
from packages.core.models import SourceConnectionInput, utc_now_iso


class BrowserLoginSessionManager:
    """负责平台登录浏览器的启动、检测和连接入参构建。"""

    LOGIN_URLS = {
        'xiaohongshu': 'https://www.xiaohongshu.com/explore',
        'douyin': 'https://www.douyin.com/user/self',
        'bilibili': 'https://www.bilibili.com/',
    }
    DETECT_URLS = {
        'xiaohongshu': 'https://www.xiaohongshu.com/explore',
        'douyin': 'https://www.douyin.com/user/self',
        'bilibili': 'https://www.bilibili.com/',
    }
    COOKIE_HINTS = {
        'xiaohongshu': ('a1', 'web_session', 'webId'),
        'douyin': ('sessionid', 'sessionid_ss', 'sid_guard', 'ttwid'),
        'bilibili': ('SESSDATA', 'bili_jct', 'DedeUserID'),
    }
    ACCOUNT_HINTS = {
        'xiaohongshu': '小红书用户',
        'douyin': '抖音用户',
        'bilibili': 'B站用户',
    }

    def __init__(self, runner: Optional[LocalCdpBrowserRunner] = None) -> None:
        self.runner = runner or LocalCdpBrowserRunner()
        self._sessions: Dict[str, Dict[str, Any]] = {}

    def profile_name(self, platform: str) -> str:
        """返回平台默认登录 profile 名称。"""
        return f'{platform}-login-profile'

    def default_login_url(self, platform: str) -> str:
        """返回平台默认登录入口。"""
        return self.LOGIN_URLS.get(platform, 'about:blank')

    def build_profile(self, platform: str, browser: str = 'chrome') -> BrowserProfile:
        """构造平台专用 profile。"""
        profile_name = self.profile_name(platform)
        profile_path = str(self.runner.profiles_dir / profile_name)
        return BrowserProfile(
            profile_name=profile_name,
            profile_path=profile_path,
            browser=browser,
            headless=False,
            metadata={'platform': platform},
        )

    def _active_session(self, platform: str) -> Optional[Dict[str, Any]]:
        """返回仍然活着的会话，避免重复拉起浏览器。"""
        session = self._sessions.get(platform)
        if not session:
            return None
        process = session.get('process')
        if process is None:
            return None
        poll = getattr(process, 'poll', None)
        if callable(poll) and poll() is None:
            return session
        self._sessions.pop(platform, None)
        return None

    def launch_login_browser(self, platform: str, browser: str = 'chrome') -> Dict[str, Any]:
        """启动平台登录浏览器，并导航到登录页。"""
        login_url = self.default_login_url(platform)
        active_session = self._active_session(platform)
        if active_session and str(active_session.get('browser', '') or browser) == browser:
            snapshot = self.runner._invoke_snapshot_helper(int(active_session['port']), '', 30, scroll_mode='none')
            profile = active_session['profile']
            return {
                'status': 'ready',
                'platform': platform,
                'browser': browser,
                'port': int(active_session['port']),
                'profile': {
                    'status': 'ready',
                    'profile_name': profile.profile_name,
                    'profile_path': profile.profile_path,
                },
                'login_url': login_url,
                'page_title': str(snapshot.get('title', '') or ''),
                'page_url': str(snapshot.get('url', '') or login_url),
                'reused': True,
            }

        profile = self.build_profile(platform, browser=browser)
        ensure_result = self.runner.ensure_profile(profile)
        browser_path = self.runner._resolve_browser_executable(browser)
        if browser_path is None:
            return {
                'status': 'missing_browser',
                'platform': platform,
                'browser': browser,
                'profile': ensure_result,
                'error': f'找不到浏览器可执行文件: {browser}',
            }

        port = self.runner._allocate_port()
        process = self.runner._launch_browser(browser_path, profile, port, False)
        self.runner._wait_for_cdp(port, 30)
        snapshot = self.runner._invoke_snapshot_helper(port, login_url, 30, scroll_mode='none')
        self._sessions[platform] = {
            'process': process,
            'port': port,
            'profile': profile,
            'browser': browser,
            'browser_path': str(browser_path),
            'login_url': login_url,
        }
        return {
            'status': 'ready',
            'platform': platform,
            'browser': browser,
            'port': port,
            'profile': ensure_result,
            'login_url': login_url,
            'page_title': str(snapshot.get('title', '') or ''),
            'page_url': str(snapshot.get('url', '') or login_url),
            'reused': False,
        }

    def check_login(self, platform: str) -> Dict[str, Any]:
        """检测当前平台是否已经完成登录。"""
        session = self._active_session(platform)
        if not session:
            return {
                'status': 'not_started',
                'platform': platform,
                'logged_in': False,
                'error': '还没有启动该平台的登录浏览器。',
            }

        detect_url = self.DETECT_URLS.get(platform, session.get('login_url', 'about:blank'))
        snapshot = self.runner._invoke_snapshot_helper(session['port'], detect_url, 30, scroll_mode='none')
        cookies = snapshot.get('cookies') or []
        cookie_header = self.cookie_header(cookies)
        logged_in = self._is_logged_in(platform, snapshot, cookies)
        account_name = self._extract_account_name(platform, snapshot)
        profile_url = self.infer_profile_url(platform, snapshot)
        return {
            'status': 'connected' if logged_in else 'not_logged_in',
            'platform': platform,
            'logged_in': logged_in,
            'account_name': account_name,
            'profile_url': profile_url,
            'cookies': cookies,
            'cookie_header': cookie_header,
            'profile_name': session['profile'].profile_name,
            'profile_path': session['profile'].profile_path,
            'browser': session['browser'],
            'page_title': str(snapshot.get('title', '') or ''),
            'page_url': str(snapshot.get('url', detect_url) or detect_url),
            'page_text': str(snapshot.get('text', '') or ''),
            'raw_result': snapshot,
        }

    def build_connection_input(self, platform: str, check_result: Dict[str, Any]) -> SourceConnectionInput:
        """把登录检测结果转成来源连接输入。"""
        return SourceConnectionInput(
            platform=platform,
            account_name=str(check_result.get('account_name', '') or self.ACCOUNT_HINTS.get(platform, platform)),
            auth_mode='browser_profile',
            status='connected' if check_result.get('logged_in') else 'pending',
            session_payload={
                'cookies': check_result.get('cookies', []),
                'cookie_header': check_result.get('cookie_header', ''),
                'page_title': check_result.get('page_title', ''),
                'page_url': check_result.get('page_url', ''),
                'platform': platform,
                'profile_url': check_result.get('profile_url', ''),
                'checked_at': utc_now_iso(),
            },
            profile_path=str(check_result.get('profile_path', '') or ''),
            last_checked_at=utc_now_iso(),
        )

    def snapshot_current_page(self, platform: str, timeout_seconds: int = 30, scroll_mode: str = 'auto', desired_item_count: int = 0) -> Dict[str, Any]:
        """读取当前登录浏览器里正在显示的页面。"""
        session = self._active_session(platform)
        if not session:
            return {
                'status': 'not_started',
                'platform': platform,
                'error': '还没有启动该平台的登录浏览器。',
            }

        snapshot = self.runner._invoke_snapshot_helper(session['port'], '', timeout_seconds, scroll_mode=scroll_mode, desired_item_count=desired_item_count)
        return self._decorate_snapshot(platform, snapshot)

    def open_target_page(self, platform: str, target_url: str, timeout_seconds: int = 30, scroll_mode: str = 'auto', desired_item_count: int = 0) -> Dict[str, Any]:
        """在当前登录浏览器里打开指定页面并返回快照。"""
        session = self._active_session(platform)
        if not session:
            return {
                'status': 'not_started',
                'platform': platform,
                'error': '还没有启动该平台的登录浏览器。',
            }
        snapshot = self.runner._invoke_snapshot_helper(session['port'], target_url, timeout_seconds, scroll_mode=scroll_mode, desired_item_count=desired_item_count)
        return self._decorate_snapshot(platform, snapshot)

    def infer_profile_url(self, platform: str, snapshot: Dict[str, Any]) -> str:
        """从页面里尽量猜出当前账号的个人主页地址。"""
        if platform != 'xiaohongshu':
            return ''
        current_url = str(snapshot.get('url', '') or '').strip()
        if '/user/profile/' in current_url:
            return current_url
        visible_links = snapshot.get('visible_links') or []
        for item in visible_links:
            if not isinstance(item, dict):
                continue
            href = str(item.get('href', '') or '').strip()
            if '/user/profile/' in href:
                return href
        html = str(snapshot.get('html', '') or '')
        match = re.search(r'https://www\.xiaohongshu\.com/user/profile/[A-Za-z0-9]+', html)
        if match:
            return match.group(0)
        match = re.search(r'href=["\'](/user/profile/[A-Za-z0-9]+)["\']', html)
        if match:
            return urljoin('https://www.xiaohongshu.com', match.group(1))
        return ''

    def shutdown(self, platform: str) -> None:
        """关闭平台登录浏览器。"""
        session = self._sessions.pop(platform, None)
        if not session:
            return
        self.runner._shutdown_process(session.get('process'), [])

    def cookie_header(self, cookies: List[Dict[str, Any]]) -> str:
        """把 cookie 列表转成请求头字符串。"""
        parts = []
        for item in cookies:
            name = str(item.get('name', '') or '').strip()
            value = str(item.get('value', '') or '')
            if name:
                parts.append(f'{name}={value}')
        return '; '.join(parts)

    def _decorate_snapshot(self, platform: str, snapshot: Dict[str, Any]) -> Dict[str, Any]:
        """给快照补齐平台和会话信息。"""
        session = self._sessions.get(platform, {})
        snapshot['platform'] = platform
        if session:
            snapshot['profile_name'] = session['profile'].profile_name
            snapshot['profile_path'] = session['profile'].profile_path
            snapshot['browser'] = session['browser']
        return snapshot

    def _is_logged_in(self, platform: str, snapshot: Dict[str, Any], cookies: List[Dict[str, Any]]) -> bool:
        """根据页面和 Cookie 做轻量登录判断。"""
        cookie_names = {str(item.get('name', '') or '') for item in cookies}
        hints = set(self.COOKIE_HINTS.get(platform, ()))
        if hints & cookie_names:
            return True

        text = str(snapshot.get('text', '') or '')
        title = str(snapshot.get('title', '') or '')
        combined = f'{title}\n{text}'
        negative_markers = ('登录', '扫码登录', '立即登录')
        if any(marker in combined for marker in negative_markers):
            return False
        positive_markers = {
            'xiaohongshu': ('发现', '收藏', '专辑'),
            'douyin': ('收藏', '合集', '作品'),
            'bilibili': ('收藏夹', '历史记录', '消息'),
        }
        return any(marker in combined for marker in positive_markers.get(platform, ()))

    def _extract_account_name(self, platform: str, snapshot: Dict[str, Any]) -> str:
        """尽量从当前页面中拿到更接近真实账号名的文字。"""
        title = str(snapshot.get('title', '') or '').strip()
        if platform == 'xiaohongshu':
            clean_title = re.sub(r'\s*-\s*小红书$', '', title).strip()
            if '的收藏' in clean_title:
                return clean_title.split('的收藏', 1)[0].strip()[:80] or self.ACCOUNT_HINTS.get(platform, platform)
            if clean_title and clean_title not in {'首页', '发现', '小红书'}:
                return clean_title[:80]
            visible_links = snapshot.get('visible_links') or []
            for item in visible_links:
                if not isinstance(item, dict):
                    continue
                href = str(item.get('href', '') or '')
                text = str(item.get('text', '') or '').strip()
                if '/user/profile/' in href and text and text not in {'首页', '发现', '小红书', '我'}:
                    return text[:80]

        if title and title not in {'首页', '发现', '抖音', '小红书'}:
            return title[:80]
        return self.ACCOUNT_HINTS.get(platform, platform)




