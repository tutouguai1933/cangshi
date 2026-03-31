param(
    [Parameter(Mandatory = $true)]
    [int]$Port,
    [string]$TargetUrl = '',
    [int]$TimeoutSeconds = 30,
    [ValidateSet('auto', 'none')]
    [string]$ScrollMode = 'auto',
    [int]$DesiredItemCount = 0
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$script:logs = @()

function Add-Log {
    param([string]$Message)
    $script:logs += @([string]$Message)
}

function Write-JsonResult {
    param(
        [Parameter(Mandatory = $true)]
        [hashtable]$Payload
    )

    $Payload | ConvertTo-Json -Depth 30 -Compress
}

function Invoke-HttpJson {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Uri,
        [ValidateSet('Get', 'Put')]
        [string]$Method = 'Get'
    )

    $request = [System.Net.WebRequest]::Create($Uri)
    $request.Method = $Method.ToUpperInvariant()
    $request.Timeout = 5000
    if ($Method -eq 'Put') {
        $request.ContentLength = 0
    }
    $response = $request.GetResponse()
    try {
        $stream = $response.GetResponseStream()
        if ($null -eq $stream) {
            return $null
        }
        $reader = New-Object System.IO.StreamReader($stream, [System.Text.Encoding]::UTF8)
        $content = $reader.ReadToEnd()
        if ([string]::IsNullOrWhiteSpace($content)) {
            return $null
        }
        return $content | ConvertFrom-Json
    }
    finally {
        $response.Close()
    }
}

function Get-CdpTargets {
    param([int]$DebugPort)

    return Invoke-HttpJson -Uri "http://127.0.0.1:$DebugPort/json/list"
}

function Open-CdpTarget {
    param(
        [int]$DebugPort,
        [string]$Url
    )

    $targets = Get-CdpTargets -DebugPort $DebugPort
    $pageTargets = @($targets | Where-Object { $_.type -eq 'page' -and $_.webSocketDebuggerUrl })
    if ($pageTargets.Count -eq 0) {
        throw '没有找到可连接的 CDP 页面。'
    }

    $preferred = @()
    if (-not [string]::IsNullOrWhiteSpace($Url)) {
        $preferred = @($pageTargets | Where-Object { $_.url -eq $Url } | Select-Object -First 1)
        if ($preferred.Count -eq 0) {
            $preferred = @($pageTargets | Where-Object { $_.url -like "$Url*" } | Select-Object -First 1)
        }
    }
    if ($preferred.Count -eq 0) {
        $preferred = @($pageTargets | Where-Object { $_.url -ne 'about:blank' } | Select-Object -First 1)
    }
    if ($preferred.Count -eq 0) {
        $preferred = @($pageTargets | Where-Object { $_.url -eq 'about:blank' } | Select-Object -First 1)
    }
    if ($preferred.Count -eq 0) {
        $preferred = @($pageTargets | Select-Object -First 1)
    }

    $target = $preferred[0]
    Add-Log "selected_target=$($target.id)"
    return $target
}

function New-CdpSocket {
    param([string]$WebSocketUrl)

    $socket = [System.Net.WebSockets.ClientWebSocket]::new()
    $socket.Options.KeepAliveInterval = [TimeSpan]::FromSeconds(5)
    $null = $socket.ConnectAsync([Uri]$WebSocketUrl, [System.Threading.CancellationToken]::None).GetAwaiter().GetResult()
    return $socket
}

function Receive-CdpObject {
    param(
        [Parameter(Mandatory = $true)]
        [System.Net.WebSockets.ClientWebSocket]$Socket,
        [int]$TimeoutMilliseconds = 1000
    )

    $buffer = New-Object byte[] 65536
    $builder = New-Object System.Text.StringBuilder
    $tokenSource = [System.Threading.CancellationTokenSource]::new($TimeoutMilliseconds)
    try {
        while ($true) {
            $segment = [System.ArraySegment[byte]]::new($buffer)
            $result = $Socket.ReceiveAsync($segment, $tokenSource.Token).GetAwaiter().GetResult()
            if ($result.MessageType -eq [System.Net.WebSockets.WebSocketMessageType]::Close) {
                return $null
            }
            if ($result.Count -gt 0) {
                $null = $builder.Append([System.Text.Encoding]::UTF8.GetString($buffer, 0, $result.Count))
            }
            if ($result.EndOfMessage) {
                break
            }
        }
    }
    catch [System.OperationCanceledException] {
        return $null
    }
    finally {
        if ($null -ne $tokenSource -and $tokenSource -is [System.IDisposable]) {
            $tokenSource.Dispose()
        }
    }
    $text = $builder.ToString()
    if ([string]::IsNullOrWhiteSpace($text)) {
        return $null
    }
    return $text | ConvertFrom-Json
}

function Send-CdpCommand {
    param(
        [Parameter(Mandatory = $true)]
        [System.Net.WebSockets.ClientWebSocket]$Socket,
        [Parameter(Mandatory = $true)]
        [int]$Id,
        [Parameter(Mandatory = $true)]
        [string]$Method,
        [hashtable]$Params
    )

    $message = @{ id = $Id; method = $Method }
    if ($null -ne $Params -and $Params.Count -gt 0) {
        $message.params = $Params
    }
    $json = $message | ConvertTo-Json -Depth 30 -Compress
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($json)
    $segment = [System.ArraySegment[byte]]::new($bytes)
    $null = $Socket.SendAsync($segment, [System.Net.WebSockets.WebSocketMessageType]::Text, $true, [System.Threading.CancellationToken]::None).GetAwaiter().GetResult()
}

function Invoke-CdpCommand {
    param(
        [Parameter(Mandatory = $true)]
        [System.Net.WebSockets.ClientWebSocket]$Socket,
        [Parameter(Mandatory = $true)]
        [int]$Id,
        [Parameter(Mandatory = $true)]
        [string]$Method,
        [hashtable]$Params,
        [int]$TimeoutSeconds = 10
    )

    Send-CdpCommand -Socket $Socket -Id $Id -Method $Method -Params $Params
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        $remaining = [Math]::Max(250, [int](($deadline - (Get-Date)).TotalMilliseconds))
        $message = Receive-CdpObject -Socket $Socket -TimeoutMilliseconds $remaining
        if ($null -eq $message) {
            continue
        }
        if ($null -ne $message.PSObject.Properties['id'] -and $message.id -eq $Id) {
            if ($null -ne $message.PSObject.Properties['error'] -and $message.error) {
                $text = $message.error.message
                if ($message.error.data) {
                    $text = "$text :: $($message.error.data)"
                }
                throw $text
            }
            return $message
        }
        if ($null -ne $message.PSObject.Properties['method'] -and $message.method) {
            Add-Log "event=$($message.method)"
        }
    }

    throw "CDP 命令超时: $Method"
}

function Invoke-CdpEvaluate {
    param(
        [Parameter(Mandatory = $true)]
        [System.Net.WebSockets.ClientWebSocket]$Socket,
        [Parameter(Mandatory = $true)]
        [int]$Id,
        [Parameter(Mandatory = $true)]
        [string]$Expression,
        [int]$TimeoutSeconds = 10
    )

    $response = Invoke-CdpCommand -Socket $Socket -Id $Id -Method 'Runtime.evaluate' -Params @{
        expression = $Expression
        returnByValue = $true
        awaitPromise = $true
    } -TimeoutSeconds $TimeoutSeconds

    if ($null -eq $response.result -or $null -eq $response.result.result) {
        throw 'Runtime.evaluate 没有返回 result.result。'
    }

    if ($null -ne $response.result.PSObject.Properties['exceptionDetails'] -and $response.result.exceptionDetails) {
        $exceptionText = $response.result.exceptionDetails.text
        if (-not $exceptionText) {
            $exceptionText = 'Runtime.evaluate 返回 exceptionDetails。'
        }
        throw $exceptionText
    }

    return $response.result.result.value
}

$result = @{
    status = 'error'
    title = ''
    url = ''
    readyState = ''
    html = ''
    text = ''
    visible_links = @()
    visible_cards = @()
    state_cards = @()
    scroll_summary = @{}
    logs = @()
    error = ''
}

$socket = $null
try {
    $target = Open-CdpTarget -DebugPort $Port -Url $TargetUrl
    if ($null -eq $target -or -not $target.webSocketDebuggerUrl) {
        throw '没有拿到有效的 webSocketDebuggerUrl。'
    }

    $socket = New-CdpSocket -WebSocketUrl $target.webSocketDebuggerUrl
    $nextId = 0

    $nextId++
    $null = Invoke-CdpCommand -Socket $socket -Id $nextId -Method 'Page.enable' -TimeoutSeconds $TimeoutSeconds
    $nextId++
    $null = Invoke-CdpCommand -Socket $socket -Id $nextId -Method 'Runtime.enable' -TimeoutSeconds $TimeoutSeconds
    $nextId++
    $null = Invoke-CdpCommand -Socket $socket -Id $nextId -Method 'Network.enable' -TimeoutSeconds $TimeoutSeconds

    if (-not [string]::IsNullOrWhiteSpace($TargetUrl) -and $target.url -ne $TargetUrl) {
        $nextId++
        $null = Invoke-CdpCommand -Socket $socket -Id $nextId -Method 'Page.navigate' -Params @{ url = $TargetUrl } -TimeoutSeconds $TimeoutSeconds
    }

    $readyState = ''
    $href = ''
    for ($i = 0; $i -lt $TimeoutSeconds * 4; $i++) {
        $nextId++
        $readyState = [string](Invoke-CdpEvaluate -Socket $socket -Id $nextId -Expression 'document.readyState' -TimeoutSeconds $TimeoutSeconds)
        $nextId++
        $href = [string](Invoke-CdpEvaluate -Socket $socket -Id $nextId -Expression 'location.href' -TimeoutSeconds $TimeoutSeconds)
        if ($readyState -eq 'complete' -or $readyState -eq 'interactive') {
            break
        }
        Start-Sleep -Milliseconds 500
    }

    $nextId++
    $pageSnapshot = Invoke-CdpEvaluate -Socket $socket -Id $nextId -Expression @"
(async () => {
    const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
    const normalize = (value) => String(value || '').replace(/\s+/g, ' ').trim();
    const isLikelyId = (value) => /^[0-9a-f]{8,40}$/i.test(normalize(value));
    const ignoredLine = (value) => /^(赞|评论|收藏|分享|关注|私信|转发|更多|打开看看|打开小红书查看更多)$/i.test(normalize(value));
    const toLines = (value) => Array.from(new Set(String(value || '').replace(/\r/g, '\n').split('\n').map(normalize).filter((line) => line && !ignoredLine(line) && !/^https?:\/\//i.test(line))));
    const isElementVisible = (element) => {
        if (!element) {
            return false;
        }
        const style = window.getComputedStyle(element);
        const rect = element.getBoundingClientRect();
        return style && style.display !== 'none' && style.visibility !== 'hidden' && rect.width > 8 && rect.height > 8;
    };
    const findCard = (anchor) => {
        let current = anchor.parentElement || anchor;
        for (let depth = 0; depth < 7 && current; depth += 1) {
            if (isElementVisible(current)) {
                const text = normalize(current.innerText || current.textContent || '');
                if (text.length >= Math.max(8, normalize(anchor.innerText || anchor.textContent || '').length + 6)) {
                    return current;
                }
            }
            current = current.parentElement;
        }
        return anchor.parentElement || anchor;
    };
    const isDouyinItemHref = (href) => /douyin\.com\/(video|note)\//i.test(normalize(href));
    const isDouyinMetricLine = (line) => /^(?:\d+(?:\.\d+)?(?:万|w)?|\d+(?:\.\d+)?(?:万|w)?(?:点赞|收藏|评论|分享)|(?:点赞|收藏|评论|分享)\s*\d+(?:\.\d+)?(?:万|w)?)$/i.test(normalize(line));
    const buildSummaryLines = (lines, title, href) => lines.filter((line) => {
        if (!line || line === title || isLikelyId(line)) {
            return false;
        }
        if (isDouyinItemHref(href) && isDouyinMetricLine(line)) {
            return false;
        }
        return true;
    });
    const findDouyinVideoCard = (anchor) => {
        let current = anchor;
        let best = null;
        let bestScore = Number.MAX_SAFE_INTEGER;
        for (let depth = 0; depth < 10 && current; depth += 1) {
            if (isElementVisible(current)) {
                const text = normalize(current.innerText || current.textContent || '');
                const links = Array.from(current.querySelectorAll('a[href*="/video/"], a[href*="/note/"]')).filter((node) => isElementVisible(node));
                const hrefCount = new Set(links.map((node) => normalize(node.href || '')).filter(Boolean)).size;
                if (text && hrefCount > 0 && hrefCount <= 2) {
                    const score = hrefCount * 1000 + text.length + depth * 20;
                    if (score < bestScore) {
                        best = current;
                        bestScore = score;
                    }
                }
            }
            current = current.parentElement;
        }
        return best || findCard(anchor);
    };
    const rawLinks = [];
    const rawCards = [];
    const stateCards = [];
    const douyinSpecificHrefs = new Set();
    const appendStateCard = (entry) => {
        if (!entry || !entry.href) {
            return;
        }
        stateCards.push({
            href: normalize(entry.href),
            title: normalize(entry.title || ''),
            summary: normalize(entry.summary || ''),
            author: normalize(entry.author || ''),
            containerText: normalize(entry.containerText || ''),
            kind: entry.kind || 'item',
        });
    };
    const collectDouyinFavoriteVideoCards = () => {
        if (!isDouyinFavoriteVideoPage()) {
            return;
        }
        for (const anchor of Array.from(document.querySelectorAll('a[href*="/video/"], a[href*="/note/"]'))) {
            if (!isElementVisible(anchor)) {
                continue;
            }
            const href = normalize(anchor.href || '');
            if (!isDouyinItemHref(href) || douyinSpecificHrefs.has(href)) {
                continue;
            }
            const card = findDouyinVideoCard(anchor);
            const anchorText = normalize(anchor.innerText || anchor.textContent || '');
            const sourceText = card && (card.innerText || card.textContent) ? (card.innerText || card.textContent) : anchorText;
            const lines = toLines(sourceText).filter((line) => !isDouyinMetricLine(line));
            let title = anchorText;
            if (!title || isLikelyId(title) || isDouyinMetricLine(title)) {
                title = lines.find((line) => !isLikelyId(line) && !isDouyinMetricLine(line)) || title;
            }
            const summaryLines = buildSummaryLines(lines, title, href);
            const containerText = lines.join('\n') || normalize(sourceText);
            rawLinks.push({
                href,
                text: title || anchorText,
                containerText,
            });
            rawCards.push({
                href,
                title: title || anchorText,
                summary: summaryLines.slice(0, 3).join(' / '),
                author: '',
                containerText,
                kind: 'item',
            });
            douyinSpecificHrefs.add(href);
        }
    };
    const collectAnchors = () => {
        for (const anchor of Array.from(document.querySelectorAll('a[href]'))) {
            if (!isElementVisible(anchor)) {
                continue;
            }
            const href = normalize(anchor.href || '');
            if (!/^https?:\/\//i.test(href)) {
                continue;
            }
            if (isDouyinFavoriteVideoPage() && isDouyinItemHref(href)) {
                continue;
            }
            const card = findCard(anchor);
            const anchorText = normalize(anchor.innerText || anchor.textContent || '');
            const sourceText = card && (card.innerText || card.textContent) ? (card.innerText || card.textContent) : anchorText;
            const containerText = normalize(sourceText);
            const lines = toLines(sourceText);
            let title = anchorText;
            if (!title || isLikelyId(title)) {
                title = lines.find((line) => !isLikelyId(line)) || title;
            }
            const summaryLines = buildSummaryLines(lines, title, href);
            const summary = summaryLines.slice(0, 3).join(' / ');
            let kind = '';
            if (/\/(collection|board|album)\//i.test(href)) {
                kind = 'collection';
            } else if (/\/(explore|discovery\/item)\//i.test(href) || /douyin\.com\/(video|note)\//i.test(href)) {
                kind = 'item';
            }
            rawLinks.push({
                href,
                text: anchorText,
                containerText: lines.join('\n') || containerText,
            });
            rawCards.push({
                href,
                title: title || anchorText,
                summary,
                author: '',
                containerText: lines.join('\n') || containerText,
                kind,
            });
        }
    };
    const collectXiaohongshuStateCards = () => {
        if (!/xiaohongshu\.com$/i.test(location.hostname || '')) {
            return;
        }
        const roots = [];
        const pushRoot = (value) => {
            if (value && typeof value === 'object') {
                roots.push(value);
            }
        };
        pushRoot(window.__INITIAL_STATE__);
        pushRoot(window.__INITIAL_SSR_STATE__);
        pushRoot(window.__REDUX_STATE__);
        try {
            if (window.__STORE__ && typeof window.__STORE__.getState === 'function') {
                pushRoot(window.__STORE__.getState());
            }
        } catch (_error) {
        }
        if (!roots.length) {
            return;
        }
        const queue = roots.map((value) => ({ value, depth: 0 }));
        const seen = new WeakSet();
        let visitCount = 0;
        while (queue.length && visitCount < 30000) {
            const current = queue.shift();
            if (!current || !current.value || typeof current.value !== 'object') {
                continue;
            }
            const value = current.value;
            const depth = Number(current.depth || 0);
            if (seen.has(value)) {
                continue;
            }
            seen.add(value);
            visitCount += 1;

            const noteCard = value.noteCard && typeof value.noteCard === 'object' ? value.noteCard : null;
            const noteId = normalize(
                value.id ||
                value.noteId ||
                value.note_id ||
                (noteCard ? (noteCard.id || noteCard.noteId || noteCard.note_id || '') : '')
            );
            if (noteCard && noteId) {
                const href = /^https?:\/\//i.test(noteId) ? noteId : 'https://www.xiaohongshu.com/explore/' + noteId;
                const title = normalize(
                    noteCard.displayTitle ||
                    noteCard.title ||
                    noteCard.noteTitle ||
                    value.displayTitle ||
                    value.title || ''
                );
                const summary = normalize(
                    noteCard.desc ||
                    noteCard.displayDesc ||
                    noteCard.description ||
                    noteCard.content ||
                    value.desc ||
                    value.description || ''
                );
                const author = normalize(
                    (noteCard.user && (noteCard.user.nickname || noteCard.user.nickName)) ||
                    (value.user && (value.user.nickname || value.user.nickName)) ||
                    (value.author && (value.author.nickname || value.author.nickName || value.author.name)) || ''
                );
                if (title || summary) {
                    appendStateCard({
                        href,
                        title,
                        summary,
                        author,
                        containerText: [title, summary, author].filter(Boolean).join('\n'),
                        kind: 'item',
                    });
                }
            }

            if (depth >= 8) {
                continue;
            }
            if (Array.isArray(value)) {
                for (const child of value) {
                    if (child && typeof child === 'object') {
                        queue.push({ value: child, depth: depth + 1 });
                    }
                }
                continue;
            }
            for (const child of Object.values(value)) {
                if (child && typeof child === 'object') {
                    queue.push({ value: child, depth: depth + 1 });
                }
            }
        }
    };
    const countUniqueEntries = (entries) => new Set(entries.map((entry) => normalize(entry && entry.href ? entry.href : '')).filter(Boolean)).size;
    const currentKnownItemCount = () => countUniqueEntries(rawCards.concat(stateCards));
    const pageRoot = document.scrollingElement || document.documentElement || document.body;
    const isDouyinFavoriteVideoPage = () => /douyin\.com$/i.test(location.hostname || '') && /showTab=favorite_collection/i.test(location.search || '') && /showSubTab=video/i.test(location.search || '');
    const isScrollableElement = (element) => {
        if (!element || element === document.body || element === document.documentElement) {
            return false;
        }
        const style = window.getComputedStyle(element);
        const overflowY = String(style && style.overflowY ? style.overflowY : '').toLowerCase();
        if (overflowY !== 'auto' && overflowY !== 'scroll' && overflowY !== 'overlay') {
            return false;
        }
        return (element.scrollHeight || 0) > (element.clientHeight || 0) + 80;
    };
    const findPreferredScrollHost = () => {
        if (!isDouyinFavoriteVideoPage()) {
            return pageRoot;
        }
        const candidates = [];
        for (const element of Array.from(document.querySelectorAll('div, section, main, article'))) {
            if (!isScrollableElement(element) || !isElementVisible(element)) {
                continue;
            }
            const text = normalize(element.innerText || element.textContent || '');
            const itemLinkCount = element.querySelectorAll('a[href*="/video/"], a[href*="/note/"]').length;
            const cardCount = element.querySelectorAll('[data-e2e*="video"], [data-e2e*="feed"], [class*="video"], [class*="feed"]').length;
            let score = (element.scrollHeight || 0) - (element.clientHeight || 0);
            score += itemLinkCount * 400;
            score += cardCount * 120;
            if (/(?:\u6536\u85cf|\u89c6\u9891)/.test(text)) {
                score += 800;
            }
            candidates.push({ element, score });
        }
        candidates.sort((left, right) => right.score - left.score);
        return candidates.length ? candidates[0].element : pageRoot;
    };
    const getScrollTop = (host) => {
        if (!host || host === pageRoot || host === document.body || host === document.documentElement) {
            return window.scrollY || 0;
        }
        return host.scrollTop || 0;
    };
    const getScrollHeight = (host) => {
        if (!host || host === pageRoot || host === document.body || host === document.documentElement) {
            return Math.max(pageRoot.scrollHeight || 0, document.body ? document.body.scrollHeight || 0 : 0, document.documentElement ? document.documentElement.scrollHeight || 0 : 0);
        }
        return host.scrollHeight || 0;
    };
    const scrollForward = (host, step) => {
        if (!host || host === pageRoot || host === document.body || host === document.documentElement) {
            window.scrollBy(0, step);
            return;
        }
        host.scrollTop = (host.scrollTop || 0) + step;
        host.dispatchEvent(new Event('scroll', { bubbles: true }));
    };
    const restoreScrollTop = (host, offset) => {
        if (!host || host === pageRoot || host === document.body || host === document.documentElement) {
            window.scrollTo(0, offset);
            return;
        }
        host.scrollTop = offset;
        host.dispatchEvent(new Event('scroll', { bubbles: true }));
        window.scrollTo(0, 0);
    };
    const scrollMode = '$($ScrollMode)';
    const shouldScroll = scrollMode !== 'none';
    const desiredItemCount = Math.max(0, Number('$($DesiredItemCount)' || 0));
    const inferTargetItemCount = () => {
        if (desiredItemCount > 0) {
            return desiredItemCount;
        }
        const bodyText = normalize(document.body && document.body.innerText ? document.body.innerText : '');
        if (isDouyinFavoriteVideoPage()) {
            const match = bodyText.match(/\u5171\s*(\d+)\s*\u4e2a\u89c6\u9891/);
            if (match) {
                return Number(match[1]) || 0;
            }
        }
        return 0;
    };
    const scrollHost = findPreferredScrollHost();
    const originalY = getScrollTop(scrollHost);
    const targetItemCount = inferTargetItemCount();
    let lastHeight = 0;
    let lastCount = 0;
    let stableRounds = 0;
    collectDouyinFavoriteVideoCards();
    collectAnchors();
    collectXiaohongshuStateCards();
    if (shouldScroll) {
        const step = Math.max(420, Math.floor((window.innerHeight || 900) * 0.9));
        for (let index = 0; index < 180; index += 1) {
            scrollForward(scrollHost, step);
            await sleep(isDouyinFavoriteVideoPage() ? 650 : 1200);
            collectDouyinFavoriteVideoCards();
            collectAnchors();
            collectXiaohongshuStateCards();
            const currentHeight = getScrollHeight(scrollHost);
            const currentCount = currentKnownItemCount();
            if (targetItemCount > 0 && currentCount >= targetItemCount) {
                break;
            }
            if (currentHeight === lastHeight && currentCount <= lastCount) {
                stableRounds += 1;
            } else {
                stableRounds = 0;
            }
            lastHeight = currentHeight;
            lastCount = currentCount;
            if (stableRounds >= 10) {
                break;
            }
        }
        await sleep(600);
        collectDouyinFavoriteVideoCards();
        collectAnchors();
        collectXiaohongshuStateCards();
        restoreScrollTop(scrollHost, originalY);
    }
    const dedupe = (entries) => {
        const seen = new Set();
        const result = [];
        for (const entry of entries) {
            const href = normalize(entry && entry.href ? entry.href : '');
            if (!href || seen.has(href)) {
                continue;
            }
            seen.add(href);
            result.push(entry);
        }
        return result;
    };

    restoreScrollTop(scrollHost, originalY);

    return {
        title: document.title || '',
        html: (document.documentElement && document.documentElement.outerHTML) ? document.documentElement.outerHTML : '',
        text: (document.body && document.body.innerText) ? document.body.innerText : '',
        visibleLinks: dedupe(rawLinks).slice(0, 2500),
        visibleCards: dedupe(rawCards).slice(0, 2500),
        stateCards: dedupe(stateCards).slice(0, 2500),
        scrollSummary: {
            scrollHeight: getScrollHeight(scrollHost),
            scrollHostTag: scrollHost && scrollHost.tagName ? String(scrollHost.tagName).toLowerCase() : 'document',
            linkCount: rawLinks.length,
            cardCount: rawCards.length,
            stateCardCount: stateCards.length,
        },
    };
})()
"@ -TimeoutSeconds ([Math]::Max($TimeoutSeconds, 20))
    $title = [string]($pageSnapshot.title)
    $html = [string]($pageSnapshot.html)
    $text = [string]($pageSnapshot.text)
    $visibleLinks = @($pageSnapshot.visibleLinks)
    $visibleCards = @($pageSnapshot.visibleCards)
    $stateCards = @($pageSnapshot.stateCards)
    $scrollSummary = if ($null -ne $pageSnapshot.scrollSummary) { $pageSnapshot.scrollSummary } else { @{} }

    $nextId++
    $cookiesResponse = Invoke-CdpCommand -Socket $socket -Id $nextId -Method 'Network.getCookies' -TimeoutSeconds $TimeoutSeconds
    $cookies = @()
    if ($null -ne $cookiesResponse.result -and $null -ne $cookiesResponse.result.cookies) {
        foreach ($cookie in @($cookiesResponse.result.cookies)) {
            $cookies += @{
                name = [string]$cookie.name
                value = [string]$cookie.value
                domain = [string]$cookie.domain
                path = [string]$cookie.path
                expires = $cookie.expires
                httpOnly = [bool]$cookie.httpOnly
                secure = [bool]$cookie.secure
            }
        }
    }
    $cookieHeader = (($cookies | ForEach-Object { "{0}={1}" -f $_.name, $_.value }) -join '; ')

    $result.status = 'ok'
    $result.title = $title
    $result.url = $href
    $result.readyState = $readyState
    $result.html = $html
    $result.text = $text
    $result.visible_links = @($visibleLinks)
    $result.visible_cards = @($visibleCards)
    $result.state_cards = @($stateCards)
    $result.scroll_summary = $scrollSummary
    $result.cookies = @($cookies)
    $result.cookieHeader = $cookieHeader
    $result.logs = @($script:logs)
    $result.error = ''
    $result.targetId = $target.id
    $result.targetUrl = $target.url
    $result.webSocketDebuggerUrl = $target.webSocketDebuggerUrl
}
catch {
    $result.status = 'error'
    $result.error = $_.Exception.Message
    $result.logs = @($script:logs)
    $result.exceptionType = $_.Exception.GetType().FullName
    $result.scriptStackTrace = $_.ScriptStackTrace
    $result.positionMessage = $_.InvocationInfo.PositionMessage
}
finally {
    if ($null -ne $socket) {
        try {
            if ($socket.State -eq [System.Net.WebSockets.WebSocketState]::Open) {
                $null = $socket.CloseAsync([System.Net.WebSockets.WebSocketCloseStatus]::NormalClosure, 'done', [System.Threading.CancellationToken]::None).GetAwaiter().GetResult()
            }
        }
        catch {
            $closeError = if ($null -ne $_ -and $null -ne $_.Exception) { $_.Exception.Message } else { 'close_error' }
            Add-Log "close_error=$closeError"
        }
        $socket.Dispose()
    }
}

Write-JsonResult -Payload $result






