"""
    Define ApiBase class implementing API helper methods.
"""

import logging
import json

from .decorators import retry
from .network import Network
from .. import exceptions
from ..globals.config import config


logger = logging.getLogger(__name__)

class ApiBase(Network):
    """The base class for all API classes."""

    def __init__(self, version=None, role=None):
        super().__init__()

        self.version = version
        self.role = role

    def _format_api_url(self, endpoint):
        return '{base_url}/{role}{endpoint}'.format(
            base_url=config.get('FYLE', 'SERVER_URL'),
            role=self.role,
            endpoint=endpoint
        )

    # Retry only transient server errors here. Token errors must bubble up to
    # PlatformConnectionProxy so it can refresh through Platform/Auth and persist the
    # new access token in FyleCredential before retrying the original API call.
    @retry(n=3, backoff=5, exceptions=exceptions.InternalServerError)
    def make_get_request(self, api_url, query_params=None, allow_api_url_formatting: bool = True,
                         file_streaming_supported: bool = False):
        """Create a HTTP GET request.
        Parameters:
            query_params (dict): HTTP GET parameters for the wanted API.
            api_url (str): Url for the wanted API.
            allow_api_url_formatting (bool): Format relative URLs and decode JSON responses.
            file_streaming_supported (bool): Opt in to platform file streaming URLs.
        Returns:
            A response dict, or the raw response when URL formatting is disabled.
        """

        api_headers = {'Authorization': 'Bearer {0}'.format(config.get('AUTH', 'ACCESS_TOKEN'))}
        if file_streaming_supported:
            api_headers['X-Fyle-File-Streaming-Supported'] = 'true'

        query_params = {} if query_params is None else query_params
        api_query_params = {}

        for param in query_params:
            # ignore all unused params
            if not query_params[param] is None:
                value = query_params[param]

                # convert boolean to lowercase string
                if isinstance(value, bool):
                    value = str(value).lower()

                api_query_params[param] = value

        response = self.get_request(
            url=self._format_api_url(api_url) if allow_api_url_formatting else api_url,
            headers=api_headers,
            params=api_query_params
        )

        if response.status_code == 200:
            logger.debug('Response for get request for url: %s, %s', api_url, response.text)
            if allow_api_url_formatting:
                result = json.loads(response.text)
                return result

            return response

        logger.info('Response for get request for url: %s, %s', api_url, response.text)
        ApiBase._assert_response(response)

    # Retry only transient server errors here. Token errors must bubble up to
    # PlatformConnectionProxy so it can refresh through Platform/Auth and persist the
    # new access token in FyleCredential before retrying the original API call.
    @retry(n=3, backoff=5, exceptions=exceptions.InternalServerError)
    def make_post_request(self, api_url, payload, content_type: str = 'application/json',
                          allow_api_url_formatting: bool = True, file_streaming_supported: bool = False):
        """Create a HTTP post request.

        Parameters:
            payload (dict): HTTP POST body data for the wanted API.
            api_url (str): Url for the wanted API.
            content_type (str): Content type of the request body.
            allow_api_url_formatting (bool): Format relative API URLs.
            file_streaming_supported (bool): Opt in to platform file streaming URLs.

        Returns:
            A response from the request (dict).
        """

        api_headers = {
            'Authorization': 'Bearer {0}'.format(config.get('AUTH', 'ACCESS_TOKEN')),
            'Content-Type': content_type
        }
        if file_streaming_supported:
            api_headers['X-Fyle-File-Streaming-Supported'] = 'true'

        response = self.post_request(
            url=self._format_api_url(api_url) if allow_api_url_formatting else api_url,
            headers=api_headers,
            data=payload
        )

        logger.debug('Payload for post request: %s', payload)

        if response.status_code == 200:
            logger.debug('Response for post request: %s', response.text)
            result = json.loads(response.text)
            return result
        
        logger.info('Response for post request: %s', response.text)
        ApiBase._assert_response(response)


    @staticmethod
    def _assert_response(response):
        if response.status_code == 400:
            raise exceptions.WrongParamsError(
                'Some of the parameters are wrong', json.loads(response.text))
        if response.status_code == 401:
            raise exceptions.InvalidTokenError(
                'Invalid token, try to refresh it', response.text)
        if response.status_code == 403:
            raise exceptions.NoPrivilegeError(
                'Forbidden, the user has insufficient privilege', response.text)
        if response.status_code == 404:
            raise exceptions.NotFoundItemError(
                'Not found item with ID', response.text)
        if response.status_code == 498:
            raise exceptions.ExpiredTokenError(
                'Expired token, try to refresh it', response.text)
        if response.status_code >= 500:
            raise exceptions.InternalServerError(
                'Internal server error', response.text)
        raise exceptions.PlatformError(
            'Error: {0}'.format(response.status_code), response.text)
