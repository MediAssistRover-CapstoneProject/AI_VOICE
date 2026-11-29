from uuid import uuid4
from types import SimpleNamespace
from unittest.mock import Mock, patch
from src.web.robot_api import (StaffReplyRequest, information_destination, navigation_action,
                               natural_staff_reply, staff_interpretation)


def test_wheelchair_answer_offers_reception_endpoint_only():
    reception=str(uuid4())
    points=[dict(endpointId=reception,roomName='Phòng lễ tân',endpointName='phòng lễ tân')]
    action=information_destination('Xe lăn ở đâu?', 'Xe lăn được bố trí tại Phòng lễ tân.', points)
    assert action == dict(kind='NAVIGATE',endpoint_id=reception,destination_label='Phòng lễ tân')
    assert information_destination('Xe lăn ở đâu?', 'Tôi không trả lời thông tin này được.', points) is None
    assert information_destination('Xe lăn ở đâu?', 'Xe lăn được bố trí tại Phòng lễ tân.', []) is None


def test_room_location_offers_only_one_matching_current_endpoint():
    destination=str(uuid4())
    points=[dict(endpointId=destination,roomName='Phòng x quang',endpointName='phòng x quang'),
            dict(endpointId=str(uuid4()),roomName='Phòng thuốc',endpointName='phòng thuốc')]
    assert information_destination('Phòng x quang ở đâu?', 'Map có điểm Phòng x quang.',points)['endpoint_id']==destination
    assert information_destination('Phòng x quang ở đâu?', 'Map có điểm Phòng x quang.',points+[points[0]]) is None
    assert information_destination('Phòng x quang làm gì?', 'Phòng x quang chụp X-quang.',points) is None
    assert information_destination('Phòng X-quang ở đâu?', 'Đây là Phòng X-quang.',points)['endpoint_id']==destination


def test_location_question_uses_knowledge_before_navigation():
    question=SimpleNamespace(text='Phòng X-quang ở đâu?', destinations=[])
    assert navigation_action(question, SimpleNamespace(intent='ESCORT_REQUEST')) == (False,None)


def test_staff_interpretation_uses_context_but_never_supplies_a_destination():
    model=Mock(api_key='test')
    model.get.return_value.chat.completions.create.return_value=SimpleNamespace(choices=[
        SimpleNamespace(message=SimpleNamespace(content='{"intent":"NAVIGATE","staff_name":"Thanh","staff_type":"STAFF"}'))])
    history=[SimpleNamespace(model_dump=lambda:dict(role='assistant',content='Nhân viên Thanh đang trực ở Phòng điều dưỡng.'))]
    with patch('src.web.robot_api.navigation_client',model):
        result=staff_interpretation(SimpleNamespace(text='Bạn dẫn tôi đến đó nhé',history=history))
    assert result==dict(intent='NAVIGATE',staff_name='Thanh',staff_type='STAFF')
    assert 'endpoint_id' not in result


def test_staff_interpretation_lets_model_reject_unrelated_question():
    model=Mock(api_key='test')
    model.get.return_value.chat.completions.create.return_value=SimpleNamespace(choices=[
        SimpleNamespace(message=SimpleNamespace(content='{"intent":"NONE","staff_name":null,"staff_type":"STAFF"}'))])
    with patch('src.web.robot_api.navigation_client',model):
        assert staff_interpretation(SimpleNamespace(text='Giá khám bao nhiêu?',history=[])) is None
    model.get.assert_called_once()


def test_staff_interpretation_sends_natural_request_without_keyword_gate():
    model=Mock(api_key='test')
    model.get.return_value.chat.completions.create.return_value=SimpleNamespace(choices=[
        SimpleNamespace(message=SimpleNamespace(content='{"intent":"NAVIGATE","staff_name":"Thanh","staff_type":"STAFF"}'))])
    with patch('src.web.robot_api.navigation_client',model):
        result=staff_interpretation(SimpleNamespace(text='Cho mình gặp chị Thanh nhé',history=[]))
    assert result==dict(intent='NAVIGATE',staff_name='Thanh',staff_type='STAFF')


def test_staff_reply_uses_model_wording_only_when_room_fact_is_preserved():
    provider=Mock(api_key='test')
    provider.get.return_value.with_options.return_value=provider.get.return_value
    provider.get.return_value.chat.completions.create.return_value=SimpleNamespace(choices=[
        SimpleNamespace(finish_reason='stop',message=SimpleNamespace(
            content='Dạ, nhân viên Thanh hiện đang trực ở Phòng điều dưỡng.'))])
    query=StaffReplyRequest(question='Thanh ở đâu?',code='STAFF_NAVIGATION_READY',
        factual_answer='Nhân viên Thanh đang trực tại Phòng điều dưỡng.',
        destination_label='Phòng điều dưỡng',staff_name='Thanh')
    with patch('src.web.robot_api.navigation_client',provider):
        assert natural_staff_reply(query)=='Dạ, nhân viên Thanh hiện đang trực ở Phòng điều dưỡng.'
        provider.get.return_value.chat.completions.create.return_value.choices[0].message.content=(
            'Dạ, nhân viên Thanh đang trực ở Phòng thuốc.')
        assert natural_staff_reply(query)==query.factual_answer
