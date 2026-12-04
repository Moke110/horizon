from hostrun.desktop_services.conversation_knowledge_history import conversation_history


def card(version, text):
    return {'card_id':'stable','version':version,'title':'Entry','content':text}


def round_record(identity, before, after, *, owner='owner', entry='stable'):
    return {'id':identity, 'questions':[{'text':'Approve?'}], 'answers':[{'selected':[0]}],
            'applied_knowledge_changes':[{'owner':owner,'kind':'term','id':entry,'before':before,'after':after}]}


def test_conversation_history_preserves_interleaved_origins_and_omits_unapplied_rounds():
    start = card(1, 'Red wide hall')
    after_a = card(2, 'Blue wide hall')
    after_b = card(3, 'Blue narrow hall')
    manual = card(4, 'Blue narrow lobby')
    end = card(5, 'Gold narrow lobby')
    tasks = [
        {'task_id':'a','title':'Session A','question_round_history':[
            round_record('r1',start,after_a), {'id':'unapplied'}, round_record('r3',manual,end)]},
        {'task_id':'b','title':'Session B','question_round_history':[round_record('r2',after_a,after_b)]},
    ]
    row, = conversation_history(tasks, 'a')
    assert row['before'] == start and row['after'] == end
    assert row['round_ids'] == ['r1','r3']
    assert [(step['source'],step.get('source_title'),step['after']['content']) for step in row['steps']] == [
        ('session',None,'Blue wide hall'), ('other_session','Session B','Blue narrow hall'),
        ('manual',None,'Blue narrow lobby'), ('session',None,'Gold narrow lobby'),
    ]


def test_conversation_history_keeps_no_net_and_new_then_deleted_for_same_stable_id():
    start, middle, reverted = card(1,'Start'), card(2,'Change'), card(3,'Start')
    tasks = [{'task_id':'a','question_round_history':[
        round_record('r1',start,middle), round_record('r2',middle,reverted),
        round_record('r3',None,start,owner='another'), round_record('r4',start,None,owner='another'),
    ]}]
    reverted_entry, transient_entry = conversation_history(tasks,'a')
    assert reverted_entry['before']['content'] == reverted_entry['after']['content']
    assert len(reverted_entry['steps']) == 2
    assert transient_entry['before'] is None and transient_entry['after'] is None
    assert transient_entry['title'] == 'Entry'
    assert transient_entry['round_ids'] == ['r3','r4']
