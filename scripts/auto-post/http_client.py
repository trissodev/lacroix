#!/usr/bin/env python3
"""HTTP client using urllib (no external dependencies)."""

import json
import logging
from urllib.request import Request, urlopen
from urllib.parse import urlencode, quote
from urllib.error import HTTPError, URLError

logger = logging.getLogger(__name__)


class HTTPClient:
    """Simple HTTP client using urllib."""
    
    def __init__(self, timeout=30):
        self.timeout = timeout
    
    def get(self, url, params=None, headers=None):
        """Make a GET request.
        
        Args:
            url: Base URL
            params: Query parameters dict
            headers: Request headers dict
            
        Returns:
            Response data (parsed JSON if applicable)
        """
        if params:
            url = f"{url}?{urlencode(params)}"
        
        req = Request(url)
        req.add_header('User-Agent', 'AutoPostBot/1.0')
        
        if headers:
            for key, value in headers.items():
                req.add_header(key, value)
        
        try:
            with urlopen(req, timeout=self.timeout) as response:
                content = response.read().decode('utf-8')
                content_type = response.headers.get('Content-Type', '')
                
                if 'application/json' in content_type or content.strip().startswith('{'):
                    return json.loads(content)
                return content
        except HTTPError as e:
            logger.error(f"HTTP error {e.code}: {url}")
            raise
        except URLError as e:
            logger.error(f"URL error: {e.reason}")
            raise
    
    def post(self, url, data=None, json_data=None, headers=None):
        """Make a POST request.
        
        Args:
            url: URL to post to
            data: Form data dict
            json_data: JSON data dict
            headers: Request headers dict
            
        Returns:
            Response data (parsed JSON if applicable)
        """
        headers = headers or {}
        
        if json_data is not None:
            body = json.dumps(json_data).encode('utf-8')
            headers['Content-Type'] = 'application/json'
        elif data is not None:
            body = urlencode(data).encode('utf-8')
            headers['Content-Type'] = 'application/x-www-form-urlencoded'
        else:
            body = None
        
        req = Request(url, data=body, method='POST')
        req.add_header('User-Agent', 'AutoPostBot/1.0')
        
        for key, value in headers.items():
            req.add_header(key, value)
        
        try:
            with urlopen(req, timeout=self.timeout) as response:
                content = response.read().decode('utf-8')
                content_type = response.headers.get('Content-Type', '')
                
                if 'application/json' in content_type or (content.strip() and content.strip()[0] in '{['):
                    return json.loads(content)
                return content
        except HTTPError as e:
            logger.error(f"HTTP error {e.code}: {url}")
            # Try to read error body
            try:
                error_body = e.read().decode('utf-8')
                logger.error(f"Error body: {error_body}")
            except:
                pass
            raise
        except URLError as e:
            logger.error(f"URL error: {e.reason}")
            raise


# Global client instance
http = HTTPClient()
