"""B 站连接器最小实现。

这里对外只导出一个服务类，供 API 路由直接调用。
"""

from .media_pipeline import BilibiliMediaPipeline
from .service import BilibiliAPIError, BilibiliService

__all__ = ['BilibiliAPIError', 'BilibiliService', 'BilibiliMediaPipeline']
