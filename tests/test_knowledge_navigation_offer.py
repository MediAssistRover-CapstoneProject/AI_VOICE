from uuid import uuid4
from types import SimpleNamespace
from unittest.mock import Mock, patch
import pytest
from src.web.robot_api import (Message, StaffReplyRequest, information_destination, map_catalog_answer, navigation_action,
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


def test_generic_staff_question_is_not_a_named_employee_lookup():
    model=Mock(api_key='test')
    model.get.return_value.chat.completions.create.return_value=SimpleNamespace(choices=[
        SimpleNamespace(message=SimpleNamespace(content='{"intent":"DUTY","staff_name":"nhân viên nào","staff_type":"STAFF"}'))])
    with patch('src.web.robot_api.navigation_client',model):
        assert staff_interpretation(SimpleNamespace(text='Có nhân viên nào đang trực không?',history=[]))==dict(intent='ROSTER',staff_type='STAFF')


def test_staff_count_is_live_data_even_when_question_mentions_hospital():
    with patch('src.web.robot_api.navigation_client',Mock(api_key='')):
        assert staff_interpretation(SimpleNamespace(
            text='Trong bệnh viện có bao nhiêu nhân viên?',history=[]))==dict(intent='COUNT',staff_type='STAFF')
        assert staff_interpretation(SimpleNamespace(
            text='Có bao nhiêu nhân viên đang trực?',history=[]))==dict(intent='COUNT',staff_type='STAFF')


@pytest.mark.parametrize('question,expected',[
    ('Tên của từng nhân viên.', 'DIRECTORY_LIST'),
    ('Liệt kê các nhân viên trong bệnh viện', 'DIRECTORY_LIST'),
    ('Danh sách nhân viên là gì?', 'DIRECTORY_LIST'),
    ('Kể tên tất cả nhân viên', 'DIRECTORY_LIST'),
    ('Những nhân viên nào có trong bệnh viện?', 'DIRECTORY_LIST'),
    ('Tên của từng bác sĩ', 'DIRECTORY_LIST'),
    ('Danh sách nhân viên đang trực', 'ROSTER'),
    ('Có ai đang trực trong bệnh viện?', 'ROSTER'),
    ('Có bao nhiêu nhân viên trong bệnh viện?', 'COUNT'),
    ('Có bao nhiêu nhân viên đang trực?', 'COUNT'),
])
def test_staff_directory_count_and_roster_phrasings_use_live_data(question,expected):
    with patch('src.web.robot_api.navigation_client',Mock(api_key='')):
        result=staff_interpretation(SimpleNamespace(text=question,history=[]))
        assert result['intent']==expected
        assert 'staff_name' not in result


def test_shift_scope_is_not_a_name_and_room_scope_uses_catalog_id():
    room=dict(roomId=str(uuid4()),roomName='Phòng điều dưỡng')
    for text, expected in [
        ('Có ai đg trực trong bệnh viện?',dict(intent='ROSTER')),
        ('Có nhân viên trong bệnh viện đang trực không?',dict(intent='ROSTER',staff_type='STAFF')),
        ('Nhân viên Trọng đang trực không?',dict(intent='DUTY',staff_name='trong',staff_type='STAFF')),
        ('Ở Phòng điều dưỡng hiện có ai đang trực không?',dict(intent='ROOM_ROSTER',room_id=room['roomId'])),
        ('Bác sĩ Thanh đang ở phòng nào?',dict(intent='LOCATION',staff_name='thanh',staff_type='DOCTOR')),
        ('Nhân viên Thanh với nhân viên Trung ai đang trực?',dict(intent='STAFF_CLARIFY',clarification='multiple')),
    ]:
        with patch('src.web.robot_api.navigation_client',Mock(api_key='')):
            assert staff_interpretation(SimpleNamespace(text=text,history=[],rooms=[room]))==expected


def test_named_followup_retains_location_across_one_explicit_pronoun_turn():
    history=[Message(role='user',content='Có nhân viên Thanh không?'),
             Message(role='assistant',content='Có nhân viên Thanh trong bệnh viện.'),
             Message(role='user',content='Chị ấy đang ở phòng nào vậy?'),
             Message(role='assistant',content='Thanh đang trực ở Phòng điều dưỡng.')]
    with patch('src.web.robot_api.navigation_client',Mock(api_key='')):
        assert staff_interpretation(SimpleNamespace(text='Còn Trung thì sao?',history=history))==dict(
            intent='LOCATION',staff_name='trung',staff_type='STAFF')
        history.append(Message(role='user',content='Phòng nhận thuốc mở cửa mấy giờ?'))
        assert staff_interpretation(SimpleNamespace(text='Còn Trung thì sao?',history=history)) is None


@pytest.mark.parametrize('previous,followup,expected_intent,expected_role',[
    ('Bác sĩ An đang trực không?','Còn Trung thì sao?','DUTY','DOCTOR'),
    ('Có nhân viên Thanh không?','Còn bác sĩ Trung thì sao?','EXISTENCE','DOCTOR'),
    ('Dẫn tôi đến phòng của bác sĩ An','Còn Trung thì sao?','LOCATION','DOCTOR'),
])
def test_named_followup_preserves_role_and_duty_but_never_navigation(previous,followup,expected_intent,expected_role):
    history=[Message(role='user',content=previous)]
    with patch('src.web.robot_api.navigation_client',Mock(api_key='')):
        assert staff_interpretation(SimpleNamespace(text=followup,history=history))==dict(
            intent=expected_intent,staff_name='trung',staff_type=expected_role)
        assert staff_interpretation(SimpleNamespace(text='Còn Giờ mở cửa thì sao?',history=history)) is None


def test_model_can_resolve_followup_without_repeating_employee_word():
    model=Mock(api_key='test')
    model.get.return_value.chat.completions.create.return_value=SimpleNamespace(choices=[
        SimpleNamespace(message=SimpleNamespace(content='{"intent":"DIRECTORY_LIST","staff_name":null}'))])
    history=[SimpleNamespace(model_dump=lambda:dict(role='assistant',
        content='Bệnh viện hiện có 5 nhân viên có hồ sơ hoạt động trong hệ thống.'))]
    with patch('src.web.robot_api.navigation_client',model):
        assert staff_interpretation(SimpleNamespace(text='Họ tên từng người là gì?',history=history))==dict(
            intent='DIRECTORY_LIST')


def test_room_count_stays_on_live_catalog_when_model_returns_none():
    model=Mock(api_key='test')
    model.get.return_value.chat.completions.create.return_value=SimpleNamespace(choices=[
        SimpleNamespace(message=SimpleNamespace(content='{"intent":"NONE","staff_name":null}'))])
    with patch('src.web.robot_api.navigation_client',model):
        assert staff_interpretation(SimpleNamespace(
            text='Có bao nhiêu phòng trong bệnh viện?',history=[]))==dict(intent='ROOM_COUNT')


def test_polite_named_staff_navigation_survives_model_miss():
    model=Mock(api_key='test')
    model.get.return_value.chat.completions.create.return_value=SimpleNamespace(choices=[
        SimpleNamespace(message=SimpleNamespace(content='{"intent":"NONE","staff_name":null}'))])
    with patch('src.web.robot_api.navigation_client',model):
        result=staff_interpretation(SimpleNamespace(
            text='Bạn dẫn tôi đến phòng của nhân viên Thanh',history=[]))
    assert result==dict(intent='NAVIGATE',staff_name='thanh',staff_type='STAFF')


def test_room_count_and_list_are_computed_from_current_db_catalog():
    points=[dict(endpointId=str(uuid4()),roomCode=f'R{i}',roomName=f'Phòng {i}') for i in range(10)]
    points.append(dict(endpointId=str(uuid4()),roomCode='WC',roomName='nhà vệ sinh'))
    points.append(dict(endpointId=str(uuid4()),roomCode='R1',roomName='Phòng 1'))
    answer,_=map_catalog_answer(dict(intent='ROOM_COUNT'),points)
    assert '11 phòng hoặc khu vực' in answer
    answer,_=map_catalog_answer(dict(intent='ROOM_LIST'),points)
    assert 'nhà vệ sinh' in answer and answer.count('Phòng 1,')==1
    answer,_=map_catalog_answer(dict(intent='DESTINATION_COUNT'),points)
    assert '12 điểm đến' in answer
    answer,_=map_catalog_answer(dict(intent='ROOM_COUNT'),points[:10],
                                [dict(roomCode=f'R{i}',roomName=f'Phòng {i}') for i in range(11)])
    assert '11 phòng hoặc khu vực' in answer


def test_room_location_uses_current_endpoint_instead_of_document_text():
    point=dict(endpointId=str(uuid4()),roomCode='XQ',roomName='Phòng x quang')
    with patch('src.web.robot_api.navigation_client',Mock(api_key='')):
        query=staff_interpretation(SimpleNamespace(text='Phòng x quang ở đâu?',history=[],destinations=[point]))
    assert query==dict(intent='ROOM_LOOKUP',endpoint_id=point['endpointId'])
    answer,action=map_catalog_answer(query,[point],[dict(roomCode='XQ',roomName='Phòng x quang')])
    assert 'Phòng x quang' in answer
    assert action['endpoint_id']==point['endpointId']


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
