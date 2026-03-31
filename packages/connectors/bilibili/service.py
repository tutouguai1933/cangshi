"""B 站服务层。

这个文件负责：
1. 生成扫码登录二维码链接
2. 轮询二维码状态
3. 获取当前用户信息
4. 获取收藏夹列表
5. 获取收藏夹视频列表
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from http.cookies import SimpleCookie
from typing import Any, Dict, Mapping, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen


class BilibiliAPIError(RuntimeError):
    """B 站接口返回错误时抛出的异常。"""


@dataclass(frozen=True)
class BilibiliCookieBundle:
    """把 Cookie 字符串整理成结构化结果。"""

    sessdata: str = ''
    bili_jct: str = ''
    dedeuserid: str = ''

    @property
    def header_value(self) -> str:
        parts = []
        if self.sessdata:
            parts.append(f'SESSDATA={self.sessdata}')
        if self.bili_jct:
            parts.append(f'bili_jct={self.bili_jct}')
        if self.dedeuserid:
            parts.append(f'DedeUserID={self.dedeuserid}')
        return '; '.join(parts)


class BilibiliService:
    """B 站最小服务封装。"""

    BASE_URL = 'https://api.bilibili.com'
    PASSPORT_URL = 'https://passport.bilibili.com'
    DEFAULT_HEADERS = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
        'Referer': 'https://www.bilibili.com/',
        'Origin': 'https://www.bilibili.com',
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
    }
    QR_STATUS_MAP = {
        86101: ('waiting', '等待扫码'),
        86090: ('scanned', '已扫码，等待确认'),
        0: ('confirmed', '登录成功'),
        86038: ('expired', '二维码已过期'),
    }

    def __init__(
        self,
        cookies: str | Mapping[str, str] | None = None,
        *,
        timeout: float = 15.0,
        opener=None,
    ) -> None:
        self._cookies = self._normalize_cookies(cookies)
        self.timeout = timeout
        self._opener = opener or urlopen

    @staticmethod
    def _normalize_cookies(cookies: str | Mapping[str, str] | None) -> BilibiliCookieBundle:
        """把字符串、字典或空值统一成 Cookie 结构。"""
        if cookies is None:
            return BilibiliCookieBundle()
        if isinstance(cookies, str):
            jar = SimpleCookie()
            jar.load(cookies or '')
            return BilibiliCookieBundle(
                sessdata=jar.get('SESSDATA').value if jar.get('SESSDATA') else '',
                bili_jct=jar.get('bili_jct').value if jar.get('bili_jct') else '',
                dedeuserid=jar.get('DedeUserID').value if jar.get('DedeUserID') else '',
            )
        return BilibiliCookieBundle(
            sessdata=str(cookies.get('SESSDATA', '') or ''),
            bili_jct=str(cookies.get('bili_jct', '') or ''),
            dedeuserid=str(cookies.get('DedeUserID', '') or ''),
        )

    @staticmethod
    def _parse_response_json(body: bytes, url: str) -> Dict[str, Any]:
        """把接口返回内容转成 JSON 字典。"""
        try:
            payload = json.loads(body.decode('utf-8'))
        except Exception as exc:  # noqa: BLE001
            raise BilibiliAPIError(f'接口返回不是 JSON: {url}') from exc
        if not isinstance(payload, dict):
            raise BilibiliAPIError(f'接口返回格式不正确: {url}')
        return payload

    @staticmethod
    def _extract_set_cookies(headers) -> Dict[str, str]:
        """从响应头里提取 Set-Cookie。"""
        result: Dict[str, str] = {}
        if headers is None:
            return result
        if hasattr(headers, 'get_all'):
            raw_values = headers.get_all('Set-Cookie') or []
        else:
            raw = headers.get('Set-Cookie') if hasattr(headers, 'get') else None
            raw_values = [raw] if raw else []
        for raw_value in raw_values:
            jar = SimpleCookie()
            jar.load(raw_value)
            for key, item in jar.items():
                result[key] = item.value
        return result

    @staticmethod
    def _merge_query_cookies(url: str, cookies: Dict[str, str]) -> Dict[str, str]:
        """把登录成功后 URL 中带回的 Cookie 补进去。"""
        query = parse_qs(urlparse(url).query)
        for key in ('SESSDATA', 'bili_jct', 'DedeUserID'):
            values = query.get(key)
            if values:
                cookies[key] = values[0]
        return cookies

    def _request_json(
        self,
        method: str,
        url: str,
        *,
        params: Optional[Mapping[str, Any]] = None,
        data: Optional[Mapping[str, Any]] = None,
        extra_headers: Optional[Mapping[str, str]] = None,
        use_cookies: bool = True,
    ) -> tuple[Dict[str, Any], str, Dict[str, str], int]:
        """发起 HTTP 请求并统一返回 JSON。"""
        if params:
            query = urlencode([(key, value) for key, value in params.items() if value is not None])
            if query:
                url = f'{url}?{query}'

        headers = dict(self.DEFAULT_HEADERS)
        if extra_headers:
            headers.update({key: str(value) for key, value in extra_headers.items() if value is not None})
        if use_cookies and self._cookies.header_value:
            headers['Cookie'] = self._cookies.header_value

        body = None
        if data is not None:
            headers['Content-Type'] = 'application/json; charset=utf-8'
            body = json.dumps(data, ensure_ascii=False).encode('utf-8')

        request = Request(url, data=body, headers=headers, method=method)
        try:
            with self._opener(request, timeout=self.timeout) as response:
                status = int(getattr(response, 'status', response.getcode()))
                raw_body = response.read()
                payload = self._parse_response_json(raw_body, url)
                set_cookies = self._extract_set_cookies(getattr(response, 'headers', None))
                get_url = getattr(response, 'geturl', None)
                final_url = get_url() if callable(get_url) else url
                return payload, final_url, set_cookies, status
        except HTTPError as exc:
            raw_body = exc.read() if hasattr(exc, 'read') else b''
            message = raw_body.decode('utf-8', errors='replace') if raw_body else exc.reason
            raise BilibiliAPIError(f'HTTP 错误 {exc.code}: {message}') from exc
        except URLError as exc:
            raise BilibiliAPIError(f'请求失败: {exc.reason}') from exc

    def generate_login_qrcode(self) -> Dict[str, Any]:
        """生成扫码登录链接。"""
        payload, _, _, _ = self._request_json(
            'GET',
            f'{self.PASSPORT_URL}/x/passport-login/web/qrcode/generate',
            use_cookies=False,
        )
        if payload.get('code') != 0:
            raise BilibiliAPIError(f"生成二维码失败: {payload.get('message', 'unknown')}")
        data = payload.get('data') or {}
        return {
            'qrcode_key': data.get('qrcode_key', ''),
            'qrcode_url': data.get('url', ''),
            'refresh_token': data.get('refresh_token', ''),
            'expires_in': data.get('expires_in', 0),
        }

    def poll_qrcode_status(self, qrcode_key: str) -> Dict[str, Any]:
        """轮询扫码状态。"""
        payload, final_url, set_cookies, _ = self._request_json(
            'GET',
            f'{self.PASSPORT_URL}/x/passport-login/web/qrcode/poll',
            params={'qrcode_key': qrcode_key},
            use_cookies=False,
        )
        if payload.get('code') != 0:
            raise BilibiliAPIError(f"轮询二维码失败: {payload.get('message', 'unknown')}")
        data = payload.get('data') or {}
        inner_code = data.get('code')
        status, message = self.QR_STATUS_MAP.get(inner_code, ('unknown', data.get('message', '未知状态')))
        result = {
            'status': status,
            'message': message,
            'code': inner_code,
            'qrcode_key': qrcode_key,
        }
        if status == 'confirmed':
            cookies = self._merge_query_cookies(final_url, set_cookies)
            result['cookies'] = cookies
            result['refresh_token'] = data.get('refresh_token', '')
            result['login_url'] = data.get('url', final_url)
        return result

    def get_current_user_info(self) -> Dict[str, Any]:
        """获取当前登录用户信息。"""
        payload, _, _, _ = self._request_json('GET', f'{self.BASE_URL}/x/web-interface/nav')
        if payload.get('code') != 0:
            raise BilibiliAPIError(f"获取用户信息失败: {payload.get('message', 'unknown')}")
        return payload.get('data') or {}

    def get_favorite_folders(self, mid: int | str | None = None) -> list[Dict[str, Any]]:
        """获取收藏夹列表。"""
        resolved_mid = mid if mid is not None else self._cookies.dedeuserid
        if not resolved_mid:
            raise BilibiliAPIError('缺少用户 ID，无法获取收藏夹列表')
        payload, _, _, _ = self._request_json(
            'GET',
            f'{self.BASE_URL}/x/v3/fav/folder/created/list-all',
            params={'up_mid': resolved_mid},
        )
        if payload.get('code') != 0:
            raise BilibiliAPIError(f"获取收藏夹失败: {payload.get('message', 'unknown')}")
        folders = payload.get('data', {}).get('list') or []
        return [self._normalize_folder(item) for item in folders if isinstance(item, dict)]

    def get_favorite_content(self, media_id: int | str, pn: int = 1, ps: int = 20) -> Dict[str, Any]:
        """获取收藏夹某一页的视频列表。"""
        payload, _, _, _ = self._request_json(
            'GET',
            f'{self.BASE_URL}/x/v3/fav/resource/list',
            params={
                'media_id': media_id,
                'pn': pn,
                'ps': min(max(ps, 1), 20),
                'platform': 'web',
            },
        )
        if payload.get('code') != 0:
            raise BilibiliAPIError(f"获取收藏夹内容失败: {payload.get('message', 'unknown')}")
        data = payload.get('data') or {}
        medias = data.get('medias') or []
        return {
            'info': data.get('info') or {},
            'medias': [self._normalize_media(item) for item in medias if isinstance(item, dict)],
            'has_more': bool(data.get('has_more', False)),
        }

    def get_all_favorite_videos(self, media_id: int | str) -> list[Dict[str, Any]]:
        """获取收藏夹全部视频。"""
        all_items: list[Dict[str, Any]] = []
        page = 1
        while True:
            batch = self.get_favorite_content(media_id, pn=page, ps=20)
            all_items.extend(batch['medias'])
            if not batch.get('has_more'):
                break
            page += 1
            if page > 200:
                break
        return all_items

    def get_video_view(self, bvid: str) -> Dict[str, Any]:
        """????????????"""
        payload, _, _, _ = self._request_json(
            'GET',
            f'{self.BASE_URL}/x/web-interface/view',
            params={'bvid': bvid},
        )
        if payload.get('code') != 0:
            raise BilibiliAPIError(f"????????: {payload.get('message', 'unknown')}")
        return payload.get('data') or {}

    def get_video_subtitle_text(self, bvid: str) -> Dict[str, Any]:
        """???????????????????"""
        view_data = self.get_video_view(bvid)
        pages = view_data.get('pages') or []
        if not pages:
            return {'transcript_text': '', 'provider': '', 'model_name': '', 'language_code': '', 'raw_payload': {'reason': 'missing_pages'}}
        cid = pages[0].get('cid')
        if not cid:
            return {'transcript_text': '', 'provider': '', 'model_name': '', 'language_code': '', 'raw_payload': {'reason': 'missing_cid'}}
        payload, _, _, _ = self._request_json(
            'GET',
            f'{self.BASE_URL}/x/player/v2',
            params={'bvid': bvid, 'cid': cid},
        )
        if payload.get('code') != 0:
            raise BilibiliAPIError(f"??????????: {payload.get('message', 'unknown')}")
        subtitle_data = ((payload.get('data') or {}).get('subtitle') or {})
        subtitles = subtitle_data.get('subtitles') or []
        if not subtitles:
            return {'transcript_text': '', 'provider': '', 'model_name': '', 'language_code': '', 'raw_payload': {'reason': 'missing_subtitles', 'cid': cid}}
        selected = subtitles[0]
        subtitle_url = str(selected.get('subtitle_url') or selected.get('url') or selected.get('body_url') or '').strip()
        if subtitle_url.startswith('//'):
            subtitle_url = f'https:{subtitle_url}'
        if not subtitle_url:
            return {'transcript_text': '', 'provider': '', 'model_name': '', 'language_code': '', 'raw_payload': {'reason': 'missing_subtitle_url', 'cid': cid}}
        subtitle_payload, _, _, _ = self._request_json('GET', subtitle_url, use_cookies=False)
        body = subtitle_payload.get('body') or []
        lines = [str(item.get('content') or '').strip() for item in body if isinstance(item, dict) and str(item.get('content') or '').strip()]
        transcript_text = '\n'.join(lines).strip()
        return {
            'transcript_text': transcript_text,
            'provider': 'bilibili_subtitle',
            'model_name': 'subtitle_fallback',
            'language_code': str(selected.get('lan_doc') or selected.get('lan') or 'zh-CN'),
            'raw_payload': {
                'cid': cid,
                'subtitle_url': subtitle_url,
                'subtitle_count': len(subtitles),
            },
        }

    @staticmethod
    def _normalize_folder(folder: Mapping[str, Any]) -> Dict[str, Any]:
        """把收藏夹记录压成更稳定的统一结构。"""
        return {
            'media_id': folder.get('id'),
            'title': folder.get('title', ''),
            'media_count': int(folder.get('media_count') or 0),
            'is_default': BilibiliService._looks_like_default_folder(folder),
            'raw': dict(folder),
        }

    @staticmethod
    def _normalize_media(media: Mapping[str, Any]) -> Dict[str, Any]:
        """把视频记录压成更稳定的统一结构。"""
        upper = media.get('upper') or {}
        bvid = media.get('bvid') or media.get('bv_id') or ''
        title = str(media.get('title') or bvid or '').strip()
        intro = str(media.get('intro') or media.get('desc') or '').strip()
        return {
            'bvid': bvid,
            'title': title,
            'url': f'https://www.bilibili.com/video/{bvid}' if bvid else '',
            'author': str(upper.get('name') or ''),
            'author_mid': upper.get('mid') or '',
            'summary': intro,
            'content_text': intro,
            'saved_at': str(media.get('fav_time') or media.get('mtime') or ''),
            'published_at': str(media.get('pubtime') or ''),
            'cover': str(media.get('cover') or ''),
            'media_id': media.get('id') or media.get('avid') or '',
            'duration': media.get('duration') or 0,
            'raw': dict(media),
        }

    @staticmethod
    def _looks_like_default_folder(folder: Mapping[str, Any]) -> bool:
        """尽量识别默认收藏夹。"""
        for key in ('is_default', 'default', 'isDefault'):
            if key in folder:
                return bool(folder.get(key))
        if folder.get('type') == 1 or folder.get('fav_state') == 1 or folder.get('attr') == 1:
            return True
        return str(folder.get('title', '')).strip() == '默认收藏夹'


__all__ = ['BilibiliAPIError', 'BilibiliService', 'BilibiliCookieBundle']