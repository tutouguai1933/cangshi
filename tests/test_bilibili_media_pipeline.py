from __future__ import annotations

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from packages.connectors.bilibili.media_pipeline import BilibiliMediaPipeline, YtDlpAudioDownloader


class _FakeDownloader:
    def __init__(self) -> None:
        self.preview_seconds_seen = None

    def download(self, video_url: str, target_dir: Path, title: str, preview_seconds: int | None = None) -> dict:
        self.preview_seconds_seen = preview_seconds
        target_dir.mkdir(parents=True, exist_ok=True)
        audio_path = target_dir / 'audio.mp3'
        audio_path.write_bytes(b'fake-audio')
        return {
            'audio_path': str(audio_path),
            'duration_seconds': int(preview_seconds or 0),
            'raw_payload': {'video_url': video_url, 'title': title, 'preview_seconds': preview_seconds},
        }


class _FailingDownloader:
    def download(self, video_url: str, target_dir: Path, title: str, preview_seconds: int | None = None) -> dict:
        raise RuntimeError('缺少下载工具')


class _FakeSubtitleProvider:
    def fetch(self, *, video_url: str, bvid: str, cookies) -> dict:
        return {
            'transcript_text': '这是字幕文本。第二句。',
            'language_code': 'zh-CN',
            'provider': 'bilibili_subtitle',
            'model_name': 'subtitle_fallback',
            'raw_payload': {'bvid': bvid, 'video_url': video_url},
        }


class _EmptySubtitleProvider:
    def fetch(self, *, video_url: str, bvid: str, cookies) -> dict:
        return {
            'transcript_text': '',
            'language_code': '',
            'provider': '',
            'model_name': '',
            'raw_payload': {'bvid': bvid, 'video_url': video_url},
        }


class BilibiliMediaPipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.output_dir = Path('tests') / f'media-pipeline-{uuid4().hex}'

    def tearDown(self) -> None:
        if self.output_dir.exists():
            for child in sorted(self.output_dir.rglob('*'), reverse=True):
                if child.is_file():
                    child.unlink()
                elif child.is_dir():
                    child.rmdir()
            self.output_dir.rmdir()

    def test_process_downloads_audio_and_prefers_subtitle_text(self) -> None:
        downloader = _FakeDownloader()
        pipeline = BilibiliMediaPipeline(
            processed_dir=self.output_dir,
            downloader=downloader,
            subtitle_provider=_FakeSubtitleProvider(),
            preview_seconds=60,
        )

        result = pipeline.process(
            item_id=1,
            video_url='https://www.bilibili.com/video/BV1test123',
            bvid='BV1test123',
            title='测试标题',
            cookies={'SESSDATA': 'test'},
        )

        self.assertEqual(result['status'], 'transcript_ready')
        self.assertEqual(result['provider'], 'bilibili_subtitle')
        self.assertIn('字幕文本', result['transcript_text'])
        self.assertTrue(Path(result['audio_path']).exists())
        self.assertEqual(downloader.preview_seconds_seen, 60)
        self.assertEqual(result['duration_seconds'], 60)
        self.assertEqual(result['raw_payload']['preview_seconds'], 60)

    def test_process_keeps_transcript_when_download_tool_missing(self) -> None:
        pipeline = BilibiliMediaPipeline(
            processed_dir=self.output_dir,
            downloader=_FailingDownloader(),
            subtitle_provider=_FakeSubtitleProvider(),
            preview_seconds=60,
        )

        result = pipeline.process(
            item_id=2,
            video_url='https://www.bilibili.com/video/BV1test456',
            bvid='BV1test456',
            title='只有字幕',
            cookies={'SESSDATA': 'test'},
        )

        self.assertEqual(result['status'], 'transcript_ready')
        self.assertEqual(result['audio_path'], '')
        self.assertIn('缺少下载工具', result['raw_payload']['download_error'])
        self.assertIn('字幕文本', result['transcript_text'])
        self.assertEqual(result['raw_payload']['preview_seconds'], 60)

    def test_process_raises_when_no_subtitle_and_download_fails(self) -> None:
        pipeline = BilibiliMediaPipeline(
            processed_dir=self.output_dir,
            downloader=_FailingDownloader(),
            subtitle_provider=_EmptySubtitleProvider(),
            preview_seconds=60,
        )

        with self.assertRaisesRegex(RuntimeError, '缺少下载工具'):
            pipeline.process(
                item_id=3,
                video_url='https://www.bilibili.com/video/BV1test789',
                bvid='BV1test789',
                title='必须下载音频',
                cookies={'SESSDATA': 'test'},
            )


class YtDlpAudioDownloaderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.output_dir = Path('tests') / f'yt-dlp-audio-{uuid4().hex}'
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.audio_path = self.output_dir / 'audio.mp3'
        self.audio_path.write_bytes(b'fake-audio')

    def tearDown(self) -> None:
        if self.output_dir.exists():
            for child in sorted(self.output_dir.rglob('*'), reverse=True):
                if child.is_file():
                    child.unlink()
                elif child.is_dir():
                    child.rmdir()

    def test_download_limits_audio_to_preview_seconds(self) -> None:
        downloader = YtDlpAudioDownloader(executable='yt-dlp', ffmpeg_executable='ffmpeg', preview_seconds=60)
        fake_result = SimpleNamespace(returncode=0, stdout=str(self.audio_path), stderr='')

        with patch('packages.connectors.bilibili.media_pipeline.subprocess.run', return_value=fake_result) as run_mock:
            result = downloader.download('https://www.bilibili.com/video/BV1test123', self.output_dir, '测试标题')

        command = run_mock.call_args.args[0]
        self.assertIn('--download-sections', command)
        self.assertIn('*0-60', command)
        self.assertEqual(result['duration_seconds'], 60)
        self.assertEqual(result['raw_payload']['preview_seconds'], 60)


if __name__ == '__main__':
    unittest.main()
