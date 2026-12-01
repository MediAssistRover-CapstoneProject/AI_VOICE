"""Read live voice facts from BE for an active Pi-created interaction."""
import os
from urllib.parse import urlsplit

import httpx


class LiveBackend:
    def __init__(self, origin=None, token=None, transport=None):
        self.origin=(origin if origin is not None else os.getenv('BACKEND_URL','')).rstrip('/')
        self.token=token if token is not None else os.getenv('KNOWLEDGE_SERVICE_TOKEN','')
        self.transport=transport
        self._http=None

    def _request(self, method, interaction_id, suffix, body=None):
        origin=urlsplit(self.origin)
        local_http=origin.scheme=='http' and origin.hostname in ('localhost','127.0.0.1','::1')
        if ((origin.scheme!='https' and not local_http) or not origin.hostname or origin.username
                or origin.password or origin.path not in ('','/') or origin.query or origin.fragment
                or len(self.token)<32):
            raise RuntimeError('VOICE_LIVE_BACKEND_NOT_CONFIGURED')
        if self._http is None:
            self._http=httpx.Client(timeout=5,follow_redirects=False,trust_env=False,
                                    transport=self.transport)
        path=f'/api/v1/internal/voice/interactions/{interaction_id}/{suffix}'
        try:
            response=self._http.request(method,self.origin+path,
                                        headers={'X-Knowledge-Token':self.token},json=body)
            response.raise_for_status()
        except (httpx.HTTPError,ValueError) as exc:
            raise RuntimeError('VOICE_LIVE_BACKEND_UNAVAILABLE') from exc
        if len(response.content)>250_000:
            raise RuntimeError('VOICE_LIVE_BACKEND_INVALID_RESPONSE')
        try: result=response.json()
        except ValueError as exc: raise RuntimeError('VOICE_LIVE_BACKEND_INVALID_RESPONSE') from exc
        if not isinstance(result,dict):
            raise RuntimeError('VOICE_LIVE_BACKEND_INVALID_RESPONSE')
        return result

    def catalog(self, interaction_id):
        result=self._request('GET',interaction_id,'catalog')
        if (type(result.get('mapAvailable')) is not bool
                or not isinstance(result.get('rooms'),list) or len(result['rooms'])>500
                or not isinstance(result.get('endpoints'),list) or len(result['endpoints'])>500
                or any(not isinstance(row,dict) for row in result['rooms']+result['endpoints'])):
            raise RuntimeError('VOICE_LIVE_BACKEND_INVALID_RESPONSE')
        return result

    def staff_question(self, interaction_id, question, staff_query):
        body={'question':question}
        if staff_query.get('intent') in ('ROSTER','COUNT','DIRECTORY_LIST','ROOM_ROSTER','DUTY_POLICY'):
            body['staffIntent']=staff_query['intent']
        elif staff_query.get('staff_name'):
            body['staffName']=staff_query['staff_name']
            body['staffIntent']=staff_query['intent']
        if staff_query.get('staff_type') in ('STAFF','DOCTOR'):
            body['staffType']=staff_query['staff_type']
        if staff_query.get('intent')=='ROOM_ROSTER' and staff_query.get('room_id'):
            body['roomId']=staff_query['room_id']
        result=self._request('POST',interaction_id,'staff-questions',body)
        if (type(result.get('recognized')) is not bool or not isinstance(result.get('code'),str)
                or result['recognized'] and (not isinstance(result.get('answer'),str)
                                             or not 1<=len(result['answer'])<=2000)):
            raise RuntimeError('VOICE_LIVE_BACKEND_INVALID_RESPONSE')
        return result

    def close(self):
        if self._http is not None:
            self._http.close()
            self._http=None
