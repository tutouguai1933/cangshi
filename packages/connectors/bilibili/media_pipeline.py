"""B 站媒体处理流程，负责下载音频并兜底读取字幕。"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any, Mapping

from packages.connectors.bilibili.service import BilibiliService


class YtDlpAudioDownloader:
    """使用 yt-dlp 和 ffmpeg 下载 B 站音频。"""

    def __init__(self, executable: str = '', ffmpeg_executable: str = '', preview_seconds: int = 60) -> None:
        self._executable = executable or shutil.which('yt-dlp') or ''
        self._ffmpeg_executable = ffmpeg_executable or shutil.which('ffmpeg') or ''
        self._preview_seconds = max(int(preview_seconds or 0), 0)

    def download(self, video_url: str, target_dir: Path, title: str, preview_seconds: int | None = None) -> dict[str, Any]:
        """下载音频文件并返回本地路径。"""
        if not self._executable:
            raise RuntimeError('未找到 yt-dlp，请先确认工具已安装。')
        if not self._ffmpeg_executable:
            raise RuntimeError('未找到 ffmpeg，请先确认工具已安装。')
        target_dir.mkdir(parents=True, exist_ok=True)
        output_template = str(target_dir / 'audio.%(ext)s')
        active_preview_seconds = self._preview_seconds if preview_seconds is None else max(int(preview_seconds or 0), 0)
        command = [
            self._executable,
            '--no-progress',
            '--no-warnings',
            '--extract-audio',
            '--audio-format',
            'mp3',
            '--ffmpeg-location',
            str(Path(self._ffmpeg_executable).parent),
        ]
        if active_preview_seconds > 0:
            command.extend(['--download-sections', f'*0-{active_preview_seconds}'])
        command.extend(
            [
                '--output',
                output_template,
                '--print',
                'after_move:filepath',
                video_url,
            ]
        )
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            check=False,
        )
        if result.returncode != 0:
            message = result.stderr.strip() or result.stdout.strip() or 'yt-dlp 下载失败。'
            raise RuntimeError(message)
        audio_path = ''
        for line in result.stdout.splitlines():
            candidate = line.strip()
            if candidate and Path(candidate).exists():
                audio_path = candidate
                break
        if not audio_path:
            files = sorted(target_dir.glob('audio.*'))
            if not files:
                raise RuntimeError('下载命令已结束，但没有找到音频文件。')
            audio_path = str(files[0])
        return {
            'audio_path': audio_path,
            'duration_seconds': active_preview_seconds,
            'raw_payload': {
                'stdout': result.stdout.strip(),
                'stderr': result.stderr.strip(),
                'title': title,
                'preview_seconds': active_preview_seconds,
            },
        }


class BilibiliSubtitleProvider:
    """读取 B 站公开视频字幕。"""

    def fetch(self, *, video_url: str, bvid: str, cookies: Mapping[str, str] | None) -> dict[str, Any]:
        """尽量从 B 站接口拿到字幕文本。"""
        if not bvid:
            return {'transcript_text': '', 'provider': '', 'model_name': '', 'language_code': '', 'raw_payload': {}}
        service = BilibiliService(cookies or {})
        subtitle = service.get_video_subtitle_text(bvid)
        return {
            'transcript_text': subtitle.get('transcript_text', ''),
            'provider': subtitle.get('provider', ''),
            'model_name': subtitle.get('model_name', ''),
            'language_code': subtitle.get('language_code', ''),
            'raw_payload': subtitle.get('raw_payload', {}),
        }


class BilibiliMediaPipeline:
    """统一处理 B 站视频的字幕和音频资产。"""

    def __init__(self, processed_dir: Path, downloader=None, subtitle_provider=None, preview_seconds: int = 60) -> None:
        self._processed_dir = Path(processed_dir)
        self._preview_seconds = max(int(preview_seconds or 0), 0)
        self._downloader = downloader or YtDlpAudioDownloader(preview_seconds=self._preview_seconds)
        self._subtitle_provider = subtitle_provider or BilibiliSubtitleProvider()

    def process(self, *, item_id: int, video_url: str, bvid: str, title: str, cookies: Mapping[str, str] | None) -> dict[str, Any]:
        """优先拿字幕文本，下载音频作为补充而不是强制前置。"""
        target_dir = self._processed_dir / 'bilibili_audio' / f'item-{item_id}'
        subtitle_result = self._subtitle_provider.fetch(video_url=video_url, bvid=bvid, cookies=cookies)
        transcript_text = str(subtitle_result.get('transcript_text', '') or '').strip()
        download_result: dict[str, Any] = {}
        download_error = ''
        try:
            download_result = self._downloader.download(
                video_url=video_url,
                target_dir=target_dir,
                title=title,
                preview_seconds=self._preview_seconds,
            )
        except Exception as exc:  # noqa: BLE001
            if transcript_text:
                download_error = str(exc)
            else:
                raise
        return {
            'status': 'transcript_ready' if transcript_text else 'audio_ready',
            'audio_path': str(download_result.get('audio_path', '') or ''),
            'duration_seconds': int(download_result.get('duration_seconds', 0) or 0),
            'transcript_text': transcript_text,
            'language_code': str(subtitle_result.get('language_code', '') or ''),
            'provider': str(subtitle_result.get('provider', '') or ''),
            'model_name': str(subtitle_result.get('model_name', '') or ''),
            'raw_payload': {
                'download': download_result.get('raw_payload', {}),
                'download_error': download_error,
                'subtitle': subtitle_result.get('raw_payload', {}),
                'preview_seconds': self._preview_seconds,
            },
        }
