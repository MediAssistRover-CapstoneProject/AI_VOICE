"""Language checks for Voice requests that can affect robot state."""
import re
import unicodedata


def words(text):
    unaccented = ''.join(
        c for c in unicodedata.normalize('NFD', text.casefold().replace('đ', 'd'))
        if unicodedata.category(c) != 'Mn'
    )
    return re.sub(r'\bdg\b', 'dang', ' '.join(re.findall(r'[a-z0-9]+', unaccented)))


_MOVEMENT = r'(?:dan|dua|chay|di|di chuyen|toi|den|navigate|guide|take|move|go)'
_DECLINE = re.compile(
    r'\bkhong (?:dan|dua|di chuyen)\b|\b(?:dung|khong (?:muon|can|dong y)|khong the)\s+'
    r'(?:(?:ban|robot|mar|toi|minh|duoc)\s+){0,3}'+_MOVEMENT+r'\b'
    r'|\b(?:do not|don t|never|no need to)\s+'+_MOVEMENT+r'\b'
    r'|^(?:khong|thoi)(?: (?:a|nhe|cam on))?$'
)
_HYPOTHETICAL = re.compile(r'\b(?:neu|gia su|gia dinh|thi sao|vi du|hypothetically|what if|suppose)\b')
_QUOTED = re.compile(r'["“”‘’«»]|(?:^|\s)\x27|\x27(?:\s|$)')
_MOVEMENT_STATUS = re.compile(
    r'\b(?:da|bat dau|dang) (?:bat dau )?di (?:toi|den|chua)\b'
    r'|\b(?:toi|den) (?:noi )?(?:chua|roi)\b|\bmoi den\b'
    r'|\bda (?:toi|den)\b.{0,120}\b(?:roi|chua|ha|khong)\b'
    r'|\b(?:da|dang) dung (?:roi |lai )?chua\b|\b(?:duong|loi) .*bi (?:chan|tac)\b'
    r'|\b(?:(?:robot|mar|ban|minh|toi) dang o (?:vi tri nao|dau)|bao lai .* dang o dau|dung im|con bao nhieu met|den noi con bao lau)\b'
    r'|\b(?:dung phong roi|di theo ban phai khong|dung diem|dung (?:phong|diem) (?:yeu cau|toi yeu cau))\b'
    r'|\b(?:day co phai diem|trang thai dan duong|tien do dan duong)\b'
)
_MOVEMENT_CONTROL = re.compile(
    r'\b(?:di cham lai|cho toi mot chut|cho minh mot chut|di tiep di|dung dan duong|huy dan duong)\b'
    r'|\b(?:doi diem den|di duong khac|dua .* tro lai diem ban dau)\b'
    r'|\b(?:tam dung|tiep tuc|huy|dung) (?:chuyen di|hanh trinh|viec dan duong)\b'
)


def declines_navigation(text):
    return bool(_DECLINE.search(words(text)))


def motion_question(text):
    plain = words(text)
    if _MOVEMENT_CONTROL.search(plain):
        return 'NAVIGATION_CONTROL'
    if _MOVEMENT_STATUS.search(plain):
        return 'NAVIGATION_STATUS'
    return None


def blocks_navigation(text):
    plain = words(text)
    return bool(_DECLINE.search(plain) or _HYPOTHETICAL.search(plain)
                or _QUOTED.search(text) or motion_question(text))


def is_farewell(text):
    return bool(re.fullmatch(
        r'(?:(?:thoi|khong|da) )?'
        r'(?:tam biet|hen gap lai|goodbye|bye|cam on(?: ban| mar| robot)?'
        r'|ket thuc(?: cuoc tro chuyen| phien(?: tro chuyen)?)?(?: giup toi)?'
        r'|(?:toi |minh )?khong can (?:giup|ho tro) them(?: nua)?)(?: a| nhe| roi)*',
        words(text).strip(),
    ))
