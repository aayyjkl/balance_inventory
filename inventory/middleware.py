class HtmlNoCacheMiddleware:
    """為動態 HTML 頁面加上 no-cache 標頭，確保手機瀏覽器即時取得新版頁面與靜態檔雜湊網址。"""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        content_type = response.get('Content-Type', '')
        if content_type.startswith('text/html') and 'Cache-Control' not in response:
            response['Cache-Control'] = 'no-cache, must-revalidate'
        return response
