"""Explicit behavioral early signals, independent of the A.X fraud score.

This is a rule-based auxiliary detector, not a newly trained neural model.
Rules require requests/behavior combinations; financial nouns alone do not fire.
"""
from __future__ import annotations

from collections import deque
import re

VERSION = "early-actions-v1"
CONTEXT_SENTENCES = 6


def has(pattern, text):
    return re.search(pattern, text, re.I) is not None


def direct_request(text):
    return has(r"(?:주세요|주십시오|주시겠|주시기|주시면|주셔야|두셔야|주실래|주실\s*수|해줘|해라|하라|하십시오|하세요|하셔야|해야\s*(?:합|해|돼)|마세요|말아\s*주|달라|켜\s*주|불러\s*주|알려\s*주)", text)


def reported(text):
    return has(r"(?:사기|피싱).{0,16}(?:예방\s*교육|수법\s*설명|사례\s*소개)|(?:요구|지시|말|안내|전화)(?:를|을)?\s*(?:받았|들었|했었)|(?:라고|라며|라던|하라는|달라는).{0,24}(?:했|하더|받|들|요구|수법|신고|거절|의심|사기)|(?:어제|아까|지난번).{0,16}(?:사기|피싱).{0,10}전화", text)


def negated_action(text):
    return has(r"(?:설치|허용|공유|전달|송금|이체|알려\s*주|불러\s*주|읽어\s*주|보내\s*주).{0,8}(?:지\s*(?:마|말|않)|필요.{0,3}없)|(?:절대로?|절대).{0,25}(?:안\s*돼|금지)", text)


def request_spans(pattern, text):
    """Relate requests locally, even when STT omitted all punctuation in a call."""
    seen = set()
    for match in re.finditer(pattern, text, re.I):
        start, end = max(0, match.start()-72), min(len(text), match.end()+96)
        if (start, end) in seen:
            continue
        seen.add((start, end))
        span = text[start:end]
        if direct_request(span) and not reported(span) and not negated_action(span):
            yield span


SECURITY = r"(?:명의\s*도용|부정\s*(?:접속|결제)|범죄.{0,8}연루|수사|보호\s*(?:절차|계좌|조치)|안전\s*계좌|검증\s*계좌|(?:돈|잔액|예금).{0,12}(?:지키|보호|빼가)|(?:다른\s*사람|누군가).{0,16}(?:접속|인출|결제))"
UNTRUSTED_DELIVERY = r"(?:문자|메시지|카톡|카카오톡|링크|주소|파일|전송|보내\s*(?:드|준|는)|보내준|보낸|발송)"
INSTALL = r"(?:설치|깔아|다운로드|다운\s*받)"
REMOTE = r"(?:화면\s*공유|원격\s*(?:제어|조작|접속)|접근성\s*권한|기기\s*관리자\s*권한)"
REMOTE_ENABLE = r"(?:켜|키고|허용|승인|활성화|연결|열어|설정|눌러)"
OTP = r"(?:인증\s*(?:번호|코드)|일회용\s*(?:번호|비밀번호)|OTP|오티피)"
DISCLOSE = r"(?:불러|읽어|알려|전달|보내|말씀해)\s*(?:주(?:세요|십시오|시면|셔야|시겠|시기|실)|줘|달라)"
TRANSFER = r"(?:송금|이체|입금|옮겨|보내\s*(?:주|두|셔)|이동)"
ACCOUNT = r"(?:계좌|계정|통장)"
DIRECTED_ACCOUNT = r"(?:(?:안전|보호|검증|수사).{0,4}계좌|(?:지정|안내|알려.{0,4}드|보내.{0,4}드|불러.{0,4}드|이쪽).{0,14}(?:계좌|통장))"


class EarlyActionState:
    """Short causal context. No future turns, filenames, labels, or call IDs."""
    def __init__(self):
        self.history = deque(maxlen=CONTEXT_SENTENCES-1)
        self.events = deque()
        self.step = 0

    def observe(self, sentence, step):
        if not isinstance(sentence, str) or not sentence.strip() or isinstance(step, bool) or not isinstance(step, int) or step != self.step+1:
            raise ValueError("One non-empty sentence at each consecutive step is required")
        text = sentence.strip()
        context = " ".join([s for s in self.history if not reported(s)] + [text])
        new = []

        def add(kind, reason, evidence):
            if not any(e["kind"] == kind for e in new):
                new.append({"kind": kind, "step": step, "evidence": evidence, "reason": reason})

        # Reported fraud, quoted educational advice, and negative instructions
        # are not treated as a live request. This heuristic is intentionally
        # explicit; it is not a claim to solve negation or speaker attribution.
        security = has(SECURITY, context)
        for span in request_spans(r"통화|연결|전화", text):
            hold = has(r"(?:통화|연결|전화).{0,14}(?:유지|계속\s*(?:연결|통화))", span)
            penalty = has(r"(?:끊|종료).{0,8}(?:으면|면).{0,35}(?:차단.{0,6}풀|보호.{0,6}해제|처벌|불이익|동결|중단|문제|책임|취소)", span)
            no_hangup = has(r"(?:전화|통화|연결).{0,12}(?:끊|종료).{0,5}(?:지\s*마|지\s*말|안\s*돼|안\s*됩)", span)
            if (hold and penalty) or (no_hangup and security):
                add("isolation", "연결 종료를 막고 불이익·보호 해제를 내세움", span)
        for span in request_spans(r"고객\s*센터|은행|경찰|가족|주변", text):
            if security and has(r"(?:고객\s*센터|은행|경찰|가족|주변).{0,20}(?:전화|연락|확인|방문|말|알리).{0,8}(?:지\s*마|지\s*말|안\s*돼|안\s*됩)", span):
                add("verification_block", "외부 확인·상담을 차단하는 요구", span)
        for span in request_spans(INSTALL, text):
            official_store = has(r"(?:공식\s*(?:앱\s*스토어|스토어|홈페이지)|앱\s*스토어|플레이\s*스토어).{0,20}(?:직접|검색)", span)
            program = has(r"앱|어플|프로그램|보안|파일|apk", span)
            document_download = has(r"(?:PDF|문서|명세서|안내문).{0,18}다운로드", span) and not has(r"설치|깔아", span)
            if has(UNTRUSTED_DELIVERY, span) and program and not official_store and not document_download:
                add("delivered_app", "메시지·파일·링크로 전달된 프로그램 설치 요구", span)
        for span in request_spans(REMOTE, text):
            if has(REMOTE_ENABLE, span):
                add("remote_access", "화면 공유·원격 제어 권한을 켜거나 허용하라는 요구", span)
        for span in request_spans(OTP, text):
            repeat_delivery = has(r"재\s*(?:전송|발송)|(?:문자|메시지|SMS).{0,16}(?:다시|한\s*번\s*더).{0,12}보내", span)
            if has(DISCLOSE, span) and not repeat_delivery:
                add("otp_disclosure", "인증번호를 다른 사람에게 읽거나 전달하라는 요구", span)
        for span in request_spans(TRANSFER, text):
            if security and has(DIRECTED_ACCOUNT, span):
                add("protective_transfer", "보호·수사·도용 명목으로 자금을 다른 계좌로 옮기라는 요구", span)
        self.history.append(text)
        self.step = step
        while self.events and self.events[0]["step"] < step-CONTEXT_SENTENCES+1:
            self.events.popleft()
        self.events.extend(new)
        kinds = {e["kind"] for e in self.events}
        fresh = {e["kind"] for e in new}
        level, reason = 0, None
        if new:
            level, reason = 1, "초기 위험 행동 요구"
            if "protective_transfer" in fresh:
                level, reason = 2, "보호 명목의 송금 요구"
            elif {"delivered_app", "remote_access"} <= kinds and fresh & {"delivered_app", "remote_access"}:
                level, reason = 2, "전달받은 앱 설치와 원격 권한 요구의 결합"
            elif "otp_disclosure" in fresh and kinds & {"isolation", "verification_block", "delivered_app", "remote_access", "protective_transfer"}:
                level, reason = 2, "위협·설치·접근 요구와 인증번호 전달 요구의 결합"
        evidence = list(self.events) if level == 2 else new
        return {"early_action_version": VERSION, "early_action_level": level,
                "early_action_reason": reason, "early_action_events": new, "early_action_evidence": evidence}
