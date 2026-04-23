"""This module provides the WSGI application.

The WSGI middlewares are applied in the `make_app` factory function that
automatically wraps the application within the require middlewares. Per
default only the `SharedDataMiddleware` is applied.
"""
import time
from os import listdir
from os import path

from werkzeug.exceptions import HTTPException
from werkzeug.exceptions import NotFound
from werkzeug.middleware.shared_data import SharedDataMiddleware
from werkzeug.routing import Map
from werkzeug.routing import RequestRedirect
from werkzeug.routing import Rule

from .utils import local_manager
from .utils import Request
from .utils import Response


class CoolMagicApplication:
    """
    The application class. It's passed a directory with configuration values.

    Supports custom error handlers per status code, before/after request
    hooks, and configurable security headers.
    """

    def __init__(self, config):
        self.config = config
        self.error_handlers = {}
        self.before_request_funcs = []
        self.after_request_funcs = []
        self.default_headers = {}

        for fn in listdir(path.join(path.dirname(__file__), "views")):
            if fn.endswith(".py") and fn != "__init__.py":
                __import__(f"coolmagic.views.{fn[:-3]}")

        from coolmagic.utils import exported_views

        rules = [
            # url for shared data. this will always be unmatched
            # because either the middleware or the webserver
            # handles that request first.
            Rule("/public/<path:file>", endpoint="shared_data")
        ]
        self.views = {}
        for endpoint, (func, rule, extra) in exported_views.items():
            if rule is not None:
                rules.append(Rule(rule, endpoint=endpoint, **extra))
            self.views[endpoint] = func
        self.url_map = Map(rules)

    def register_error_handler(self, code, handler):
        """Register a custom error handler for a given HTTP status code.

        The handler receives the HTTPException instance and should return
        a Response object.
        """
        self.error_handlers[code] = handler

    def before_request(self, f):
        """Register a function to run before each request.

        The function receives no arguments. If it returns a Response,
        that response is used and the view function is skipped.
        """
        self.before_request_funcs.append(f)
        return f

    def after_request(self, f):
        """Register a function to run after each request.

        The function receives the response object and must return
        a response object (the same or a new one).
        """
        self.after_request_funcs.append(f)
        return f

    def _handle_error(self, exc):
        """Handle an HTTP exception using registered error handlers
        or fall back to the exception's built-in response.
        """
        code = getattr(exc, "code", 500)
        handler = self.error_handlers.get(code)
        if handler is not None:
            return handler(exc)
        return exc

    def _apply_default_headers(self, resp):
        """Apply configured default headers to the response."""
        if hasattr(resp, "headers"):
            for key, value in self.default_headers.items():
                if key not in resp.headers:
                    resp.headers[key] = value
        return resp

    def __call__(self, environ, start_response):
        urls = self.url_map.bind_to_environ(environ)
        req = Request(environ, urls)
        start_time = time.monotonic()
        resp = None

        try:
            # run before-request hooks
            for func in self.before_request_funcs:
                rv = func()
                if rv is not None:
                    resp = rv
                    break

            if resp is None:
                endpoint, args = urls.match(req.path)
                resp = self.views[endpoint](**args)
        except NotFound:
            resp = self.views["static.not_found"]()
        except (HTTPException, RequestRedirect) as e:
            resp = self._handle_error(e)

        # run after-request hooks
        for func in self.after_request_funcs:
            resp = func(resp)

        resp = self._apply_default_headers(resp)

        return resp(environ, start_response)


def make_app(config=None):
    """
    Factory function that creates a new `CoolmagicApplication`
    object. Optional WSGI middlewares should be applied here.

    Configuration keys:
        security_headers: dict of header name -> value to add to all responses
    """
    config = config or {}
    app = CoolMagicApplication(config)

    # Apply configured security headers
    security_headers = config.get("security_headers", {})
    if security_headers:
        app.default_headers.update(security_headers)

    # static stuff
    app = SharedDataMiddleware(
        app, {"/public": path.join(path.dirname(__file__), "public")}
    )

    # clean up locals
    app = local_manager.make_middleware(app)

    return app
