"""本地 CDP 浏览器执行器。"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.error import URLError
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen

from packages.automation.browser_runner import (
    BrowserProfile,
    BrowserRunner,
    CollectedArtifact,
    CollectRequest,
    CollectResult,
)


class LocalCdpBrowserRunner(BrowserRunner):
    """使用本机 Chrome / Edge 和专用 profile 采集页面快照。"""

    def __init__(self, project_root: Optional[Path] = None) -> None:
        self.project_root = Path(project_root) if project_root else Path(__file__).resolve().parents[2]
        self.data_dir = self.project_root / 'data'
        self.raw_dir = self.data_dir / 'raw'
        self.processed_dir = self.data_dir / 'processed'
        self.profiles_dir = self.data_dir / 'profiles'
        self.helper_script = self.project_root / 'scripts' / 'automation' / 'Invoke-CdpSnapshot.ps1'
        self._profile_clone_name = 'chrome-default-clone'

    def healthcheck(self) -> Dict[str, Any]:
        browsers = {}
        for browser_name in ('chrome', 'edge'):
            browser_path = self._resolve_browser_executable(browser_name)
            browsers[browser_name] = {
                'available': browser_path is not None,
                'path': str(browser_path) if browser_path else '',
            }

        default_profile = self._canonical_profile_root(
            BrowserProfile(profile_name='default', profile_path=str(self.profiles_dir / 'default'))
        )
        default_exists = default_profile.exists()
        helper_exists = self.helper_script.exists()
        status = 'ok' if any(item['available'] for item in browsers.values()) and helper_exists else 'degraded'

        return {
            'status': status,
            'runner': 'local_cdp_runner',
            'project_root': str(self.project_root),
            'helper_script': str(self.helper_script),
            'helper_script_exists': helper_exists,
            'browsers': browsers,
            'default_profile_path': str(default_profile),
            'default_profile_exists': default_exists,
            'default_profile_name': self._profile_clone_name,
            'default_source_profile_path': self._default_source_profile_path('chrome'),
            'default_source_profile_name': 'Default',
        }

    def ensure_profile(self, profile: BrowserProfile) -> Dict[str, Any]:
        normalized_profile = self._normalize_profile(
            profile,
            CollectRequest(
                platform='profile',
                mode='setup',
                browser=profile.browser,
                headless=profile.headless,
            ),
        )
        target_root = self._canonical_profile_root(normalized_profile)
        source_root = self._resolve_source_root(normalized_profile)
        replace_existing = bool(profile.metadata.get('replace_existing', False))

        if not source_root.exists():
            return {
                'status': 'missing_source',
                'profile_name': profile.profile_name,
                'profile_path': str(target_root),
                'source_profile_path': str(source_root),
                'source_profile_name': normalized_profile.source_profile_name,
                'error': f'找不到源浏览器资料目录: {source_root}',
            }

        if target_root.exists() and not replace_existing:
            return {
                'status': 'ready',
                'profile_name': profile.profile_name,
                'profile_path': str(target_root),
                'source_profile_path': str(source_root),
                'source_profile_name': normalized_profile.source_profile_name,
                'message': 'profile 已存在，直接复用。',
            }

        logs: List[str] = []
        if target_root.exists() and replace_existing:
            shutil.rmtree(target_root, ignore_errors=True)
            logs.append(f'replaced_existing={target_root}')

        target_root.mkdir(parents=True, exist_ok=True)
        copied, skipped, errors = self._copy_profile_tree(source_root, target_root, logs)
        marker_path = target_root / '.cangshi-profile.json'
        marker_path.write_text(
            json.dumps(
                {
                    'profile_name': profile.profile_name,
                    'profile_path': str(target_root),
                    'source_root': str(source_root),
                    'browser': normalized_profile.browser,
                    'source_profile_name': normalized_profile.source_profile_name,
                    'created_at': self._utc_now(),
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding='utf-8',
        )

        warnings = self._build_clone_warnings(logs)
        status = 'ready' if errors == 0 else 'partial'
        return {
            'status': status,
            'profile_name': profile.profile_name,
            'profile_path': str(target_root),
            'source_profile_path': str(source_root),
            'source_profile_name': normalized_profile.source_profile_name,
            'copied_entries': copied,
            'skipped_entries': skipped,
            'error_count': errors,
            'warnings': warnings,
            'logs': logs,
        }

    def collect(self, request: CollectRequest, profile: BrowserProfile) -> CollectResult:
        runner_logs = [
            f'platform={request.platform}',
            f'mode={request.mode}',
            f'url={request.target_url}',
            f'profile={profile.profile_name}',
        ]
        normalized_profile = self._normalize_profile(profile, request)
        ensure_result = self.ensure_profile(normalized_profile)
        runner_logs.append(f"profile_status={ensure_result.get('status', 'unknown')}")
        runner_logs.extend(self._as_string_list(ensure_result.get('logs', [])))

        browser_name = self._browser_name(request, normalized_profile)
        browser_path = self._resolve_browser_executable(browser_name)
        if browser_path is None:
            return CollectResult(
                status='missing_browser',
                error=f'找不到可执行浏览器: {browser_name}',
                logs=runner_logs,
                metadata={
                    'profile': ensure_result,
                    'browser_name': browser_name,
                },
            )

        port = self._allocate_port()
        browser_process = None
        snapshot_data: Dict[str, Any] = {}
        try:
            browser_process = self._launch_browser(browser_path, normalized_profile, port, request.headless or profile.headless)
            self._wait_for_cdp(port, timeout_seconds=30)
            snapshot_data = self._invoke_snapshot_helper(port, request.target_url, timeout_seconds=max(30, int(request.limit)))
        except Exception as exc:  # noqa: BLE001
            runner_logs.append(f'error={exc}')
            return CollectResult(
                status='error',
                error=str(exc),
                logs=runner_logs,
                metadata={
                    'profile': ensure_result,
                    'browser': str(browser_path),
                    'port': port,
                },
            )
        finally:
            self._shutdown_process(browser_process, runner_logs)

        artifact_root = self._build_artifact_root(normalized_profile, request)
        artifact_root.mkdir(parents=True, exist_ok=True)
        raw_root = self.raw_dir / 'automation' / artifact_root.name
        processed_root = self.processed_dir / 'automation' / artifact_root.name
        raw_root.mkdir(parents=True, exist_ok=True)
        processed_root.mkdir(parents=True, exist_ok=True)

        snapshot_path = raw_root / 'snapshot.json'
        snapshot_path.write_text(json.dumps(snapshot_data, ensure_ascii=False, indent=2), encoding='utf-8')
        html_path = raw_root / 'page.html'
        html_path.write_text(str(snapshot_data.get('html', '')), encoding='utf-8')
        text_path = raw_root / 'page.txt'
        text_path.write_text(str(snapshot_data.get('text', '')), encoding='utf-8')
        summary_path = processed_root / 'summary.json'
        summary = {
            'status': snapshot_data.get('status', 'ok'),
            'title': snapshot_data.get('title', ''),
            'url': snapshot_data.get('url', request.target_url),
            'readyState': snapshot_data.get('readyState', ''),
            'profile_path': str(normalized_profile.profile_path),
            'browser': browser_name,
            'created_at': self._utc_now(),
        }
        summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')

        artifacts = [
            CollectedArtifact('snapshot_json', str(snapshot_path), {'layer': 'raw'}),
            CollectedArtifact('html', str(html_path), {'layer': 'raw'}),
            CollectedArtifact('text', str(text_path), {'layer': 'raw'}),
            CollectedArtifact('summary_json', str(summary_path), {'layer': 'processed'}),
        ]
        status = str(snapshot_data.get('status', 'ok'))
        error = str(snapshot_data.get('error', ''))
        title = str(snapshot_data.get('title', ''))
        url = str(snapshot_data.get('url', request.target_url))
        ready_state = str(snapshot_data.get('readyState', ''))
        item_count = 1 if status == 'ok' and (title or url) else 0
        runner_logs.extend(self._as_string_list(snapshot_data.get('logs', [])))
        runner_logs.append(f'snapshot_root={artifact_root}')

        return CollectResult(
            status=status,
            item_count=item_count,
            title=title,
            url=url,
            ready_state=ready_state,
            artifacts=artifacts,
            logs=runner_logs,
            error=error,
            metadata={
                'profile': ensure_result,
                'browser': str(browser_path),
                'browser_name': browser_name,
                'port': port,
                'artifacts_root': str(artifact_root),
                'snapshot': snapshot_data,
            },
        )

    def _normalize_profile(self, profile: BrowserProfile, request: CollectRequest) -> BrowserProfile:
        profile_name = profile.profile_name or 'default'
        profile_path = self._canonical_profile_root(profile)
        browser = (request.browser or profile.browser or 'chrome').strip().lower()
        source_profile_path = profile.source_profile_path or self._default_source_profile_path(browser)
        source_profile_name = self._resolve_source_profile_name(profile, source_profile_path)
        metadata = dict(profile.metadata)
        metadata.setdefault('browser', browser)
        metadata.setdefault('source_profile_path', source_profile_path)
        metadata.setdefault('source_profile_name', source_profile_name)
        return BrowserProfile(
            profile_name=profile_name,
            profile_path=str(profile_path),
            headless=bool(request.headless or profile.headless),
            browser=browser,
            source_profile_path=source_profile_path,
            source_profile_name=source_profile_name,
            metadata=metadata,
        )

    def _canonical_profile_root(self, profile: BrowserProfile) -> Path:
        raw_path = Path(profile.profile_path)
        if raw_path.name.lower() == 'default' or profile.profile_name.lower() == 'default':
            return raw_path.parent / self._profile_clone_name
        return raw_path

    def _default_source_profile_path(self, browser: str) -> str:
        local_app_data = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData' / 'Local')))
        if browser == 'edge':
            return str(local_app_data / 'Microsoft' / 'Edge' / 'User Data' / 'Default')
        return str(local_app_data / 'Google' / 'Chrome' / 'User Data' / 'Default')

    def _resolve_source_profile_name(self, profile: BrowserProfile, source_profile_path: str) -> str:
        explicit_name = (profile.source_profile_name or str(profile.metadata.get('source_profile_name', ''))).strip()
        if explicit_name:
            return explicit_name

        source_path = Path(source_profile_path)
        if source_path.name and source_path.name.lower() != 'user data':
            if source_path.name.lower() == 'default' or source_path.parent.name.lower() == 'user data':
                return source_path.name

        return 'Default'

    def _resolve_source_root(self, profile: BrowserProfile) -> Path:
        if not str(profile.source_profile_path).strip():
            return Path(self._default_source_profile_path(profile.browser)).parent
        source_path = Path(profile.source_profile_path)
        if source_path.is_dir() and (source_path / 'Local State').exists():
            return source_path
        if source_path.name.lower() == 'default':
            return source_path.parent
        if source_path.parent.name.lower() == 'user data':
            return source_path.parent
        return source_path.parent if source_path.suffix else source_path

    def _browser_name(self, request: CollectRequest, profile: BrowserProfile) -> str:
        browser = (request.browser or profile.browser or 'chrome').strip().lower()
        if browser not in {'chrome', 'edge'}:
            return 'chrome'
        return browser

    def _resolve_browser_executable(self, browser: str) -> Optional[Path]:
        candidates = self._browser_candidates(browser)
        for candidate in candidates:
            if candidate and candidate.exists():
                return candidate
        return None

    def _browser_candidates(self, browser: str) -> List[Path]:
        local_app_data = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData' / 'Local')))
        program_files = Path(os.environ.get('ProgramFiles', r'C:\Program Files'))
        program_files_x86 = Path(os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)'))
        candidates: List[Path] = []
        if browser == 'edge':
            candidates.extend(
                [
                    program_files / 'Microsoft' / 'Edge' / 'Application' / 'msedge.exe',
                    program_files_x86 / 'Microsoft' / 'Edge' / 'Application' / 'msedge.exe',
                    local_app_data / 'Microsoft' / 'Edge' / 'Application' / 'msedge.exe',
                ]
            )
        else:
            candidates.extend(
                [
                    program_files / 'Google' / 'Chrome' / 'Application' / 'chrome.exe',
                    program_files_x86 / 'Google' / 'Chrome' / 'Application' / 'chrome.exe',
                    local_app_data / 'Google' / 'Chrome' / 'Application' / 'chrome.exe',
                ]
            )
        which_name = 'msedge' if browser == 'edge' else 'chrome'
        for name in (which_name, f'{which_name}.exe'):
            resolved = shutil.which(name)
            if resolved:
                candidates.append(Path(resolved))
        return candidates

    def _allocate_port(self) -> int:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(('127.0.0.1', 0))
            return int(sock.getsockname()[1])

    def _launch_browser(self, browser_path: Path, profile: BrowserProfile, port: int, headless: bool) -> subprocess.Popen:
        args = [
            str(browser_path),
            f'--remote-debugging-port={port}',
            f'--user-data-dir={profile.profile_path}',
            f"--profile-directory={profile.source_profile_name or 'Default'}",
            '--no-first-run',
            '--no-default-browser-check',
            '--disable-sync',
            '--disable-background-networking',
            '--disable-component-update',
            '--disable-features=TranslateUI',
            '--window-size=1440,1200',
            'about:blank',
        ]
        if headless:
            args.insert(1, '--headless=new')
        creation_flags = getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
        return subprocess.Popen(
            args,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            cwd=str(self.project_root),
            creationflags=creation_flags,
        )

    def _wait_for_cdp(self, port: int, timeout_seconds: int) -> Dict[str, Any]:
        deadline = time.time() + timeout_seconds
        last_error = ''
        url = f'http://127.0.0.1:{port}/json/version'
        while time.time() < deadline:
            try:
                with urlopen(url, timeout=2) as response:
                    payload = json.loads(response.read().decode('utf-8', errors='replace'))
                    if payload.get('webSocketDebuggerUrl'):
                        return payload
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
            time.sleep(0.25)
        raise RuntimeError(f'CDP 服务未就绪: {url}; {last_error}')

    def _invoke_snapshot_helper(self, port: int, target_url: str, timeout_seconds: int, scroll_mode: str = 'auto', desired_item_count: int = 0) -> Dict[str, Any]:
        if not self.helper_script.exists():
            raise FileNotFoundError(f'找不到 CDP 辅助脚本: {self.helper_script}')

        powershell = self._resolve_powershell()
        command = [
            powershell,
            '-NoProfile',
            '-ExecutionPolicy',
            'Bypass',
            '-File',
            str(self.helper_script),
            '-Port',
            str(port),
            '-TargetUrl',
            target_url or '',
            '-TimeoutSeconds',
            str(timeout_seconds),
            '-ScrollMode',
            str(scroll_mode),
            '-DesiredItemCount',
            str(desired_item_count),
        ]
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            cwd=str(self.project_root),
            timeout=timeout_seconds + 20,
        )
        stdout = completed.stdout.strip()
        stderr = completed.stderr.strip()
        if not stdout:
            raise RuntimeError(stderr or 'CDP helper 没有返回内容。')
        try:
            payload = json.loads(stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f'CDP helper 输出不是 JSON: {exc}\nSTDOUT={stdout}\nSTDERR={stderr}') from exc
        if stderr:
            payload.setdefault('helper_stderr', stderr)
        payload.setdefault('helper_exit_code', completed.returncode)
        return payload

    def _resolve_powershell(self) -> str:
        for name in ('pwsh', 'powershell.exe', 'powershell'):
            resolved = shutil.which(name)
            if resolved:
                return resolved
        return 'powershell'

    def _shutdown_process(self, process: Optional[subprocess.Popen], logs: List[str]) -> None:
        if process is None:
            return
        if process.poll() is not None:
            return
        try:
            process.terminate()
            process.wait(timeout=10)
            logs.append('browser_process=terminated')
        except Exception:  # noqa: BLE001
            try:
                process.kill()
                process.wait(timeout=5)
                logs.append('browser_process=killed')
            except Exception as exc:  # noqa: BLE001
                logs.append(f'browser_process_shutdown_error={exc}')

    def _build_artifact_root(self, profile: BrowserProfile, request: CollectRequest) -> Path:
        stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
        slug_parts = [self._slug(request.platform), self._slug(profile.profile_name or 'profile')]
        if request.target_url:
            parsed = urlparse(request.target_url)
            slug_parts.append(self._slug(parsed.netloc or 'page'))
        return self.raw_dir / 'automation' / f"{stamp}-{'-'.join(part for part in slug_parts if part)}"

    def _copy_profile_tree(self, source_root: Path, target_root: Path, logs: List[str]) -> Tuple[int, int, int]:
        copied = 0
        skipped = 0
        errors = 0
        for child in source_root.iterdir():
            copied_count, skipped_count, error_count = self._copy_entry(child, target_root / child.name, logs)
            copied += copied_count
            skipped += skipped_count
            errors += error_count
        return copied, skipped, errors

    def _copy_entry(self, source: Path, target: Path, logs: List[str]) -> Tuple[int, int, int]:
        if self._should_skip_path(source):
            logs.append(f'skip={source}')
            return 0, 1, 0
        if source.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            copied = skipped = errors = 0
            for child in source.iterdir():
                child_copied, child_skipped, child_errors = self._copy_entry(child, target / child.name, logs)
                copied += child_copied
                skipped += child_skipped
                errors += child_errors
            return copied, skipped, errors
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            return 1, 0, 0
        except Exception as exc:  # noqa: BLE001
            logs.append(f'copy_error={source} -> {target}: {exc}')
            return 0, 0, 1

    def _build_clone_warnings(self, logs: List[str]) -> List[str]:
        warnings: List[str] = []
        joined = '\n'.join(logs)
        if 'Network\\Cookies' in joined or 'Network/Cookies' in joined:
            warnings.append('Cookies 文件未成功复制，通常说明 Chrome 正在占用源 profile，登录态可能无法复用。')
        if 'Service Worker' in joined:
            warnings.append('Service Worker 目录未复制，站点登录态和前端缓存可能不完整。')
        if 'Session Storage' in joined:
            warnings.append('Session Storage 目录未复制，短期会话登录态可能不完整。')
        if 'WebStorage' in joined:
            warnings.append('WebStorage 目录未复制，站点本地登录状态可能不完整。')
        return warnings
    def _should_skip_path(self, path: Path) -> bool:
        name = path.name.lower()
        if name in {
            'cache',
            'code cache',
            'gpucache',
            'grshadercache',
            'graphitedawncache',
            'shadercache',
            'crashpad',
            'media cache',
            'blob_storage',
            'safe browsing',
        }:
            return True
        if name.startswith('singleton'):
            return True
        if name in {'lockfile', 'devtoolsactiveport'}:
            return True
        return False

    def _slug(self, value: str) -> str:
        cleaned = ''.join(ch.lower() if ch.isalnum() else '-' for ch in (value or ''))
        cleaned = '-'.join(part for part in cleaned.split('-') if part)
        return cleaned[:48] or 'item'

    def _utc_now(self) -> str:
        return datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')

    def _as_string_list(self, values: Iterable[Any]) -> List[str]:
        return [str(value) for value in values]





