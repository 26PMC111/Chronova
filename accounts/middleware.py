class NoCacheAuthMiddleware:
    """
    Ensures that authenticated pages, auth endpoints, and user-specific dynamic pages
    are never cached by the browser. Prevents back-button information leakage after logout
    and prevents stale auth state.
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        path = request.path_info
        is_auth_route = any(path.startswith(prefix) for prefix in [
            '/login', '/register', '/logout', '/profile', '/my-orders',
            '/checkout', '/cart', '/wishlist', '/order-confirmation'
        ])

        if (hasattr(request, 'user') and request.user.is_authenticated) or is_auth_route:
            response['Cache-Control'] = 'no-cache, no-store, must-revalidate, max-age=0, private'
            response['Pragma'] = 'no-cache'
            response['Expires'] = '0'

        return response
