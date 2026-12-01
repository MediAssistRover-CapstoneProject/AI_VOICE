from uuid import uuid4

import httpx
import pytest

from src.web.live_backend import LiveBackend


def test_voice_context_uses_existing_ai_service_credential_and_interaction_id():
    interaction_id=uuid4()
    seen=[]
    def handler(request):
        seen.append(request)
        if request.url.path.endswith('/catalog'):
            return httpx.Response(200,json=dict(mapAvailable=True,rooms=[dict(roomName='nhà vệ sinh')],
                                                endpoints=[]))
        return httpx.Response(200,json=dict(recognized=True,code='STAFF_ROSTER',
                                            answer='Thanh đang trực ở Phòng điều dưỡng.'))
    backend=LiveBackend('https://backend.example','x'*32,httpx.MockTransport(handler))
    try:
        assert backend.catalog(interaction_id)['rooms'][0]['roomName']=='nhà vệ sinh'
        answer=backend.staff_question(interaction_id,'Ai đang trực?',dict(intent='ROSTER'))
        assert answer['code']=='STAFF_ROSTER'
        assert len(seen)==2
        assert all(str(interaction_id) in request.url.path for request in seen)
        assert all(request.headers['X-Knowledge-Token']=='x'*32 for request in seen)
        assert '"staffIntent":"ROSTER"' in seen[1].content.decode()
        backend.staff_question(interaction_id,'Có bao nhiêu nhân viên?',dict(intent='COUNT'))
        assert '"staffIntent":"COUNT"' in seen[2].content.decode()
        backend.staff_question(interaction_id,'Tên của từng nhân viên',dict(intent='DIRECTORY_LIST'))
        assert '"staffIntent":"DIRECTORY_LIST"' in seen[3].content.decode()
        room_id=str(uuid4())
        backend.staff_question(interaction_id,'Bác sĩ nào đang trực tại đây?',
                               dict(intent='ROOM_ROSTER',room_id=room_id,staff_type='DOCTOR'))
        assert '"staffIntent":"ROOM_ROSTER"' in seen[4].content.decode()
        assert '"staffType":"DOCTOR"' in seen[4].content.decode()
        assert ('"roomId":"'+room_id+'"') in seen[4].content.decode()
    finally:backend.close()


def test_voice_context_rejects_unconfigured_or_malformed_backend():
    with pytest.raises(RuntimeError,match='VOICE_LIVE_BACKEND_NOT_CONFIGURED'):
        LiveBackend('http://remote.example','x'*32).catalog(uuid4())
    backend=LiveBackend('https://backend.example','x'*32,
                        httpx.MockTransport(lambda _request:httpx.Response(200,json={'rooms':[]})))
    with pytest.raises(RuntimeError,match='VOICE_LIVE_BACKEND_INVALID_RESPONSE'):
        backend.catalog(uuid4())
    backend.close()
